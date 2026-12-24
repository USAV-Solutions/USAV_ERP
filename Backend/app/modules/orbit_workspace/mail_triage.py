"""
Macro-style email triage (Focus / Signal / Noise), working-hours gating,
and bilingual (English + Vietnamese) AI task suggestion engine for Orbit Mail.
"""
import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.config import settings

WEEKDAY_MAP = {"MON": 0, "TUE": 1, "WED": 2, "THU": 3, "FRI": 4, "SAT": 5, "SUN": 6}

NOISE_KEYWORDS: tuple[str, ...] = (
    "alibaba",
    "unsubscribe",
    "newsletter",
    "promo",
    "promotion",
    "special offer",
    "flash sale",
    "xu hướng",
    "khám phá",
    "thanh lý",
    "giảm giá",
    "sản phẩm hiếm",
    "hàng có sẵn",
    "hàng mẫu",
    "bán chạy",
    "marketing@",
    "offers@",
    "deals@",
)

FOCUS_KEYWORDS: tuple[str, ...] = (
    "[task-vn]",
    "[task]",
    "urgent",
    "khẩn",
    "khẩn cấp",
    "important",
    "zoho project",
    "receiving audit",
    "shortage",
    "purchasing plan",
    "action plan",
    "video production",
    "packing",
    "shipping audit",
    "rma",
    "refund",
    "bổ sung quy trình",
    "rà soát",
    "phân công",
    "điều chỉnh",
    "triển khai",
    "chuẩn hóa",
    "dừng ngay",
    "khôi phục dự án",
)

SIGNAL_KEYWORDS: tuple[str, ...] = (
    "walmart",
    "amazon",
    "ebay",
    "shipstation",
    "bright data",
    "service restrictions",
    "invoice",
    "receipt",
    "tracking",
    "order confirmation",
    "notification",
    "noreply",
    "no-reply",
    "mailer-daemon",
    "alert",
)


def _get_tz(tz_name: str):
    try:
        return ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, Exception):
        return timezone.utc


def is_within_working_hours(
    working_hours_json: Optional[dict[str, Any]],
    now_utc: Optional[datetime] = None,
) -> bool:
    """Return True if now_utc falls inside the account's configured working hours."""
    cfg = working_hours_json or {}
    if not cfg.get("enabled", True):
        return True

    tz = _get_tz(str(cfg.get("timezone") or "Asia/Ho_Chi_Minh"))
    ref = now_utc or datetime.now(timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)
    local_dt = ref.astimezone(tz)

    days_raw = cfg.get("days") or ["MON", "TUE", "WED", "THU", "FRI"]
    allowed_days = {
        WEEKDAY_MAP[str(d).upper()[:3]]
        for d in days_raw
        if str(d).upper()[:3] in WEEKDAY_MAP
    }
    if allowed_days and local_dt.weekday() not in allowed_days:
        return False

    start_str = str(cfg.get("start") or "08:00")
    end_str = str(cfg.get("end") or "18:00")
    try:
        sh, sm = map(int, start_str.split(":"))
        eh, em = map(int, end_str.split(":"))
    except ValueError:
        return True

    current_minutes = local_dt.hour * 60 + local_dt.minute
    start_minutes = sh * 60 + sm
    end_minutes = eh * 60 + em
    if start_minutes <= end_minutes:
        return start_minutes <= current_minutes <= end_minutes
    # Overnight window support
    return current_minutes >= start_minutes or current_minutes <= end_minutes


def classify_email_macro(
    sender_email: Optional[str],
    sender_name: Optional[str],
    subject: Optional[str],
    snippet: Optional[str],
    custom_rules: Optional[list[Any]] = None,
) -> tuple[str, str, int]:
    """
    Classify an email into Macro-style buckets: FOCUS, SIGNAL, or NOISE.
    Returns (bucket, reason, confidence).
    """
    s_email = (sender_email or "").lower()
    s_name = (sender_name or "").lower()
    subj = (subject or "").lower()
    snip = (snippet or "").lower()
    combined = f"{s_email} {s_name} {subj} {snip}"

    # 1. User-defined custom filter rules take highest priority
    for rule in custom_rules or []:
        if not getattr(rule, "is_enabled", True):
            continue
        match_sender = (getattr(rule, "match_sender", None) or "").strip().lower()
        match_subject = (getattr(rule, "match_subject", None) or "").strip().lower()
        sender_hit = bool(match_sender) and (match_sender in s_email or match_sender in s_name)
        subject_hit = bool(match_subject) and (match_subject in subj)
        if (match_sender and match_subject and sender_hit and subject_hit) or (
            match_sender and not match_subject and sender_hit
        ) or (match_subject and not match_sender and subject_hit):
            bucket = str(getattr(rule, "target_bucket", "FOCUS")).upper()
            if bucket not in ("FOCUS", "SIGNAL", "NOISE"):
                bucket = "FOCUS"
            return bucket, f"Custom rule: {getattr(rule, 'name', 'filter')}", 99

    # 2. Noise (promotional / bulk)
    for kw in NOISE_KEYWORDS:
        if kw in combined:
            return "NOISE", f"Matched promotional keyword '{kw}'", 92

    # 3. Signal for explicit automated/service notices (e.g. Bright Data, Walmart seller, noreply)
    # Check before generic 'important' so automated alerts don't crowd the internal Focus tab.
    is_automated_sender = any(tok in s_email for tok in ("noreply", "no-reply", "notification", "mailer-daemon"))
    if is_automated_sender or any(kw in combined for kw in ("bright data", "service restrictions")):
        for kw in SIGNAL_KEYWORDS:
            if kw in combined:
                return "SIGNAL", f"Platform/system notification '{kw}'", 86

    # 4. Focus (urgent / actionable / internal team)
    for kw in FOCUS_KEYWORDS:
        if kw in combined:
            return "FOCUS", f"Actionable operations signal '{kw}'", 90

    if any(dom in s_email for dom in ("@usavshop.com", "@usavsolutions.com")) or (
        "usav" in s_name and "alibaba" not in s_name
    ):
        return "FOCUS", "Internal USAV team communication", 88

    # 5. Signal (marketplace / vendor notifications / automated alerts)
    for kw in SIGNAL_KEYWORDS:
        if kw in combined:
            return "SIGNAL", f"Platform/system notification '{kw}'", 84

    # 5. Default fallback: automated addresses -> SIGNAL, direct humans -> FOCUS
    if "noreply" in s_email or "no-reply" in s_email or "notification" in s_email:
        return "SIGNAL", "Automated sender", 75
    return "FOCUS", "Direct message", 70


