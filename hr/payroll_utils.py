import calendar
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from .attendance_utils import month_rows
from .models import LeaveRequest, PayrollConfig

TWO = Decimal("0.01")


def q(x):
    return Decimal(x).quantize(TWO, rounding=ROUND_HALF_UP)


def D(x):
    return Decimal(str(x))


def get_config():
    cfg = PayrollConfig.objects.filter(is_active=True).order_by("-id").first()
    if cfg is None:
        cfg = PayrollConfig.objects.create()
        cfg.refresh_from_db()
    return cfg


def unpaid_leave_days(employee, year, month):
    last = calendar.monthrange(year, month)[1]
    first_day, last_day = date(year, month, 1), date(year, month, last)
    days = set()
    leaves = LeaveRequest.objects.filter(
        employee=employee, status="APPROVED", leave_type="UNPAID",
        start_date__lte=last_day, end_date__gte=first_day)
    for l in leaves:
        d, end = max(l.start_date, first_day), min(l.end_date, last_day)
        while d <= end:
            if d.weekday() != 6:
                days.add(d)
            d += timedelta(days=1)
    return len(days)


def calculate_payslip(employee, year, month, cfg):
    """Returns a dict of Payslip fields, with step-by-step notes for traceability."""
    _, s = month_rows(employee, year, month)
    absent = s["absent"]
    unpaid_leave = unpaid_leave_days(employee, year, month)

    wd = D(cfg.working_days_per_month) or Decimal(1)
    hours_per_day = D(cfg.working_hours_per_day) or Decimal(1)
    ot_mult, ss_rate, tax_rate = D(cfg.overtime_multiplier), D(cfg.social_security_rate), D(cfg.tax_rate)

    base = D(employee.base_salary)
    daily = base / wd
    unpaid_days = Decimal(absent + unpaid_leave)
    days_worked = max(Decimal(0), wd - unpaid_days)
    basic = q(daily * days_worked)

    hourly = daily / hours_per_day
    ot_hours = s["overtime"]
    ot_pay = q(ot_hours * hourly * ot_mult)

    gross = basic + ot_pay
    ss = q(gross * ss_rate)
    tax = q((gross - ss) * tax_rate)
    net = gross - ss - tax

    notes = "\n".join([
        f"Daily rate = {q(base)} / {wd} working days = {q(daily)}",
        f"Unpaid days = {absent} absent + {unpaid_leave} unpaid leave = {unpaid_days}",
        f"Days worked = {wd} - {unpaid_days} = {days_worked}",
        f"Basic pay = {q(daily)} x {days_worked} = {basic}",
        f"Overtime = {ot_hours} h x {q(hourly)} per hour x {ot_mult} = {ot_pay}",
        f"Gross = {basic} + {ot_pay} = {gross}",
        f"Social security = {gross} x {ss_rate} = {ss}",
        f"Tax = ({gross} - {ss}) x {tax_rate} = {tax}",
        f"Net pay = {gross} - {ss} - {tax} = {net}",
    ])

    return {
        "base_salary": q(base), "days_worked": days_worked.quantize(Decimal("0.1")),
        "overtime_hours": q(ot_hours), "overtime_pay": ot_pay, "gross_pay": gross,
        "social_security": ss, "tax": tax, "net_pay": net, "calculation_notes": notes,
    }