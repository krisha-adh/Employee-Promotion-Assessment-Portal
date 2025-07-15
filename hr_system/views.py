from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth import authenticate, login, update_session_auth_hash,logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.models import User
from django.db.models import F
from .models import EmployeeProfile, Marks, Report, ArchivedEmployee
from .forms import (
    MarksForm, UserForm, EmployeeProfileForm, CSVUploadForm,
    InterviewMarksForm, WrittenMarksForm, AdminUserCreationForm
)

import csv
from django.views.decorators.http import require_POST
from django.utils.timezone import now
from django.core.exceptions import ObjectDoesNotExist 
from django.contrib.auth.forms import AuthenticationForm
import logging
from .models import Report
from django.contrib import messages
from django.db import DatabaseError
from django.db import transaction
from django.core.paginator import Paginator
import re

from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.http import HttpResponse
import csv
import logging
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth import update_session_auth_hash
from django.contrib import messages
from django.shortcuts import render, redirect
from .models import EmployeeProfile



PASSING_THRESHOLD = 40  # Minimum score required to pass marks/tests

# --- Helper Decorators ---

def is_admin(user):
    """
    Check if a user is an admin/staff member.
    Returns True if user is staff, else False.
    Used as a decorator to restrict access.
    """
    return user.is_staff

# --- Authentication Views ---

def login_view(request):
    """
    Handle user login.
    - Redirect authenticated users to dashboard directly.
    - Process POST login form data with Django's AuthenticationForm.
    - On successful login, check if user must force password change on first login.
    - If yes, redirect to force_password_change page.
    - Else redirect to dashboard.
    - On invalid credentials, show error message.
    """
    # Redirect if already logged in
    if request.user.is_authenticated:
        return redirect('hr_system:dashboard')

    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)

            try:
                # If user has employee profile and first_login is True, force password change
                if user.employeeprofile.first_login:
                    return redirect('hr_system:force_password_change')
            except EmployeeProfile.DoesNotExist:
                # If profile doesn't exist, ignore
                pass

            # Otherwise redirect to dashboard
            return redirect('hr_system:dashboard')
        else:
            # Show error if login failed
            messages.error(request, "Invalid username or password.")
    else:
        form = AuthenticationForm()

    # Render login page with the form
    return render(request, 'hr_system/login.html', {'form': form})

logger = logging.getLogger(__name__)  # Logger for this module

@login_required
def change_password(request):
    """
    Allow logged-in users to change their password via standard form.
    - Uses Django's PasswordChangeForm.
    - On successful change, updates session auth hash to prevent logout.
    - For non-staff users, mark password_changed in EmployeeProfile.
    - Show success or error messages accordingly.
    """
    user = request.user

    if request.method == 'POST':
        form = PasswordChangeForm(user=user, data=request.POST)
        if form.is_valid():
            form.save()  # Save new password
            update_session_auth_hash(request, user)  # Keep user logged in

            # Mark password_changed if user is not staff
            if not user.is_staff:
                EmployeeProfile.objects.filter(user=user).update(password_changed=True)

            logger.info("User '%s' changed their password via standard change form.", user.username)
            messages.success(request, 'Your password was changed successfully!')
            return redirect('hr_system:dashboard')
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = PasswordChangeForm(user=user)

    return render(request, 'hr_system/change_password.html', {'form': form})


@login_required
def force_password_change(request):
    """
    Force users on their first login to change their password.
    - Checks EmployeeProfile.first_login flag.
    - If False, redirects to employee dashboard.
    - Otherwise, presents PasswordChangeForm.
    - On success, sets first_login to False and logs user in.
    """
    user = request.user

    try:
        profile = EmployeeProfile.objects.get(user=user)
        if not profile.first_login:
            return redirect('hr_system:employee_dashboard')
    except EmployeeProfile.DoesNotExist:
        profile = None  # In case profile doesn't exist

    if request.method == 'POST':
        form = PasswordChangeForm(user=user, data=request.POST)
        if form.is_valid():
            form.save()
            update_session_auth_hash(request, user)

            if profile:
                profile.first_login = False  # Mark first login complete
                profile.save()

            logger.info("User '%s' completed forced password change.", user.username)
            messages.success(request, 'Password changed. You are now logged in.')
            return redirect('hr_system:employee_dashboard')
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = PasswordChangeForm(user=user)

    return render(request, 'hr_system/force_password_change.html', {'form': form})


