from django import forms
from django.db.models import Sum
from .models import Department, Position, Employee, LeaveRequest, PayrollConfig
from .leave_utils import count_leave_days, get_balance

class BootstrapMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for f in self.fields.values():
            css = "form-select" if isinstance(f.widget, forms.Select) else "form-control"
            f.widget.attrs["class"] = css


class DepartmentForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Department
        fields = ["name", "description"]


class PositionForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Position
        fields = ["title", "department"]


class EmployeeForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Employee
        fields = ["employee_code", "full_name", "email", "phone", "role", "department",
                  "position", "manager", "hire_date", "employment_status",
                  "base_salary", "is_active"]
        widgets = {"hire_date": forms.DateInput(attrs={"type": "date"})}




class LeaveRequestForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = LeaveRequest
        fields = ["leave_type", "start_date", "end_date", "reason"]
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
            "reason": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, employee=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.employee = employee

    def clean(self):
        c = super().clean()
        s, e, t = c.get("start_date"), c.get("end_date"), c.get("leave_type")
        if not (s and e and t):
            return c
        if e < s:
            raise forms.ValidationError("End date cannot be before start date.")
        if s.year != e.year:
            raise forms.ValidationError("Please split requests that cross two years.")
        days = count_leave_days(s, e)
        if days == 0:
            raise forms.ValidationError("The selected dates contain no working days.")

        overlap = LeaveRequest.objects.filter(
            employee=self.employee, status__in=["PENDING", "APPROVED"],
            start_date__lte=e, end_date__gte=s).exists()
        if overlap:
            raise forms.ValidationError("You already have a leave request overlapping these dates.")

        if t != "UNPAID":
            bal = get_balance(self.employee, s.year, t)
            pending = LeaveRequest.objects.filter(
                employee=self.employee, leave_type=t, status="PENDING",
                start_date__year=s.year).aggregate(x=Sum("days"))["x"] or 0
            if days + pending > bal.remaining:
                raise forms.ValidationError(
                    f"Not enough balance. Remaining: {bal.remaining}, "
                    f"pending: {pending}, requested: {days}.")
        c["days"] = days
        return c

class PayrollConfigForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = PayrollConfig
        fields = [
            "name",
            "working_days_per_month",
            "working_hours_per_day",
            "overtime_multiplier",
            "social_security_rate",
            "tax_rate",
        ]
        labels = {
            "social_security_rate": "Social security rate (0.02 = 2%)",
            "tax_rate": "Tax rate (0.05 = 5%)",
        }