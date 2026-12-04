from datetime import timedelta
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from django import template
from django.utils import timezone

register = template.Library()
NAIROBI = ZoneInfo("Africa/Nairobi")


@register.filter
def nairobi(value, fmt="d M Y, H:i"):
    """Render an aware datetime in Africa/Nairobi time."""
    if not value:
        return ""
    from django.utils.dateformat import format as dformat
    if timezone.is_naive(value):
        value = timezone.make_aware(value, timezone.utc)
    return dformat(value.astimezone(NAIROBI), fmt)


@register.filter
def nairobi_input(value):
    """Value for <input type=datetime-local> in Nairobi time."""
    if not value:
        return ""
    return value.astimezone(NAIROBI).strftime("%Y-%m-%dT%H:%M")


@register.filter
def initials(value):
    parts = (value or "").split()
    return ("".join(p[0] for p in parts[:2]) or "?").upper()


@register.filter
def money(value):
    try:
        d = Decimal(value)
    except (InvalidOperation, TypeError):
        return value
    return f"{d:,.0f}" if d == d.to_integral() else f"{d:,.2f}"


@register.filter
def get_item(mapping, key):
    try:
        return mapping.get(key)
    except AttributeError:
        return None


@register.filter
def is_new(value, days=30):
    return bool(value and value >= timezone.now() - timedelta(days=int(days)))


@register.filter
def enrol_badge(status):
    """status -> (css modifier, label)"""
    return {
        "approved": "ok", "paid_pending_approval": "warn", "paid": "warn",
        "initiated": "info", "failed": "bad", "rejected": "bad",
    }.get(status, "navy")


@register.filter
def enrol_label(status):
    return {
        "approved": "Active", "paid_pending_approval": "Awaiting approval", "paid": "Awaiting approval",
        "initiated": "Payment started", "failed": "Payment failed", "rejected": "Declined",
    }.get(status, status)