def get_client_ip(request):
    """
    Utility function to retrieve the client's IP address from the request.
    - Checks HTTP_X_FORWARDED_FOR (if behind proxy).
    - Falls back to REMOTE_ADDR if no proxy header.
    """
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    # x_forwarded_for can be a comma-separated list of IPs, take the first one
    return x_forwarded_for.split(',')[0] if x_forwarded_for else request.META.get('REMOTE_ADDR')


@login_required
def dashboard_router(request):
    """
    Route logged-in users to the appropriate dashboard:
    - Admin/staff users go to admin dashboard.
    - Regular employees go to employee dashboard.
    """
    if request.user.is_staff:
        return redirect('hr_system:admin_dashboard')
    else:
        return redirect('hr_system:employee_dashboard')


def logout_view(request):
    """
    Log out the current user and redirect to the login page.
    """
    logout(request)
    return redirect('login')

# --- Admin Dashboard ---

@login_required
@user_passes_test(is_admin)  # Only allow admin/staff users to access
def admin_dashboard_view(request):
    PASSING_THRESHOLD = 80  # Higher passing threshold for admin stats

    try:
        # Fetch all employees and all marks, using select_related for efficiency
        employees = EmployeeProfile.objects.all()
        marks_qs = Marks.objects.select_related('employee').all()

        total_employees = employees.count()
        total_passed = 0
        total_failed = 0
        total_written = 0
        total_interview = 0

        count_written = 0
        count_interview = 0
        employees_with_marks = set()  # Track employees who have any marks

        # Loop through each mark record to calculate aggregates
        for m in marks_qs:
            employees_with_marks.add(m.employee.id)

            # Sum written test marks if available
            if m.written_test is not None:
                total_written += m.written_test
                count_written += 1

            # Sum interview marks if available
            if m.interview is not None:
                total_interview += m.interview
                count_interview += 1

            # If no written test, count as failed
            if m.written_test is None:
                total_failed += 1
            else:
                # Calculate total score as written + interview (interview may be None)
                total_score = m.written_test + (m.interview or 0)
                # Check if passing both written and total score criteria
                if m.written_test >= 40 and total_score >= PASSING_THRESHOLD:
                    total_passed += 1
                else:
                    total_failed += 1

        # Employees without any marks are counted as failed
        employees_without_marks = total_employees - len(employees_with_marks)
        total_failed += employees_without_marks

        # Calculate averages safely to avoid division by zero
        avg_written = total_written / count_written if count_written else 0
        avg_interview = total_interview / count_interview if count_interview else 0

        # Prepare context dictionary for template rendering
        context = {
            'total_employees': total_employees,
            'total_passed': total_passed,
            'total_failed': total_failed,
            'avg_written': round(avg_written, 2),
            'avg_interview': round(avg_interview, 2),
        }

    except DatabaseError:
        # Handle DB errors gracefully with a user message
        messages.error(request, "Error loading dashboard data. Please try again later.")
        context = {}

    return render(request, 'hr_system/admin_dashboard.html', context)


# --- Employee Dashboard ---

from django.db.models import F  # For annotation calculations

@login_required
def employee_dashboard_view(request):
    # Redirect staff users to admin dashboard (safety check)
    if request.user.is_staff:
        return redirect('hr_system:admin_dashboard')

    try:
        # Get employee profile linked to logged-in user
        employee = EmployeeProfile.objects.get(user=request.user)
        # Get marks if any, just the first record (assuming one per employee)
        marks = Marks.objects.filter(employee=employee).first()

        has_passed_written = False  # Flag if written test is passed
        show_final_result_button = False  # Flag to show final result button

        if marks and marks.written_test is not None:
            has_passed_written = marks.written_test >= 40  # Check written test pass

            # Only show final result if interview marks are recorded (not pending)
            if marks.interview is not None:
                show_final_result_button = True

        # Get top 3 scorers from the employee's department ordered by total score (written + interview)
        top_scorers = (
            Marks.objects
            .filter(employee__department=employee.department)
            .annotate(total_score_value=F('written_test') + F('interview'))
            .order_by('-total_score_value')[:3]
        )

    except EmployeeProfile.DoesNotExist:
        # If employee profile doesn't exist, prepare empty defaults
        employee = None
        marks = None
        top_scorers = []
        has_passed_written = False
        show_final_result_button = False

    # Render the employee dashboard with the context info
    context = {
        'employee': employee,
        'marks': marks,
        'top_scorers': top_scorers,
        'has_passed_written': has_passed_written,
        'show_final_result_button': show_final_result_button,
    }
    return render(request, 'hr_system/employee_dashboard.html', context)


