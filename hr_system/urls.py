from django.urls import path
from . import views
from django.contrib.auth import views as auth_views

app_name = 'hr_system'

urlpatterns = [
    # Authentication URLs
    path('login/', views.login_view, name='login'),
    path('logout/', auth_views.LogoutView.as_view(next_page='login'), name='logout'),

    # Dashboard URLs
    path('dashboard/', views.dashboard_router, name='dashboard'),  # Redirect based on user role
    path('admin/dashboard/', views.admin_dashboard_view, name='admin_dashboard'),
    path('employee/dashboard/', views.employee_dashboard_view, name='employee_dashboard'),

    # Password management
    path('change-password/', views.change_password, name='change_password'),
    path('force-password-change/', views.force_password_change, name='force_password_change'),

    # Employee CRUD
    path('add-employee/', views.add_employee, name='add_employee'),
    path('employee/delete/<int:user_id>/', views.delete_employee, name='delete_employee'),

    # Admin user creation and management
    path('add-admin/', views.add_admin_user, name='add_admin_user'),
    path('admins/', views.admin_list, name='admin_list'),
    path('admins/delete/<int:user_id>/', views.delete_admin, name='delete_admin'),

    # Marks management
    path('employee-marks/', views.employee_marks_list, name='employee_marks_list'),
    path('<int:employee_id>/edit/', views.update_marks, name='update_marks'),
    path('add-marks/<int:employee_id>/', views.add_marks, name='add_marks'),

    # Separate written and interview marks
    path('add-written-marks/<int:employee_id>/', views.add_written_marks, name='add_written_marks'),
    path('add-interview-marks/<int:employee_id>/', views.add_interview_marks, name='add_interview_marks'),
    path('update-written-marks/<int:employee_id>/', views.update_written_marks, name='update_written_marks'),
    path('update-interview-marks/<int:employee_id>/', views.update_interview_marks, name='update_interview_marks'),

    # Employee-specific dashboards for marks
    path('employee/written/', views.employee_written_dashboard, name='employee_written'),
    path('employee/interview/', views.employee_interview_dashboard, name='employee_interview'),
    path('employee/final/', views.employee_final_dashboard, name='employee_final'),

    # CSV import
    path('import-employees/', views.import_employees_csv, name='import_employees'),

    # Reports management
    path('reports/', views.report_history, name='report_history'),
    path('archive-delete-reports/', views.archive_and_delete_reports, name='archive_and_delete_reports'),
    path('delete-report/<int:report_id>/', views.delete_report, name='delete_report'),
    path('download_report/<int:report_id>/', views.download_report_csv, name='download_report'),
    path('report/<int:report_id>/', views.report_detail, name='report_detail'),
]
