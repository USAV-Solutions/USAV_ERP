"""
AI Automation Rule Drafter for Orbit Task Calendar & Non-API Import Mode.

Converts natural-language instructions (e.g., "Every weekday at 8:30 AM, import
ShipStation CSV or remind Operations") into a structured AutomationRuleCreate draft.
Uses a zero-cost deterministic parser first and optionally enriches via Gemini if
GEMINI_API_KEY is configured.
"""
import json
import re
from typing import Any, Optional

from app.core.config import settings
from app.modules.orbit_workspace.schemas import AgentDraftRuleResponse, AutomationRuleCreate

PROVIDER_KEYWORDS: list[tuple[str, tuple[str, ...], str]] = [
    ("shipstation", ("shipstation", "ship station", "shipping label", "tracking csv"), "orders"),
    ("amazon_sp", ("amazon", "fba", "seller central"), "orders"),
    ("ebay_usav", ("ebay usav",), "orders"),
    ("ebay_mekong", ("ebay mekong",), "orders"),
    ("ebay_dragon", ("ebay dragon",), "orders"),
    ("ebay_usav", ("ebay",), "orders"),
    ("ecwid", ("ecwid",), "orders"),
    ("walmart", ("walmart",), "orders"),
    ("zoho", ("zoho",), "inventory"),
    ("google_sheets", ("google sheet", "gsheet", "spreadsheet", "sheet"), "task_calendar"),
    ("gmail_imap", ("gmail", "email", "inbox", "imap"), "task_calendar"),
]

DAY_TOKEN_MAP = {
    "monday": "MON",
    "mon": "MON",
    "tuesday": "TUE",
    "tue": "TUE",
    "wednesday": "WED",
    "wed": "WED",
    "thursday": "THU",
    "thu": "THU",
    "friday": "FRI",
    "fri": "FRI",
    "saturday": "SAT",
    "sat": "SAT",
    "sunday": "SUN",
    "sun": "SUN",
}


def _parse_time_hhmm(text: str) -> str:
    lower = text.lower()
    # Match "8:30 am", "8:30pm", "14:00", "9 am", "5pm"
    m = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", lower)
    if m:
        hour = int(m.group(1))
        minute = int(m.group(2) or 0)
        meridiem = m.group(3)
        if meridiem == "pm" and hour < 12:
            hour += 12
        elif meridiem == "am" and hour == 12:
            hour = 0
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return f"{hour:02d}:{minute:02d}"

    m24 = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", lower)
    if m24:
        return f"{int(m24.group(1)):02d}:{int(m24.group(2)):02d}"

    if "morning" in lower:
        return "08:30"
    if "noon" in lower or "midday" in lower:
        return "12:00"
    if "afternoon" in lower:
        return "14:00"
    if "evening" in lower or "end of day" in lower or "eod" in lower:
        return "17:00"
    return "08:30"


def _parse_schedule(text: str) -> tuple[str, list[str]]:
    lower = text.lower()
    if "weekday" in lower or "mon-fri" in lower or "monday to friday" in lower:
        return "SCHEDULE_WEEKLY", ["MON", "TUE", "WED", "THU", "FRI"]
    if "weekend" in lower:
        return "SCHEDULE_WEEKLY", ["SAT", "SUN"]

    explicit_days: list[str] = []
    for word, code in DAY_TOKEN_MAP.items():
        if re.search(rf"\b{word}s?\b", lower) and code not in explicit_days:
            explicit_days.append(code)
    if explicit_days:
        return "SCHEDULE_WEEKLY", explicit_days

    return "SCHEDULE_DAILY", ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]


def _detect_connector(text: str, available_connectors: list[dict[str, Any]]) -> tuple[Optional[dict[str, Any]], str]:
    lower = text.lower()
    by_key = {str(c.get("provider_key")): c for c in available_connectors}
    for provider_key, keywords, default_module in PROVIDER_KEYWORDS:
        if any(kw in lower for kw in keywords):
            return by_key.get(provider_key), default_module
    return None, "task_calendar"