@login_required
def employee_written_dashboard(request):
    """
    View showing employee's written test status.
    """
    employee = get_object_or_404(EmployeeProfile, user=request.user)
    marks = Marks.objects.filter(employee=employee).first()

    status = ""
    if marks:
        if marks.written_test is not None:
            status = "passed" if marks.written_test >= 40 else "failed"
        else:
            status = "not_attempted"

    return render(request, 'hr_system/employee_written_dashboard.html', {
        'employee': employee,
        'marks': marks,
        'status': status,
    })


@login_required
def employee_interview_dashboard(request):
    """
    View showing employee's interview test status.
    """
    employee = get_object_or_404(EmployeeProfile, user=request.user)
    marks = Marks.objects.filter(employee=employee).first()

    status = ""
    if marks:
        # Only eligible if written test passed
        if marks.written_test is not None and marks.written_test >= 40:
            status = "pending" if marks.interview is None else "completed"
        else:
            status = "not_eligible"

    return render(request, 'hr_system/employee_interview_dashboard.html', {
        'employee': employee,
        'marks': marks,
        'status': status,
    })


@login_required
def employee_final_dashboard(request):
    """
    View showing final overall status (pass/fail/incomplete) after written + interview.
    """
    employee = get_object_or_404(EmployeeProfile, user=request.user)
    marks = Marks.objects.filter(employee=employee).first()

    # Default final status
    final_status = "Not Available"
    if marks:
        written = marks.written_test
        interview = marks.interview

        if written is not None and interview is not None:
            # Both marks present -> Passed if both >= 40 else Failed
            if written >= 40 and interview >= 40:
                final_status = "Passed"
            else:
                final_status = "Failed"
        else:
            final_status = "Incomplete"  # Missing either mark
    else:
        final_status = "No Marks Assigned"  # No marks record

    # Top 3 scorers in same department
    top_scorers = (
        Marks.objects
        .filter(employee__department=employee.department)
        .annotate(total_score_value=F('written_test') + F('interview'))
        .order_by('-total_score_value')[:3]
    )

    context = {
        'employee': employee,
        'marks': marks,
        'top_scorers': top_scorers,
        'final_status': final_status,
    }

    return render(request, 'hr_system/employee_final_dashboard.html', context)


# --- HR/Admin CRUD ---

@login_required
@user_passes_test(lambda u: u.is_staff)
def add_employee(request):
    """
    Admin view to add a new employee without requiring a password input.
    Default password is set internally as 'employee123'.
    """
    if request.method == 'POST':
        # Bind form data
        user_form = UserForm(request.POST)
        profile_form = EmployeeProfileForm(request.POST)

        if user_form.is_valid() and profile_form.is_valid():
            # Save user with default password
            user = user_form.save(commit=False)
            user.set_password("employee123")
            user.save()

            # Link employee profile to user
            profile = profile_form.save(commit=False)
            profile.user = user
            profile.first_login = True  # Flag to force password change
            profile.save()

            messages.success(
                request,
                f"Employee '{user.username}' created successfully with default password."
            )
            return redirect('hr_system:dashboard')
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        user_form = UserForm()
        profile_form = EmployeeProfileForm()

    return render(request, 'hr_system/add_employee.html', {
        'user_form': user_form,
        'profile_form': profile_form,
    })

@login_required
@user_passes_test(is_admin)
def delete_employee(request, user_id):
    """
    Admin view to delete an employee account.
    Admins cannot delete other admin users.
    """
    user = get_object_or_404(User, id=user_id)
    if user.is_staff:
        messages.error(request, "You cannot delete another admin user.")
    else:
        user.delete()
        messages.success(request, "Employee deleted successfully.")
    return redirect('hr_system:dashboard')


@login_required
@user_passes_test(lambda u: u.is_superuser)
def add_admin_user(request):
    """
    Superuser-only view to create another admin or superuser.
    Uses custom AdminUserCreationForm.
    """
    if request.method == 'POST':
        form = AdminUserCreationForm(request.POST)
        make_superuser = request.POST.get('make_superuser') == 'on'

        if form.is_valid():
            user = form.save(commit=False)
            user.is_staff = True
            user.is_superuser = make_superuser
            user.save()

            messages.success(request, f"Admin user '{user.username}' created successfully.")
            return redirect('hr_system:admin_dashboard')
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = AdminUserCreationForm()

    return render(request, 'hr_system/add_admin.html', {'form': form})


