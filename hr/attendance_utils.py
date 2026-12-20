import calendar
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.conf import settings
from django.utils import timezone

from .models import Attendance, LeaveRequest

STATUS_UI = {
    "PRESENT": ("success", "Present"),
    "LATE": ("warning", "Late"),
    "LEAVE": ("info", "On leave"),
    "ABSENT": ("danger", "Absent"),
    "OFF": ("secondary", "Day off"),
    "NOT_YET": ("secondary", "Not yet"),
}


def is_late(now):
    limit = datetime.combine(now.date(), settings.WORK_START) + timedelta(minutes=settings.LATE_GRACE_MINUTES)
    return now.time() > limit.time()


def calc_hours(t_in, t_out):
    d = date(2000, 1, 1)
    seconds = (datetime.combine(d, t_out) - datetime.combine(d, t_in)).total_seconds()
    return round(Decimal(max(seconds, 0)) / Decimal(3600), 2)


def month_rows(employee, year, month):
    """One row per day of the month plus a summary dict."""
    today = timezone.localdate()
    last = calendar.monthrange(year, month)[1]
    first_day, last_day = date(year, month, 1), date(year, month, last)

    records = {a.date: a for a in Attendance.objects.filter(
        employee=employee, date__range=(first_day, last_day))}
    leaves = list(LeaveRequest.objects.filter(
        employee=employee, status="APPROVED",
        start_date__lte=last_day, end_date__gte=first_day))

    def on_leave(d):
        return any(l.start_date <= d <= l.end_date for l in leaves)

    std = Decimal(str(settings.STANDARD_HOURS))
    summary = {"present": 0, "late": 0, "leave": 0, "absent": 0,
               "hours": Decimal(0), "overtime": Decimal(0)}
    keys = {"PRESENT": "present", "LATE": "late", "LEAVE": "leave", "ABSENT": "absent"}
    rows = []

    for n in range(1, last + 1):
        d = date(year, month, n)
        rec = records.get(d)
        if rec:
            status = rec.status
        elif d.weekday() == 6:
            status = "OFF"
        elif on_leave(d):
            status = "LEAVE"
        elif d < today:
            status = "ABSENT"
        elif d == today:
            status = "NOT_YET"
        else:
            status = ""          # future day

        if d > today and not rec:
            continue

        badge, label = STATUS_UI.get(status, ("secondary", status))
        if status in keys:
            summary[keys[status]] += 1
        if rec:
            summary["hours"] += rec.working_hours
            summary["overtime"] += max(Decimal(0), rec.working_hours - std)

        rows.append({"date": d, "status": status, "badge": badge, "label": label, "rec": rec})

    return rows, summary