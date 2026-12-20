from datetime import timedelta
from decimal import Decimal
from django.conf import settings
from .models import LeaveBalance


def count_leave_days(start, end):
    """Inclusive day count, skipping Sundays."""
    days, d = 0, start
    while d <= end:
        if d.weekday() != 6:
            days += 1
        d += timedelta(days=1)
    return Decimal(days)


def get_balance(employee, year, leave_type):
    bal, _ = LeaveBalance.objects.get_or_create(
        employee=employee, year=year, leave_type=leave_type,
        defaults={"entitled_days": settings.LEAVE_DEFAULTS.get(leave_type, 0)},
    )
    return bal