# --- Marks Management ---

@login_required
@user_passes_test(is_admin)
def employee_marks_list(request):
    """
    Admin view to see and filter employee marks.
    Supports search, filtering by department/status, and downloading CSV.
    """
    # Get filters from query params
    search_query = request.GET.get('search', '')
    department_filter = request.GET.get('department', '')
    status_filter = request.GET.get('status', '')
    download_csv = request.GET.get('download', '')

    employees = EmployeeProfile.objects.all()

    # Filter by username (search)
    if search_query:
        employees = employees.filter(user__username__icontains=search_query)

    # Filter by department
    if department_filter:
        employees = employees.filter(department=department_filter)

    passing_threshold = 40  # Minimum to pass
    filtered_employees = []

    # Process each employee and attach mark-related status
    for emp in employees:
        marks = Marks.objects.filter(employee=emp).first()
        emp.marks = marks  # Attach marks object to employee for use in template

        if marks:
            # Determine pass/fail/pending status based on written and interview
            if marks.written_test is not None and marks.written_test < passing_threshold:
                written_status = "Fail"
                interview_status = "Fail"
                has_passed = False
            else:
                written_status = "Pending" if marks.written_test is None else "Pass"

                if marks.interview is None:
                    interview_status = "Pending"
                elif marks.interview >= passing_threshold:
                    interview_status = "Pass"
                else:
                    interview_status = "Fail"

                if marks.written_test is None or marks.interview is None:
                    has_passed = None
                else:
                    has_passed = (marks.written_test >= passing_threshold and marks.interview >= passing_threshold)
        else:
            # No marks at all
            written_status = "Pending"
            interview_status = "Pending"
            has_passed = None

        # Store statuses for rendering
        emp.written_status = written_status
        emp.interview_status = interview_status
        emp.has_passed = has_passed

        # Apply status filter logic
        if status_filter == 'pass' and has_passed is True:
            filtered_employees.append(emp)
        elif status_filter == 'fail' and has_passed is False:
            filtered_employees.append(emp)
        elif status_filter == 'pending' and has_passed is None:
            filtered_employees.append(emp)
        elif status_filter == '':
            filtered_employees.append(emp)

    # --- CSV Export ---
    if download_csv == 'csv':
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="employee_marks.csv"'
        writer = csv.writer(response)
        writer.writerow([
            'Username', 'Employee ID', 'Department', 'Written Test', 'Written Status',
            'Interview', 'Interview Status', 'Total Score', 'Role Applied', 'Overall Status'
        ])
        for emp in filtered_employees:
            writer.writerow([
                emp.user.username,
                emp.employee_id,
                emp.department,
                emp.marks.written_test if emp.marks else '-',
                emp.written_status,
                emp.marks.interview if emp.marks else '-',
                emp.interview_status,
                emp.marks.total_score if emp.marks else '-',
                emp.applied_role,
                "Pending" if emp.has_passed is None else ("Passed" if emp.has_passed else "Failed")
            ])
        return response

    # --- Pagination ---
    paginator = Paginator(filtered_employees, 25)  # 25 employees per page
    page = request.GET.get('page', 1)

    try:
        page_obj = paginator.page(page)
    except PageNotAnInteger:
        page_obj = paginator.page(1)
    except EmptyPage:
        page_obj = paginator.page(paginator.num_pages)

    # Serial number offset for table row numbers
    offset = (page_obj.number - 1) * paginator.per_page

    # Unique department list for filter dropdown
    departments = EmployeeProfile.objects.values_list('department', flat=True).distinct()

    return render(request, 'hr_system/employee_marks_list.html', {
        'employees': page_obj,
        'departments': departments,
        'selected_status': status_filter,
        'selected_department': department_filter,
        'search_query': search_query,
        'page_obj': page_obj,
        'offset': offset,
    })


# --- Marks Management ---

@login_required
@user_passes_test(is_admin)
def update_marks(request, employee_id):
    """
    Admin view to update written and interview marks for an employee.
    """
    employee = get_object_or_404(EmployeeProfile, id=employee_id)
    marks, created = Marks.objects.get_or_create(employee=employee)  # Create marks if not already present

    if request.method == 'POST':
        form = MarksForm(request.POST, instance=marks)
        if form.is_valid():
            form.save()
            return redirect('hr_system:employee_marks_list')
    else:
        form = MarksForm(instance=marks)

    return render(request, 'hr_system/update_marks.html', {'form': form, 'employee': employee})


