from django.conf import settings
from django.db import models


class Department(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.CharField(max_length=255, blank=True)

    def __str__(self):
        return self.name


class Position(models.Model):
    title = models.CharField(max_length=100)
    department = models.ForeignKey(Department, on_delete=models.CASCADE, related_name="positions")

    class Meta:
        unique_together = ("title", "department")

    def __str__(self):
        return f"{self.title} ({self.department})"


class Employee(models.Model):
    ROLE_CHOICES = [("ADMIN", "Admin/HR"), ("MANAGER", "Manager"), ("EMPLOYEE", "Employee")]
    STATUS_CHOICES = [
        ("ACTIVE", "Active"),
        ("PROBATION", "Probation"),
        ("ON_LEAVE", "On leave"),
        ("TERMINATED", "Terminated"),
    ]

    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True,
                                on_delete=models.SET_NULL, related_name="employee")
    firebase_uid = models.CharField(max_length=128, null=True, blank=True, unique=True)
    employee_code = models.CharField(max_length=20, unique=True)
    full_name = models.CharField(max_length=150)
    email = models.EmailField(unique=True)          # must be the Gmail used to sign in
    phone = models.CharField(max_length=30, blank=True)
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default="EMPLOYEE")
    department = models.ForeignKey(Department, null=True, on_delete=models.SET_NULL, related_name="employees")
    position = models.ForeignKey(Position, null=True, on_delete=models.SET_NULL, related_name="employees")
    manager = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="team_members")
    hire_date = models.DateField()
    employment_status = models.CharField(max_length=12, choices=STATUS_CHOICES, default="ACTIVE")
    base_salary = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.employee_code} - {self.full_name}"


class LeaveBalance(models.Model):
    """Per employee, per year, per leave type. Makes leave balances traceable."""
    LEAVE_TYPES = [("ANNUAL", "Annual"), ("SICK", "Sick"), ("UNPAID", "Unpaid")]

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="leave_balances")
    year = models.PositiveIntegerField()
    leave_type = models.CharField(max_length=10, choices=LEAVE_TYPES)
    entitled_days = models.DecimalField(max_digits=5, decimal_places=1, default=0)
    used_days = models.DecimalField(max_digits=5, decimal_places=1, default=0)

    class Meta:
        unique_together = ("employee", "year", "leave_type")

    @property
    def remaining(self):
        return self.entitled_days - self.used_days


class LeaveRequest(models.Model):
    STATUS_CHOICES = [("PENDING", "Pending"), ("APPROVED", "Approved"),
                      ("REJECTED", "Rejected"), ("CANCELLED", "Cancelled")]

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="leave_requests")
    leave_type = models.CharField(max_length=10, choices=LeaveBalance.LEAVE_TYPES)
    start_date = models.DateField()
    end_date = models.DateField()
    days = models.DecimalField(max_digits=5, decimal_places=1)
    reason = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="PENDING")
    reviewed_by = models.ForeignKey(Employee, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="reviewed_leaves")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_comment = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class Attendance(models.Model):
    STATUS_CHOICES = [("PRESENT", "Present"), ("ABSENT", "Absent"),
                      ("LATE", "Late"), ("LEAVE", "On leave")]

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="attendance")
    date = models.DateField()
    check_in = models.TimeField(null=True, blank=True)
    check_out = models.TimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="PRESENT")
    working_hours = models.DecimalField(max_digits=4, decimal_places=2, default=0)

    class Meta:
        unique_together = ("employee", "date")


class PayrollConfig(models.Model):
    """CONFIGURABLE payroll/tax rules (sample values only, edit in admin)."""
    name = models.CharField(max_length=50, default="Default")
    working_days_per_month = models.PositiveIntegerField(default=26)
    working_hours_per_day = models.DecimalField(max_digits=4, decimal_places=1, default=8)
    overtime_multiplier = models.DecimalField(max_digits=3, decimal_places=2, default=1.5)
    social_security_rate = models.DecimalField(max_digits=5, decimal_places=4, default=0.02)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=4, default=0.05)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} (sample/configurable)"


class PayrollRun(models.Model):
    month = models.PositiveIntegerField()
    year = models.PositiveIntegerField()
    config = models.ForeignKey(PayrollConfig, on_delete=models.PROTECT)
    created_by = models.ForeignKey(Employee, null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("month", "year")


class Payslip(models.Model):
    payroll_run = models.ForeignKey(PayrollRun, on_delete=models.CASCADE, related_name="payslips")
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="payslips")
    base_salary = models.DecimalField(max_digits=12, decimal_places=2)
    days_worked = models.DecimalField(max_digits=5, decimal_places=1)
    overtime_hours = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    overtime_pay = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    gross_pay = models.DecimalField(max_digits=12, decimal_places=2)
    social_security = models.DecimalField(max_digits=12, decimal_places=2)
    tax = models.DecimalField(max_digits=12, decimal_places=2)
    net_pay = models.DecimalField(max_digits=12, decimal_places=2)
    calculation_notes = models.TextField(blank=True)   # step-by-step for traceability

    class Meta:
        unique_together = ("payroll_run", "employee")