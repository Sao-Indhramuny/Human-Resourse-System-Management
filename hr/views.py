from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from accounts.decorators import role_required
from .forms import DepartmentForm, PositionForm, EmployeeForm
from .models import Department, Position, Employee
from datetime import date
from django.db import transaction
from django.http import HttpResponseForbidden
from django.utils import timezone
from django.views.decorators.http import require_POST
from accounts.models import AuditLog
from .forms import LeaveRequestForm
from .leave_utils import get_balance
from .models import LeaveRequest
from .attendance_utils import month_rows, calc_hours, is_late
from .models import Attendance

@login_required
def dashboard(request):
    emp = request.user.employee
    today = date.today()
    ctx = {
        "employee": emp,
        "balances": [get_balance(emp, today.year, t) for t in ("ANNUAL", "SICK")],
        "my_pending": emp.leave_requests.filter(status="PENDING").count(),
        "recent": emp.leave_requests.order_by("-created_at")[:5],
    }
    if emp.role in ("ADMIN", "MANAGER"):
        ctx["to_approve"] = _approvable(emp).count()

    if emp.role == "MANAGER":
        team = emp.team_members.filter(is_active=True).select_related("position")
        ctx["team"] = team
        ctx["team_on_leave"] = LeaveRequest.objects.filter(
            employee__in=team, status="APPROVED",
            start_date__lte=today, end_date__gte=today).select_related("employee")
        ctx["team_pending"] = _approvable(emp).select_related("employee")[:5]

    if emp.role == "ADMIN":
        ctx["total_employees"] = Employee.objects.filter(is_active=True).count()
        ctx["total_departments"] = Department.objects.count()
        ctx["on_leave_today"] = LeaveRequest.objects.filter(
            status="APPROVED", start_date__lte=today, end_date__gte=today).count()
    return render(request, "dashboard.html", ctx)