@login_required
@user_passes_test(is_admin)
def add_marks(request, employee_id):
    """
    Admin view to add marks to an employee who has none yet.
    """
    employee = get_object_or_404(EmployeeProfile, id=employee_id)
    if request.method == 'POST':
        form = MarksForm(request.POST)
        if form.is_valid():
            marks = form.save(commit=False)
            marks.employee = employee
            marks.save()
            return redirect('hr_system:dashboard')
    else:
        form = MarksForm()

    return render(request, 'hr_system/update_marks.html', {'form': form, 'employee': employee})


# --- CSV Import Utility ---

from django.db import transaction

@login_required
@user_passes_test(is_admin)
def import_employees_csv(request):
    """
    Allows admin to import or update employee records (including optional marks)
    via a CSV upload. Safeguarded with validations and error handling.
    """
    if request.method == 'POST':
        form = CSVUploadForm(request.POST, request.FILES)
        if form.is_valid():
            csv_file = form.cleaned_data['csv_file']
            decoded_file = csv_file.read().decode('utf-8').splitlines()
            reader = csv.DictReader(decoded_file)

            # Ensure required columns are present
            required_fields = {'username', 'email', 'phone', 'department', 'employee_id', 'applied_role'}
            if not required_fields.issubset(reader.fieldnames):
                messages.error(request, "CSV file is missing required columns.")
                return redirect('hr_system:import_employees_csv')

            updated_count = 0
            added_count = 0
            errors = []

            max_rows = 500  # Safety limit
            with transaction.atomic():
                for idx, row in enumerate(reader, start=1):
                    if idx > max_rows:
                        errors.append("Maximum row limit exceeded (500 rows).")
                        break

                    try:
                        # Basic cleanup
                        username = row['username'].strip()
                        email = row['email'].strip()
                        phone = row['phone'].strip()
                        department = row['department'].strip()
                        employee_id = row['employee_id'].strip()
                        applied_role = row['applied_role'].strip()

                        # Field validations using regex
                        if not re.fullmatch(r'[A-Za-z0-9_\-]+', username):
                            raise ValueError("Invalid username format.")
                        if not re.fullmatch(r'[^@]+@[^@]+\.[^@]+', email):
                            raise ValueError("Invalid email format.")
                        if not re.fullmatch(r'\+?\d{7,15}', phone):
                            raise ValueError("Invalid phone number.")
                        if not re.fullmatch(r'[A-Za-z0-9\- ]+', employee_id):
                            raise ValueError("Invalid employee ID.")
                        if len(department) > 100 or len(applied_role) > 100:
                            raise ValueError("Department or applied role too long.")

                        # Check if user exists
                        try:
                            user = User.objects.get(username=username)
                            # Update email if different
                            if user.email != email:
                                user.email = email
                                user.save()

                            # Update or create EmployeeProfile
                            profile, _ = EmployeeProfile.objects.get_or_create(user=user)
                            profile.phone = phone
                            profile.department = department
                            profile.employee_id = employee_id
                            profile.applied_role = applied_role
                            profile.save()

                            # Optional marks fields
                            written_score = row.get('written_test')
                            interview_score = row.get('interview')

                            marks, _ = Marks.objects.get_or_create(employee=profile)
                            marks.written_test = int(written_score) if written_score and written_score.isdigit() else None
                            marks.interview = int(interview_score) if interview_score and interview_score.isdigit() else None
                            marks.save()

                            updated_count += 1

                        except User.DoesNotExist:
                            # New user and profile creation
                            user = User.objects.create_user(
                                username=username,
                                email=email,
                                password="employee123"
                            )
                            profile = EmployeeProfile.objects.create(
                                user=user,
                                phone=phone,
                                department=department,
                                employee_id=employee_id,
                                applied_role=applied_role,
                                first_login=True
                            )

                            written_score = row.get('written_test')
                            interview_score = row.get('interview')

                            if written_score or interview_score:
                                Marks.objects.create(
                                    employee=profile,
                                    written_test=int(written_score) if written_score and written_score.isdigit() else None,
                                    interview=int(interview_score) if interview_score and interview_score.isdigit() else None
                                )

                            added_count += 1

                    except Exception as e:
                        errors.append(f"Row {idx}: {str(e)}")

            # Report back to admin
            if added_count > 0:
                messages.success(request, f"{added_count} employees imported successfully.")
            if updated_count > 0:
                messages.info(request, f"{updated_count} existing employees updated.")
            if errors:
                messages.error(request, "Some rows failed to import:\n" + "\n".join(errors[:5]))

            return redirect('hr_system:dashboard')
    else:
        form = CSVUploadForm()

    return render(request, 'hr_system/import_employees.html', {'form': form})


