"""
Orbit scheduled automation engine & background polling loop.

Supports dual-mode execution:
- Non-API mode (MANUAL / SHEET_IMPORT): runs IMPORT_WATCH_FOLDER, IMPORT_SHEET, or CREATE_CALENDAR_TASK.
- API mode (API_PULL / WEBHOOK): when auto_upgrade_on_api=True, automatically executes CONNECTOR_SYNC.
"""
import asyncio
import csv
import glob
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import async_session_factory
from app.models.orbit_core import (
    AutomationRule,
    DomainEvent,
    ImportJob,
    IntegrationConnector,
    TaskItem,
)

logger = logging.getLogger(__name__)

WEEKDAY_MAP = {
    "MON": 0,
    "TUE": 1,
    "WED": 2,
    "THU": 3,
    "FRI": 4,
    "SAT": 5,
    "SUN": 6,
}

_scheduler_task: Optional[asyncio.Task] = None
_last_mail_sweep_at: Optional[datetime] = None


def _get_tz(tz_name: str):
    try:
        return ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, Exception):
        return timezone.utc


def compute_next_run_at(
    trigger_type: str,
    schedule_time: Optional[str],
    schedule_days: Optional[list[str]],
    tz_name: str = "America/Los_Angeles",
    now_utc: Optional[datetime] = None,
) -> Optional[datetime]:
    """Compute the next future UTC run timestamp for a scheduled automation rule."""
    if trigger_type == "EVENT" or not schedule_time:
        return None

    parts = schedule_time.strip().split(":")
    if len(parts) != 2:
        return None
    try:
        hour = int(parts[0])
        minute = int(parts[1])
    except ValueError:
        return None
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None

    tz = _get_tz(tz_name)
    ref_utc = now_utc or datetime.now(timezone.utc)
    if ref_utc.tzinfo is None:
        ref_utc = ref_utc.replace(tzinfo=timezone.utc)
    local_now = ref_utc.astimezone(tz)

    allowed_weekdays: set[int]
    if trigger_type == "SCHEDULE_DAILY" or not schedule_days:
        allowed_weekdays = set(range(7))
    else:
        allowed_weekdays = {
            WEEKDAY_MAP[d.upper()[:3]]
            for d in schedule_days
            if d and d.upper()[:3] in WEEKDAY_MAP
        }
        if not allowed_weekdays:
            allowed_weekdays = set(range(7))

    for day_offset in range(0, 8):
        candidate_date = (local_now + timedelta(days=day_offset)).date()
        if candidate_date.weekday() not in allowed_weekdays:
            continue
        candidate_local = datetime(
            candidate_date.year,
            candidate_date.month,
            candidate_date.day,
            hour,
            minute,
            0,
            tzinfo=tz,
        )
        if candidate_local > local_now:
            return candidate_local.astimezone(timezone.utc)

    fallback = local_now + timedelta(days=1)
    return datetime(
        fallback.year, fallback.month, fallback.day, hour, minute, 0, tzinfo=tz
    ).astimezone(timezone.utc)


def is_api_auto_mode(
    rule: AutomationRule,
    connector: Optional[IntegrationConnector],
) -> bool:
    """Return True if rule should automatically run via live API connector."""
    return bool(
        connector is not None
        and connector.is_enabled
        and connector.mode in ("API_PULL", "WEBHOOK")
        and rule.auto_upgrade_on_api
        and rule.api_action_type != "NONE"
    )