def _deterministic_draft(
    prompt: str,
    available_connectors: list[dict[str, Any]],
    tz_name: str,
) -> AgentDraftRuleResponse:
    lower = prompt.lower()
    schedule_time = _parse_time_hhmm(prompt)
    trigger_type, schedule_days = _parse_schedule(prompt)
    connector, module_key = _detect_connector(prompt, available_connectors)

    if any(k in lower for k in ("watch folder", "folder", "csv", "file drop")):
        non_api_action = "IMPORT_WATCH_FOLDER"
    elif any(k in lower for k in ("google sheet", "gsheet", "sheet", "spreadsheet")):
        non_api_action = "IMPORT_SHEET"
    else:
        non_api_action = "CREATE_CALENDAR_TASK"

    provider_name = connector.get("display_name") if connector else None
    provider_key = connector.get("provider_key") if connector else None
    provider_mode = connector.get("mode") if connector else None

    if provider_name:
        if non_api_action == "IMPORT_WATCH_FOLDER":
            name = f"{provider_name} CSV Auto-Import"
        elif non_api_action == "IMPORT_SHEET":
            name = f"{provider_name} Sheet Sync"
        else:
            name = f"{provider_name} Daily Check-In"
    else:
        short_prompt = prompt.strip()[:56].rstrip(".")
        name = f"Scheduled: {short_prompt}"

    action_config: dict[str, Any] = {
        "action_url": "/admin/organization?tab=connectors" if connector else "/tasks",
    }
    if non_api_action == "IMPORT_WATCH_FOLDER":
        cfg = (connector or {}).get("config_json") or {}
        action_config["watch_folder"] = cfg.get("watch_folder", "")
        action_config["file_glob"] = cfg.get("file_glob", "*.csv")
    elif non_api_action == "IMPORT_SHEET":
        cfg = (connector or {}).get("config_json") or {}
        action_config["sheet_url"] = cfg.get("sheet_url", "")
    else:
        action_config["task_title"] = name
        action_config["priority"] = "MEDIUM"

    non_api_explanation = {
        "IMPORT_WATCH_FOLDER": (
            f"Checks the configured watch folder at {schedule_time} ({', '.join(schedule_days)}) for CSV files; "
            "if none are found, creates a HIGH-priority Task Calendar reminder to upload manually."
        ),
        "IMPORT_SHEET": (
            f"Queues a Google Sheet import at {schedule_time} ({', '.join(schedule_days)}); "
            "if no sheet URL is configured yet, posts a Task Calendar reminder."
        ),
        "CREATE_CALENDAR_TASK": (
            f"Creates a Task Calendar reminder at {schedule_time} ({', '.join(schedule_days)}) "
            "with a direct link to complete the workflow."
        ),
    }[non_api_action]

    if provider_name:
        api_upgrade_explanation = (
            f"Once '{provider_name}' is switched to API_PULL or WEBHOOK in Admin → API & Connectors, "
            "this rule automatically upgrades to API-AUTO live sync at the same schedule."
        )
    else:
        api_upgrade_explanation = (
            "Link a connector anytime to have this rule auto-upgrade to live API sync once credentials are added."
        )

    draft = AutomationRuleCreate(
        name=name[:160],
        description=prompt.strip(),
        module_key=module_key,
        connector_id=connector.get("id") if connector else None,
        trigger_type=trigger_type,  # type: ignore[arg-type]
        schedule_time=schedule_time,
        schedule_days=schedule_days,
        timezone=tz_name,
        non_api_action_type=non_api_action,  # type: ignore[arg-type]
        api_action_type="CONNECTOR_SYNC",
        auto_upgrade_on_api=True,
        action_config_json=action_config,
        created_by_agent=True,
        agent_prompt=prompt.strip(),
        is_enabled=True,
    )

    return AgentDraftRuleResponse(
        draft=draft,
        matched_provider_key=provider_key,
        matched_connector_mode=provider_mode,
        non_api_explanation=non_api_explanation,
        api_upgrade_explanation=api_upgrade_explanation,
        parser_used="deterministic",
    )


def draft_automation_rule(
    prompt: str,
    available_connectors: list[dict[str, Any]],
    tz_name: str = "America/Los_Angeles",
) -> AgentDraftRuleResponse:
    """Draft a validated AutomationRuleCreate from natural language."""
    base = _deterministic_draft(prompt, available_connectors, tz_name)

    if not settings.gemini_api_key:
        return base

    try:
        from google import genai  # type: ignore

        client = genai.Client(api_key=settings.gemini_api_key)
        connector_list = [
            {"id": c.get("id"), "provider_key": c.get("provider_key"), "display_name": c.get("display_name"), "mode": c.get("mode")}
            for c in available_connectors
        ]
        sys_prompt = (
            "Return ONLY a JSON object with keys: name, description, module_key, connector_id, "
            "trigger_type (SCHEDULE_DAILY|SCHEDULE_WEEKLY), schedule_time (HH:MM 24h), "
            "schedule_days (list of MON..SUN), non_api_action_type (IMPORT_SHEET|IMPORT_WATCH_FOLDER|CREATE_CALENDAR_TASK). "
            f"Available connectors: {json.dumps(connector_list)}. "
            f"User request: {prompt}"
        )
        resp = client.models.generate_content(
            model=settings.gemini_model_name or "gemini-2.5-flash",
            contents=sys_prompt,
        )
        raw_text = (getattr(resp, "text", "") or "").strip()
        json_match = re.search(r"\{.*\}", raw_text, re.DOTALL)
        if not json_match:
            return base
        parsed = json.loads(json_match.group(0))
        merged = base.draft.model_dump()
        for key in ("name", "description", "module_key", "connector_id", "trigger_type", "schedule_time", "schedule_days", "non_api_action_type"):
            if key in parsed and parsed[key] is not None:
                merged[key] = parsed[key]
        validated = AutomationRuleCreate.model_validate(merged)
        base.draft = validated
        base.parser_used = "gemini"
        return base
    except Exception:
        return base