def _infer_priority(subject: str, snippet: str) -> str:
    text = f"{subject} {snippet}".lower()
    if any(k in text for k in ("khẩn cấp", "khẩn", "urgent", "dừng ngay", "service restrictions", "critical")):
        return "URGENT"
    if any(k in text for k in ("important", "[task-vn]", "audit", "shortage", "purchasing plan", "action plan", "zoho project")):
        return "HIGH"
    return "MEDIUM"


def _infer_module(subject: str, snippet: str) -> tuple[str, str]:
    text = f"{subject} {snippet}".lower()
    if any(k in text for k in ("receiving", "purchasing", "po ", "vendor", "shortage")):
        return "purchasing", "/purchasing"
    if any(k in text for k in ("order", "đơn hàng", "shipping", "packing", "walmart", "amazon", "ebay", "fulfillment")):
        return "orders", "/orders"
    if any(k in text for k in ("listing", "inventory", "sku", "bose", "manual", "product")):
        return "inventory", "/catalog/inventory"
    return "task_calendar", "/mail"


def suggest_task_from_email(
    subject: str,
    snippet: str,
    sender_name: Optional[str],
    triage_bucket: str,
    now_utc: Optional[datetime] = None,
    priority_override: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    """
    Generate a structured Task Calendar suggestion from a FOCUS or high-signal email.
    Returns None for NOISE messages.
    """
    if triage_bucket == "NOISE":
        return None

    clean_subj = (subject or "").strip()
    if not clean_subj:
        return None

    now = now_utc or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    priority = priority_override or _infer_priority(clean_subj, snippet or "")
    # For SIGNAL emails, only suggest tasks if clearly actionable/urgent
    if triage_bucket == "SIGNAL" and priority == "MEDIUM":
        return None

    module_key, action_url = _infer_module(clean_subj, snippet or "")
    hours_ahead = 4 if priority == "URGENT" else (24 if priority == "HIGH" else 48)
    title = re.sub(r"^(re|fwd|fw|gửi chuyển tiếp):\s*", "", clean_subj, flags=re.IGNORECASE).strip()
    title = title[:180]
    from_label = sender_name or "Email"
    description = f"Suggested from {from_label}: {(snippet or '').strip()[:280]}"

    suggestion: dict[str, Any] = {
        "title": title,
        "description": description,
        "priority": priority,
        "module_key": module_key,
        "due_at": (now + timedelta(hours=hours_ahead)).isoformat(),
        "action_url": action_url,
        "status": "PENDING",
        "created_task_id": None,
        "generated_by": "deterministic",
    }

    if not settings.gemini_api_key:
        return suggestion

    try:
        from google import genai  # type: ignore

        client = genai.Client(api_key=settings.gemini_api_key)
        prompt = (
            "Extract a single concise ERP task from this email. Return ONLY JSON with keys: "
            "title (max 100 chars), description (max 240 chars), "
            "priority (LOW|MEDIUM|HIGH|URGENT), module_key (purchasing|orders|inventory|task_calendar). "
            f"From: {from_label}\nSubject: {clean_subj}\nSnippet: {(snippet or '')[:500]}"
        )
        resp = client.models.generate_content(
            model=settings.gemini_model_name or "gemini-2.5-flash",
            contents=prompt,
        )
        raw_text = (getattr(resp, "text", "") or "").strip()
        m = re.search(r"\{.*\}", raw_text, re.DOTALL)
        if m:
            parsed = json.loads(m.group(0))
            if parsed.get("title"):
                suggestion["title"] = str(parsed["title"])[:180]
            if parsed.get("description"):
                suggestion["description"] = str(parsed["description"])[:320]
            if parsed.get("priority") in ("LOW", "MEDIUM", "HIGH", "URGENT"):
                suggestion["priority"] = parsed["priority"]
            if parsed.get("module_key") in ("purchasing", "orders", "inventory", "task_calendar"):
                suggestion["module_key"] = parsed["module_key"]
            suggestion["generated_by"] = "gemini"
    except Exception:
        pass

    return suggestion
