import random
from datetime import date, time, timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from hr.attendance_utils import calc_hours
from hr.leave_utils import count_leave_days, get_balance
from hr.models import Attendance, Department, Employee, LeaveRequest, Position
from hr.payroll_utils import get_config

# code, name, role, department, position, monthly salary
PEOPLE = [
    ("DEMO01", "Sokha Chan",   "MANAGER",  "IT",      "Team Lead",       1500),
    ("DEMO02", "Dara Kim",     "EMPLOYEE", "IT",      "Developer",        900),
    ("DEMO03", "Srey Pich",    "EMPLOYEE", "IT",      "Developer",        950),
    ("DEMO04", "Vannak Sok",   "EMPLOYEE", "Finance", "Accountant",       850),
    ("DEMO05", "Chanthy Ly",   "EMPLOYEE", "HR",      "HR Officer",       800),
    ("DEMO06", "Bopha Heng",   "EMPLOYEE", "Sales",   "Sales Executive",  780),
]

# code, type, start offset (days from today), end offset, status, reason
LEAVES = [
    ("DEMO02", "ANNUAL", -30, -28, "APPROVED", "Family trip"),
    ("DEMO03", "SICK",   -12, -11, "APPROVED", "Flu"),
    ("DEMO04", "UNPAID", -20, -20, "APPROVED", "Personal errand"),
    ("DEMO05", "ANNUAL", -15, -15, "REJECTED", "Short notice"),
    ("DEMO02", "ANNUAL",   7,   8, "PENDING",  "Visit hometown"),
    ("DEMO03", "ANNUAL",  10,  12, "PENDING",  "Wedding"),
]


class Command(BaseCommand):
    help = "Create demo departments, employees, leave and attendance (all demo staff have codes DEMO01..)."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true",
                            help="Delete existing demo employees (codes starting with DEMO) and recreate them.")
        parser.add_argument("--manager-email", default="",
                            help="A real Gmail to use for the demo manager, so you can log in as them.")
        parser.add_argument("--employee-email", default="",
                            help="A real Gmail to use for the demo employee, so you can log in as them.")

    def handle(self, *args, **opts):
        today = timezone.localdate()
        rng = random.Random(2026)          # same data every time

        overrides = {"DEMO01": opts["manager_email"].strip().lower(),
                     "DEMO02": opts["employee_email"].strip().lower()}

        # ---- validate before changing anything ----
        emails = {}
        for code, *_ in PEOPLE:
            email = overrides.get(code) or f"demo.{code.lower()}@example.com"
            clash = Employee.objects.filter(email__iexact=email).exclude(employee_code=code).first()
            if clash and not clash.employee_code.startswith("DEMO"):
                raise CommandError(f"{email} already belongs to {clash.full_name}. Use a different email.")
            emails[code] = email

        if opts["reset"]:
            total, _ = Employee.objects.filter(employee_code__startswith="DEMO").delete()
            self.stdout.write(f"Removed old demo data ({total} rows).")
        elif Employee.objects.filter(employee_code__startswith="DEMO").exists():
            self.stdout.write(self.style.WARNING("Demo data already exists. Run with --reset to recreate it."))
            return

        with transaction.atomic():
            get_config()                                   # makes sure payroll rules exist
            hire = date(today.year, 1, 1)
            staff, manager = {}, None

            for code, name, role, dept, title, salary in PEOPLE:
                d, _ = Department.objects.get_or_create(name=dept)
                p, _ = Position.objects.get_or_create(title=title, department=d)
                emp = Employee.objects.create(
                    employee_code=code, full_name=name, email=emails[code], role=role,
                    department=d, position=p, manager=manager, hire_date=hire,
                    employment_status="ACTIVE", base_salary=salary, is_active=True)
                if code == "DEMO01":
                    manager = emp
                staff[code] = emp

            # ---- leave ----
            leave_days = {code: set() for code in staff}
            for code, ltype, a, b, status, reason in LEAVES:
                emp = staff[code]
                start, end = today + timedelta(days=a), today + timedelta(days=b)
                days = count_leave_days(start, end)
                if days == 0:
                    continue
                kwargs = {}
                if status != "PENDING":
                    kwargs = dict(reviewed_by=manager, reviewed_at=timezone.now(),
                                  review_comment="Approved" if status == "APPROVED" else "Rejected: short notice")
                LeaveRequest.objects.create(employee=emp, leave_type=ltype, start_date=start, end_date=end,
                                            days=days, reason=reason, status=status, **kwargs)
                if status == "APPROVED":
                    if ltype != "UNPAID":
                        bal = get_balance(emp, start.year, ltype)
                        bal.used_days += days
                        bal.save()
                    d = start
                    while d <= end:
                        if d.weekday() != 6:
                            leave_days[code].add(d)
                        d += timedelta(days=1)

            # ---- attendance: last 60 days up to yesterday ----
            rows = []
            for code, emp in staff.items():
                for n in range(60, 0, -1):
                    d = today - timedelta(days=n)
                    if d.weekday() == 6 or d < hire or d in leave_days[code]:
                        continue
                    r = rng.random()
                    if r < 0.06:
                        continue                                   # absent: no record
                    if r < 0.18:
                        cin, status = time(8, rng.randint(20, 59)), "LATE"
                    elif rng.random() < 0.5:
                        cin, status = time(7, rng.randint(40, 59)), "PRESENT"
                    else:
                        cin, status = time(8, rng.randint(0, 14)), "PRESENT"
                    if rng.random() < 0.25:                        # overtime day
                        cout = time(rng.choice([17, 18]), rng.choice([0, 15, 30, 45]))
                    else:
                        cout = time(16, rng.randint(0, 25))
                    rows.append(Attendance(employee=emp, date=d, check_in=cin, check_out=cout,
                                           status=status, working_hours=calc_hours(cin, cout)))
            Attendance.objects.bulk_create(rows, batch_size=100)

        self.stdout.write(self.style.SUCCESS(
            f"Created {len(staff)} employees, {LeaveRequest.objects.filter(employee__in=staff.values()).count()} "
            f"leave requests, {len(rows)} attendance records."))
        self.stdout.write(f"Manager login email : {emails['DEMO01']}")
        self.stdout.write(f"Employee login email: {emails['DEMO02']}")
        if not (overrides["DEMO01"] and overrides["DEMO02"]):
            self.stdout.write("Tip: use --manager-email and --employee-email with real Gmail addresses "
                              "so you can sign in as them (example.com addresses cannot log in).")