from django.contrib import admin
from .models import *

for m in [Department, Position, Employee, LeaveBalance, LeaveRequest,
          Attendance, PayrollConfig, PayrollRun, Payslip]:
    admin.site.register(m)

# Register your models here.