# ---------- generic helpers ----------
def _form_view(request, form_class, instance, title, success_url):
    form = form_class(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Saved successfully.")
        return redirect(success_url)
    return render(request, "form.html", {"form": form, "title": title, "back": success_url})


def _delete_view(request, model, pk, success_url):
    obj = get_object_or_404(model, pk=pk)
    if request.method == "POST":
        obj.delete()
        messages.success(request, "Deleted.")
        return redirect(success_url)
    return render(request, "confirm_delete.html", {"obj": obj, "back": success_url})


# ---------- Departments ----------
@role_required("ADMIN")
def department_list(request):
    return render(request, "department_list.html", {"items": Department.objects.all()})

@role_required("ADMIN")
def department_form(request, pk=None):
    inst = get_object_or_404(Department, pk=pk) if pk else None
    return _form_view(request, DepartmentForm, inst, "Department", "/departments/")

@role_required("ADMIN")
def department_delete(request, pk):
    return _delete_view(request, Department, pk, "/departments/")


# ---------- Positions ----------
@role_required("ADMIN")
def position_list(request):
    return render(request, "position_list.html", {"items": Position.objects.select_related("department")})

@role_required("ADMIN")
def position_form(request, pk=None):
    inst = get_object_or_404(Position, pk=pk) if pk else None
    return _form_view(request, PositionForm, inst, "Position", "/positions/")

@role_required("ADMIN")
def position_delete(request, pk):
    return _delete_view(request, Position, pk, "/positions/")


# ---------- Employees ----------
@role_required("ADMIN")
def employee_list(request):
    q = request.GET.get("q", "")
    items = Employee.objects.select_related("department", "position")
    if q:
        items = items.filter(full_name__icontains=q) | items.filter(email__icontains=q)
    return render(request, "employee_list.html", {"items": items, "q": q})

@role_required("ADMIN")
def employee_form(request, pk=None):
    inst = get_object_or_404(Employee, pk=pk) if pk else None
    return _form_view(request, EmployeeForm, inst, "Employee", "/employees/")

@role_required("ADMIN")
def employee_delete(request, pk):
    return _delete_view(request, Employee, pk, "/employees/")


# ---------- Leave ----------
@login_required
def leave_my(request):
    emp = request.user.employee
    year = date.today().year
    balances = [get_balance(emp, year, t) for t in ("ANNUAL", "SICK", "UNPAID")]
    reqs = emp.leave_requests.select_related("reviewed_by").order_by("-created_at")
    return render(request, "leave_my.html", {"balances": balances, "reqs": reqs})


@login_required
def leave_new(request):
    emp = request.user.employee
    form = LeaveRequestForm(request.POST or None, employee=emp)
    if request.method == "POST" and form.is_valid():
        lr = form.save(commit=False)
        lr.employee = emp
        lr.days = form.cleaned_data["days"]
        lr.save()
        messages.success(request, "Leave request submitted.")
        return redirect("/leave/")
    return render(request, "form.html", {"form": form, "title": "Request leave", "back": "/leave/"})


@login_required
@require_POST
def leave_cancel(request, pk):
    lr = get_object_or_404(LeaveRequest, pk=pk, employee=request.user.employee, status="PENDING")
    lr.status = "CANCELLED"
    lr.save()
    messages.success(request, "Request cancelled.")
    return redirect("/leave/")


def _approvable(emp):
    qs = LeaveRequest.objects.filter(status="PENDING").exclude(employee=emp)
    if emp.role == "ADMIN":
        return qs
    return qs.filter(employee__manager=emp)


@role_required("ADMIN", "MANAGER")
def leave_approvals(request):
    reqs = _approvable(request.user.employee).select_related("employee")
    return render(request, "leave_approvals.html", {"reqs": reqs})


@role_required("ADMIN", "MANAGER")
@require_POST
def leave_decide(request, pk, action):
    if action not in ("approve", "reject"):
        return HttpResponseForbidden("Invalid action.")
    emp = request.user.employee
    lr = get_object_or_404(LeaveRequest, pk=pk, status="PENDING")

    if not _approvable(emp).filter(pk=pk).exists():
        AuditLog.objects.create(actor_email=request.user.email, action="ACCESS_DENIED",
                                detail=f"Tried to {action} leave #{pk} outside their scope",
                                ip_address=request.META.get("REMOTE_ADDR"))
        return HttpResponseForbidden("You cannot review this request.")

    with transaction.atomic():
        if action == "approve":
            if lr.leave_type != "UNPAID":
                bal = get_balance(lr.employee, lr.start_date.year, lr.leave_type)
                if lr.days > bal.remaining:
                    messages.error(request, "Employee no longer has enough balance.")
                    return redirect("/leave/approvals/")
                bal.used_days += lr.days
                bal.save()
            lr.status = "APPROVED"
        else:
            lr.status = "REJECTED"
        lr.reviewed_by = emp
        lr.reviewed_at = timezone.now()
        lr.review_comment = request.POST.get("comment", "")[:255]
        lr.save()

    AuditLog.objects.create(actor_email=request.user.email, action=f"LEAVE_{action.upper()}D",
                            detail=f"Leave #{pk} of {lr.employee.email} ({lr.days} days)",
                            ip_address=request.META.get("REMOTE_ADDR"))
    messages.success(request, f"Request {lr.status.lower()}.")
    return redirect("/leave/approvals/")


# ---------- Attendance ----------
def _parse_month(request):
    today = timezone.localdate()
    try:
        y, m = map(int, request.GET.get("month", "").split("-"))
        date(y, m, 1)
    except Exception:
        y, m = today.year, today.month
    return y, m


def _attendance_scope(emp):
    if emp.role == "ADMIN":
        return Employee.objects.filter(is_active=True)
    return emp.team_members.filter(is_active=True)


def _attendance_page(request, person, is_self):
    y, m = _parse_month(request)
    rows, summary = month_rows(person, y, m)
    today_rec = Attendance.objects.filter(employee=person, date=timezone.localdate()).first()
    return render(request, "attendance_detail.html", {
        "person": person, "is_self": is_self, "rows": rows, "summary": summary,
        "today_rec": today_rec, "month_value": f"{y}-{m:02d}",
    })


@login_required
def attendance_my(request):
    return _attendance_page(request, request.user.employee, True)


@role_required("ADMIN", "MANAGER")
def attendance_employee(request, pk):
    emp = request.user.employee
    if not _attendance_scope(emp).filter(pk=pk).exists():
        AuditLog.objects.create(actor_email=request.user.email, action="ACCESS_DENIED",
                                detail=f"Tried to view attendance of employee #{pk}",
                                ip_address=request.META.get("REMOTE_ADDR"))
        return HttpResponseForbidden("You cannot view this employee's attendance.")
    person = get_object_or_404(Employee, pk=pk)
    return _attendance_page(request, person, person.pk == emp.pk)


@role_required("ADMIN", "MANAGER")
def attendance_team(request):
    y, m = _parse_month(request)
    people = _attendance_scope(request.user.employee).select_related("department")
    data = [{"emp": p, "s": month_rows(p, y, m)[1]} for p in people]
    return render(request, "attendance_team.html", {"data": data, "month_value": f"{y}-{m:02d}"})


@login_required
@require_POST
def attendance_check_in(request):
    emp = request.user.employee
    now = timezone.localtime()
    today = now.date()

    if today.weekday() == 6:
        messages.error(request, "Sunday is a day off.")
        return redirect("/attendance/")
    if LeaveRequest.objects.filter(employee=emp, status="APPROVED",
                                   start_date__lte=today, end_date__gte=today).exists():
        messages.error(request, "You are on approved leave today.")
        return redirect("/attendance/")

    rec, created = Attendance.objects.get_or_create(
        employee=emp, date=today,
        defaults={"check_in": now.time().replace(microsecond=0),
                  "status": "LATE" if is_late(now) else "PRESENT"})
    if created:
        messages.success(request, f"Checked in at {rec.check_in:%H:%M}.")
    else:
        messages.warning(request, "You already checked in today.")
    return redirect("/attendance/")


@login_required
@require_POST
def attendance_check_out(request):
    emp = request.user.employee
    now = timezone.localtime()
    rec = Attendance.objects.filter(employee=emp, date=now.date()).first()

    if not rec or not rec.check_in:
        messages.error(request, "Please check in first.")
    elif rec.check_out:
        messages.warning(request, "You already checked out today.")
    else:
        rec.check_out = now.time().replace(microsecond=0)
        rec.working_hours = calc_hours(rec.check_in, rec.check_out)
        rec.save()
        messages.success(request, f"Checked out at {rec.check_out:%H:%M}. Worked {rec.working_hours} hours.")
    return redirect("/attendance/")