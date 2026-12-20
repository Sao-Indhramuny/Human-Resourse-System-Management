"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from hr import views as hr_views
from hr import views as v
from hr import payroll_views as p
from accounts import audit_views
urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("accounts.urls")),
    path("dashboard/", v.dashboard, name="dashboard"),

    path("departments/", v.department_list),
    path("departments/new/", v.department_form),
    path("departments/<int:pk>/edit/", v.department_form),
    path("departments/<int:pk>/delete/", v.department_delete),

    path("positions/", v.position_list),
    path("positions/new/", v.position_form),
    path("positions/<int:pk>/edit/", v.position_form),
    path("positions/<int:pk>/delete/", v.position_delete),

    path("employees/", v.employee_list),
    path("employees/new/", v.employee_form),
    path("employees/<int:pk>/edit/", v.employee_form),
    path("employees/<int:pk>/delete/", v.employee_delete),

    path("leave/", v.leave_my),
    path("leave/new/", v.leave_new),
    path("leave/approvals/", v.leave_approvals),
    path("leave/<int:pk>/cancel/", v.leave_cancel),
    path("leave/<int:pk>/<str:action>/", v.leave_decide),

    path("attendance/", v.attendance_my),
    path("attendance/check-in/", v.attendance_check_in),
    path("attendance/check-out/", v.attendance_check_out),
    path("attendance/team/", v.attendance_team),
    path("attendance/employee/<int:pk>/", v.attendance_employee),

    path("payroll/", p.payroll_list),
    path("payroll/config/", p.payroll_config),
    path("payroll/<int:pk>/", p.payroll_detail),
    path("payroll/<int:pk>/delete/", p.payroll_delete),
    path("payslips/", p.my_payslips),
    path("payslips/<int:pk>/pdf/", p.payslip_pdf),
    path("payslips/<int:pk>/email/", p.payslip_email),
    path("audit/", audit_views.audit_list),
]