# --- Partial Marks Entry ---

@login_required
@user_passes_test(is_admin)
def add_written_marks(request, employee_id):
    """
    Admin view to enter or update written test marks only.
    """
    employee = get_object_or_404(EmployeeProfile, id=employee_id)
    marks, created = Marks.objects.get_or_create(employee=employee)

    if request.method == 'POST':
        form = WrittenMarksForm(request.POST, instance=marks)
        if form.is_valid():
            form.save()
            messages.success(request, f"Written marks updated for {employee.user.username}.")
            return redirect('hr_system:employee_marks_list')
    else:
        form = WrittenMarksForm(instance=marks)

    return render(request, 'hr_system/update_marks.html', {
        'form': form,
        'employee': employee,
        'mark_type': 'Written Test'
    })


@login_required
@user_passes_test(is_admin)
def add_interview_marks(request, employee_id):
    """
    Admin view to enter or update interview marks only.
    """
    employee = get_object_or_404(EmployeeProfile, id=employee_id)
    marks, created = Marks.objects.get_or_create(employee=employee)

    if request.method == 'POST':
        form = InterviewMarksForm(request.POST, instance=marks)
        if form.is_valid():
            form.save()
            messages.success(request, f"Interview marks updated for {employee.user.username}.")
            return redirect('hr_system:employee_marks_list')
    else:
        form = InterviewMarksForm(instance=marks)

    return render(request, 'hr_system/update_marks.html', {
        'form': form,
        'employee': employee,
        'mark_type': 'Interview'
    })


@login_required
@user_passes_test(is_admin)
def update_written_marks(request, employee_id):
    """
    Admin view to explicitly update existing written marks only.
    """
    employee = get_object_or_404(EmployeeProfile, id=employee_id)
    marks = get_object_or_404(Marks, employee=employee)

    if request.method == 'POST':
        form = WrittenMarksForm(request.POST, instance=marks)
        if form.is_valid():
            form.save()
            messages.success(request, f"Written marks updated for {employee.user.username}.")
            return redirect('hr_system:employee_marks_list')
    else:
        form = WrittenMarksForm(instance=marks)

    return render(request, 'hr_system/update_marks.html', {
        'form': form,
        'employee': employee,
        'mark_type': 'Written Test (Update)'
    })


@login_required
@user_passes_test(is_admin)
def update_interview_marks(request, employee_id):
    """
    Allows admin to update only the interview marks of an employee.
    """
    employee = get_object_or_404(EmployeeProfile, id=employee_id)
    marks = get_object_or_404(Marks, employee=employee)

    if request.method == 'POST':
        form = InterviewMarksForm(request.POST, instance=marks)
        if form.is_valid():
            form.save()
            messages.success(request, f"Interview marks updated for {employee.user.username}.")
            return redirect('hr_system:employee_marks_list')
    else:
        form = InterviewMarksForm(instance=marks)

    return render(request, 'hr_system/update_marks.html', {
        'form': form,
        'employee': employee,
        'mark_type': 'Interview (Update)'
    })


@require_POST
@login_required
@user_passes_test(lambda u: u.is_staff)
def archive_and_delete_reports(request):
    """
    Archives all current employee data and deletes them from the system,
    storing the snapshot in a Report model.
    """
    report_name = request.POST.get('report_name', '').strip()
    if not report_name:
        report_name = f"Archived Report - {now().strftime('%Y-%m-%d %H:%M')}"

    timestamp = now()

    with transaction.atomic():
        # Create a new report entry
        report = Report.objects.create(name=report_name, generated_at=timestamp)
        marks_qs = Marks.objects.select_related('employee__user')

        for mark in marks_qs:
            employee = mark.employee
            user = employee.user

            written = mark.written_test if mark.written_test is not None else None
            interview = mark.interview if mark.interview is not None else None
            total = (written or 0) + (interview or 0) if written is not None and interview is not None else None

            has_passed = (
                written is not None and interview is not None and
                written >= 40 and interview >= 40
            )

            # Save archived snapshot
            ArchivedEmployee.objects.create(
                username=user.username,
                employee_id=employee.employee_id,
                department=employee.department,
                applied_role=employee.applied_role,
                written_test=written,
                interview=interview,
                total_score=total,
                has_passed=has_passed,
                report=report
            )

        # Delete all employee-related data
        marks_qs.delete()
        EmployeeProfile.objects.all().delete()
        User.objects.filter(is_staff=False).delete()

    messages.success(request, f"'{report_name}' archived successfully and system reset.")
    return redirect('hr_system:employee_marks_list')