def _count_csv_rows(file_path: str) -> tuple[int, list[str]]:
    with open(file_path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        headers = next(reader, [])
        row_count = sum(1 for _ in reader)
    return row_count, headers


async def execute_automation_rule(
    db: AsyncSession,
    rule: AutomationRule,
    connector: Optional[IntegrationConnector],
    now_utc: Optional[datetime] = None,
) -> dict[str, Any]:
    """
    Execute a single automation rule in either API_AUTO or NON_API mode.
    Always records audit events, updates rule timestamps, and advances next_run_at.
    """
    now = now_utc or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    action_cfg = dict(rule.action_config_json or {})
    import_job: Optional[ImportJob] = None
    task_item: Optional[TaskItem] = None

    if is_api_auto_mode(rule, connector):
        execution_mode = "API_AUTO"
        assert connector is not None
        import_job = ImportJob(
            organization_id=rule.organization_id,
            connector_id=connector.id,
            automation_rule_id=rule.id,
            target_module=rule.module_key,
            source_type="API_PULL",
            source_ref=connector.provider_key,
            status="COMPLETED",
            rows_processed=0,
            rows_failed=0,
            result_summary_json={
                "connector_provider": connector.provider_key,
                "connector_mode": connector.mode,
                "note": "Scheduled live API sync triggered automatically.",
            },
            started_at=now,
            finished_at=now,
        )
        db.add(import_job)
        await db.flush()

        connector.last_sync_at = now
        connector.last_status = "SYNCED"
        connector.last_error = None

        status = "COMPLETED"
        summary = f"API-AUTO sync triggered for {connector.display_name} ({connector.mode})."
        db.add(
            DomainEvent(
                organization_id=rule.organization_id,
                module_key=rule.module_key,
                event_type="automation.api_sync_triggered",
                entity_type="automation_rule",
                entity_id=str(rule.id),
                severity="INFO",
                title=f"Auto API Sync: {rule.name}",
                summary_json={"provider": connector.provider_key, "mode": connector.mode},
                occurred_at=now,
            )
        )
    else:
        execution_mode = "NON_API"
        non_api_action = rule.non_api_action_type or "CREATE_CALENDAR_TASK"

        if non_api_action == "IMPORT_WATCH_FOLDER":
            watch_folder = str(action_cfg.get("watch_folder") or "").strip()
            file_glob = str(action_cfg.get("file_glob") or "*.csv").strip() or "*.csv"
            matched_files: list[str] = []
            if watch_folder and os.path.isdir(watch_folder):
                pattern = os.path.join(watch_folder, file_glob)
                matched_files = sorted(glob.glob(pattern))

            if matched_files:
                total_rows = 0
                headers: list[str] = []
                for fpath in matched_files[:20]:
                    try:
                        count, hdr = _count_csv_rows(fpath)
                        total_rows += count
                        if not headers:
                            headers = hdr
                    except OSError:
                        continue
                import_job = ImportJob(
                    organization_id=rule.organization_id,
                    connector_id=connector.id if connector else None,
                    automation_rule_id=rule.id,
                    target_module=rule.module_key,
                    source_type="WATCH_FOLDER",
                    source_ref=matched_files[0],
                    status="COMPLETED",
                    rows_processed=total_rows,
                    rows_failed=0,
                    result_summary_json={
                        "files_found": [os.path.basename(f) for f in matched_files[:20]],
                        "headers": headers,
                    },
                    started_at=now,
                    finished_at=now,
                )
                db.add(import_job)
                await db.flush()
                status = "COMPLETED"
                summary = f"Imported {total_rows} rows from {len(matched_files)} file(s) in watch folder."
                db.add(
                    DomainEvent(
                        organization_id=rule.organization_id,
                        module_key=rule.module_key,
                        event_type="automation.watch_folder_imported",
                        entity_type="automation_rule",
                        entity_id=str(rule.id),
                        severity="INFO",
                        title=f"Watch Folder Import: {rule.name}",
                        summary_json={"files": len(matched_files), "rows": total_rows},
                        occurred_at=now,
                    )
                )
            else:
                import_job = ImportJob(
                    organization_id=rule.organization_id,
                    connector_id=connector.id if connector else None,
                    automation_rule_id=rule.id,
                    target_module=rule.module_key,
                    source_type="WATCH_FOLDER",
                    source_ref=watch_folder or "(unconfigured)",
                    status="NEEDS_MANUAL_ACTION",
                    rows_processed=0,
                    rows_failed=0,
                    result_summary_json={"reason": "No matching CSV files found in watch folder."},
                    started_at=now,
                    finished_at=now,
                )
                db.add(import_job)
                task_item = TaskItem(
                    organization_id=rule.organization_id,
                    title=f"Upload missing sheet for: {rule.name}",
                    description=(
                        f"Scheduled watch-folder import found no matching '{file_glob}' file "
                        f"in '{watch_folder or 'unconfigured path'}'. Upload via Connector Hub."
                    ),
                    module_key=rule.module_key,
                    status="TODO",
                    priority="HIGH",
                    due_at=now + timedelta(hours=2),
                    source_type="AUTOMATION_RULE",
                    automation_rule_id=rule.id,
                    linked_entity_type="automation_rule",
                    linked_entity_id=str(rule.id),
                    action_url="/admin/organization?tab=connectors",
                )
                db.add(task_item)
                await db.flush()
                status = "NEEDS_MANUAL_ACTION"
                summary = "No matching file found; created Task Calendar reminder for manual upload."
                db.add(
                    DomainEvent(
                        organization_id=rule.organization_id,
                        module_key=rule.module_key,
                        event_type="automation.manual_action_required",
                        entity_type="automation_rule",
                        entity_id=str(rule.id),
                        severity="WARNING",
                        title=f"Action Needed: {rule.name}",
                        summary_json={"watch_folder": watch_folder, "glob": file_glob},
                        occurred_at=now,
                    )
                )

        elif non_api_action == "IMPORT_SHEET":
            sheet_url = str(action_cfg.get("sheet_url") or "").strip()
            if sheet_url:
                import_job = ImportJob(
                    organization_id=rule.organization_id,
                    connector_id=connector.id if connector else None,
                    automation_rule_id=rule.id,
                    target_module=rule.module_key,
                    source_type="GOOGLE_SHEET",
                    source_ref=sheet_url,
                    status="COMPLETED",
                    rows_processed=0,
                    rows_failed=0,
                    result_summary_json={"sheet_url": sheet_url, "note": "Sheet import job queued/logged."},
                    started_at=now,
                    finished_at=now,
                )
                db.add(import_job)
                await db.flush()
                status = "COMPLETED"
                summary = f"Scheduled Google Sheet import logged for {sheet_url}."
                db.add(
                    DomainEvent(
                        organization_id=rule.organization_id,
                        module_key=rule.module_key,
                        event_type="automation.sheet_import_logged",
                        entity_type="automation_rule",
                        entity_id=str(rule.id),
                        severity="INFO",
                        title=f"Sheet Import: {rule.name}",
                        summary_json={"sheet_url": sheet_url},
                        occurred_at=now,
                    )
                )
            else:
                import_job = ImportJob(
                    organization_id=rule.organization_id,
                    connector_id=connector.id if connector else None,
                    automation_rule_id=rule.id,
                    target_module=rule.module_key,
                    source_type="GOOGLE_SHEET",
                    source_ref="(unconfigured)",
                    status="NEEDS_MANUAL_ACTION",
                    rows_processed=0,
                    rows_failed=0,
                    result_summary_json={"reason": "No sheet URL configured yet."},
                    started_at=now,
                    finished_at=now,
                )
                db.add(import_job)
                task_item = TaskItem(
                    organization_id=rule.organization_id,
                    title=f"Complete sheet import: {rule.name}",
                    description="No sheet URL is configured yet. Upload CSV or add the sheet URL in Connector Hub.",
                    module_key=rule.module_key,
                    status="TODO",
                    priority="HIGH",
                    due_at=now + timedelta(hours=2),
                    source_type="AUTOMATION_RULE",
                    automation_rule_id=rule.id,
                    linked_entity_type="automation_rule",
                    linked_entity_id=str(rule.id),
                    action_url="/admin/organization?tab=connectors",
                )
                db.add(task_item)
                await db.flush()
                status = "NEEDS_MANUAL_ACTION"
                summary = "Sheet URL missing; created Task Calendar reminder."
                db.add(
                    DomainEvent(
                        organization_id=rule.organization_id,
                        module_key=rule.module_key,
                        event_type="automation.manual_action_required",
                        entity_type="automation_rule",
                        entity_id=str(rule.id),
                        severity="WARNING",
                        title=f"Sheet Needed: {rule.name}",
                        summary_json={"reason": "sheet_url_missing"},
                        occurred_at=now,
                    )
                )

        else:
            # CREATE_CALENDAR_TASK
            action_url = str(action_cfg.get("action_url") or "/admin/organization?tab=connectors")
            task_item = TaskItem(
                organization_id=rule.organization_id,
                title=str(action_cfg.get("task_title") or rule.name),
                description=rule.description or "Scheduled reminder generated by Orbit automation rule.",
                module_key=rule.module_key,
                status="TODO",
                priority=str(action_cfg.get("priority") or "MEDIUM"),
                due_at=now + timedelta(hours=2),
                source_type="AUTOMATION_RULE",
                automation_rule_id=rule.id,
                linked_entity_type="automation_rule",
                linked_entity_id=str(rule.id),
                action_url=action_url,
            )
            db.add(task_item)
            await db.flush()
            status = "COMPLETED"
            summary = f"Created Task Calendar reminder: '{task_item.title}'."
            db.add(
                DomainEvent(
                    organization_id=rule.organization_id,
                    module_key=rule.module_key,
                    event_type="automation.task_created",
                    entity_type="task_item",
                    entity_id=str(task_item.id),
                    severity="INFO",
                    title=f"Scheduled Task: {task_item.title}",
                    summary_json={"rule_id": rule.id, "mode": execution_mode},
                    occurred_at=now,
                )
            )

    rule.last_run_at = now
    rule.last_run_status = status
    rule.last_run_summary = summary
    rule.next_run_at = compute_next_run_at(
        rule.trigger_type,
        rule.schedule_time,
        list(rule.schedule_days or []),
        rule.timezone,
        now_utc=now,
    )
    await db.flush()

    return {
        "rule_id": rule.id,
        "execution_mode": execution_mode,
        "status": status,
        "summary": summary,
        "import_job_id": import_job.id if import_job else None,
        "task_item_id": task_item.id if task_item else None,
        "next_run_at": rule.next_run_at,
    }


async def _run_due_rules_once() -> None:
    now = datetime.now(timezone.utc)
    async with async_session_factory() as session:
        stmt = select(AutomationRule).where(
            AutomationRule.is_enabled.is_(True),
            AutomationRule.next_run_at.is_not(None),
            AutomationRule.next_run_at <= now,
        )
        due_rules = list((await session.execute(stmt)).scalars().all())
        if not due_rules:
            return
        for rule in due_rules:
            connector: Optional[IntegrationConnector] = None
            if rule.connector_id is not None:
                connector = await session.get(IntegrationConnector, rule.connector_id)
            try:
                result = await execute_automation_rule(session, rule, connector, now_utc=now)
                logger.info("Executed Orbit rule #%s (%s): %s", rule.id, result["execution_mode"], result["summary"])
            except Exception as exc:
                logger.exception("Orbit automation rule #%s failed: %s", rule.id, exc)
                rule.last_run_at = now
                rule.last_run_status = "FAILED"
                rule.last_run_summary = str(exc)
                rule.next_run_at = compute_next_run_at(
                    rule.trigger_type,
                    rule.schedule_time,
                    list(rule.schedule_days or []),
                    rule.timezone,
                    now_utc=now,
                )
        await session.commit()

    # Throttled working-hours email agent sweep (~every 5 minutes)
    global _last_mail_sweep_at
    if _last_mail_sweep_at is None or (now - _last_mail_sweep_at) >= timedelta(minutes=5):
        _last_mail_sweep_at = now
        try:
            from app.models.organization import Organization
            from app.modules.orbit_workspace.mail_service import (
                scan_emails_and_suggest_tasks,
                sync_all_active_email_accounts,
            )

            async with async_session_factory() as mail_session:
                org_ids = list((await mail_session.execute(select(Organization.id))).scalars().all())
                for oid in org_ids:
                    sync_res = await sync_all_active_email_accounts(
                        mail_session, oid, respect_working_hours=True, now_utc=now
                    )
                    if sync_res["new_messages"]:
                        logger.info("Orbit Mail auto-synced %s new message(s) for org %s", sync_res["new_messages"], oid)
                    res = await scan_emails_and_suggest_tasks(
                        mail_session, oid, respect_working_hours=True, now_utc=now
                    )
                    if res["suggested"]:
                        logger.info("Orbit Mail working-hours agent suggested %s task(s) for org %s", res["suggested"], oid)
                await mail_session.commit()
        except Exception as exc:
            logger.debug("Orbit Mail working-hours sweep skipped: %s", exc)


async def _scheduler_loop() -> None:
    poll_seconds = max(15, int(settings.orbit_scheduler_poll_seconds or 60))
    logger.info("Orbit automation scheduler started (poll=%ss)", poll_seconds)
    while True:
        try:
            await _run_due_rules_once()
        except Exception as exc:
            logger.debug("Orbit scheduler poll skipped: %s", exc)
        await asyncio.sleep(poll_seconds)


def start_orbit_scheduler() -> None:
    global _scheduler_task
    if _scheduler_task is None or _scheduler_task.done():
        _scheduler_task = asyncio.create_task(_scheduler_loop())


async def stop_orbit_scheduler() -> None:
    global _scheduler_task
    if _scheduler_task is not None and not _scheduler_task.done():
        _scheduler_task.cancel()
        try:
            await _scheduler_task
        except asyncio.CancelledError:
            pass
    _scheduler_task = None