# --- Superadmin-only Decorator ---

# This decorator allows access only to superusers (e.g., head admin)
def superadmin_required(view_func):
    decorated_view_func = login_required(user_passes_test(lambda u: u.is_superuser)(view_func))
    return decorated_view_func


# --- Admin Management Views (Superadmin only) ---

@superadmin_required
def admin_list(request):
    # Show list of all staff users (admin accounts), sorted alphabetically
    admins = User.objects.filter(is_staff=True).order_by('username')
    return render(request, 'hr_system/admin_list.html', {'admins': admins})


@superadmin_required
def delete_admin(request, user_id):
    # Superadmin can delete another admin (but not themselves)
    if request.method == 'POST':
        if request.user.id == user_id:
            messages.error(request, "You cannot delete yourself.")
            return redirect('hr_system:admin_list')
        try:
            user_to_delete = User.objects.get(id=user_id, is_staff=True)
            user_to_delete.delete()
            messages.success(request, f"Admin user '{user_to_delete.username}' deleted successfully.")
        except User.DoesNotExist:
            messages.error(request, "Admin user not found.")
    return redirect('hr_system:admin_list')


# --- Report Management ---

@login_required
@user_passes_test(lambda u: u.is_superuser)
def delete_report(request, report_id):
    # Superadmin can delete a specific archived report
    report = get_object_or_404(Report, id=report_id)
    report_name = report.name
    report.delete()
    messages.success(request, f"Report '{report_name}' has been deleted.")
    return redirect('hr_system:report_history')


# --- CSV Download for Archived Report ---

from django.http import HttpResponse

@login_required
@user_passes_test(lambda u: u.is_staff)
def download_report_csv(request, report_id):
    """
    Allows admin to download a specific archived report as CSV.
    """
    try:
        report = Report.objects.get(id=report_id)
    except Report.DoesNotExist:
        messages.error(request, "Report not found.")
        return redirect('hr_system:report_history')

    # Prepare CSV file response
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="{report.name}.csv"'

    writer = csv.writer(response)
    writer.writerow(['Username', 'Employee ID', 'Department', 'Applied Role', 'Written Test', 'Interview', 'Total Score', 'Status'])

    # Add each archived employee's result to the CSV
    for emp in report.archived_employees.all():
        status = "Passed" if emp.has_passed else "Failed"
        writer.writerow([
            emp.username,
            emp.employee_id,
            emp.department,
            emp.applied_role,
            emp.written_test,
            emp.interview,
            emp.total_score,
            status,
        ])

    return response


# --- Archived Report List with Filters & Pagination ---

@login_required
@user_passes_test(lambda u: u.is_staff)
def report_history(request):
    """
    Displays all archived reports with filtering by name or date,
    and paginated view (3 per page).
    """
    reports = Report.objects.all()

    # Optional filters
    name = request.GET.get("name", "").strip()
    date = request.GET.get("date", "").strip()

    if name:
        reports = reports.filter(name__icontains=name)
    if date:
        reports = reports.filter(generated_at__date=date)

    reports = reports.order_by("-generated_at")

    # Paginate results (3 per page)
    paginator = Paginator(reports, 3)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    return render(request, "hr_system/report_history.html", {
        "page_obj": page_obj,
        "name": name,
        "date": date,
    })


# --- Archived Report Detail View ---

@login_required
@user_passes_test(lambda u: u.is_staff)
def report_detail(request, report_id):
    """
    Displays all employees in a specific archived report.
    """
    report = get_object_or_404(Report, id=report_id)

    # Get all archived employees from this report
    employees = report.archived_employees.all().order_by('username')

    context = {
        'report': report,
        'employees': employees,
    }
    return render(request, 'hr_system/report_detail.html', context)
