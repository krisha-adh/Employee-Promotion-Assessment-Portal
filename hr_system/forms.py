from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.views import PasswordChangeView
from django.urls import reverse_lazy
import re
from .models import EmployeeProfile, Marks


def validate_password_complexity(password):
    """
    Validate password complexity requirements:
    - Minimum 8 characters
    - At least one uppercase letter
    - At least one lowercase letter
    - At least one digit
    - At least one special character
    Raises ValidationError if criteria are not met.
    """
    if len(password) < 8:
        raise forms.ValidationError("Password must be at least 8 characters long.")
    if not re.search(r'[A-Z]', password):
        raise forms.ValidationError("Password must contain at least one uppercase letter.")
    if not re.search(r'[a-z]', password):
        raise forms.ValidationError("Password must contain at least one lowercase letter.")
    if not re.search(r'\d', password):
        raise forms.ValidationError("Password must contain at least one digit.")
    if not re.search(r'[\W_]', password):
        raise forms.ValidationError("Password must contain at least one special character.")


class UserForm(forms.ModelForm):
    """
    Simplified form for admin to create new users without password fields,
    since the password will be set to a default value in the view.
    """
    class Meta:
        model = User
        fields = ['username', 'email']

    def clean_username(self):
        username = self.cleaned_data['username']
        if User.objects.filter(username=username).exists():
            raise forms.ValidationError("Username already exists.")
        return username

    def clean_email(self):
        email = self.cleaned_data['email']
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError("Email already exists.")
        return email

class EmployeeProfileForm(forms.ModelForm):
    """
    Form to input EmployeeProfile fields with validation on phone, employee_id,
    department, and applied_role fields.
    """
    phone = forms.CharField(required=True)
    employee_id = forms.CharField(required=True)
    department = forms.CharField(required=True)
    applied_role = forms.CharField(required=True)

    class Meta:
        model = EmployeeProfile
        fields = ['employee_id', 'department', 'phone', 'applied_role']

    def clean_phone(self):
        phone = self.cleaned_data['phone']
        # Validate phone number: 7-15 digits, optional leading +
        if not re.fullmatch(r'\+?\d{7,15}', phone):
            raise forms.ValidationError("Enter a valid phone number with 7-15 digits, optional leading +.")
        return phone

    def clean_employee_id(self):
        employee_id = self.cleaned_data['employee_id']
        # Validate employee ID: alphanumeric characters and dashes only
        if not re.fullmatch(r'[A-Za-z0-9\-]+', employee_id):
            raise forms.ValidationError("Employee ID must be alphanumeric (letters, numbers, dashes only).")
        return employee_id

    def clean_department(self):
        return self.cleaned_data['department'].strip()

    def clean_applied_role(self):
        return self.cleaned_data['applied_role'].strip()


class MarksForm(forms.ModelForm):
    """
    Form for entering Marks with validation on written_test and interview scores.
    Scores must be between 0 and 100.
    """
    class Meta:
        model = Marks
        fields = ['written_test', 'interview']

    def clean_written_test(self):
        wt = self.cleaned_data['written_test']
        if wt is not None and (wt < 0 or wt > 100):
            raise forms.ValidationError("Written test score must be between 0 and 100.")
        return wt

    def clean_interview(self):
        interview = self.cleaned_data['interview']
        if interview is not None and (interview < 0 or interview > 100):
            raise forms.ValidationError("Interview score must be between 0 and 100.")
        return interview


class EmployeeCreationForm(forms.Form):
    """
    Basic form for employee creation with fields: full name, username,
    phone, department, and employee ID.
    Includes validation for unique username and phone format.
    """
    first_name = forms.CharField(label='Full Name', max_length=150)
    username = forms.CharField(max_length=150)
    phone = forms.CharField(max_length=15)
    department = forms.CharField(max_length=100)
    employee_id = forms.CharField(max_length=50)

    def clean_username(self):
        username = self.cleaned_data['username']
        if User.objects.filter(username=username).exists():
            raise forms.ValidationError("Username already exists.")
        return username

    def clean_phone(self):
        phone = self.cleaned_data['phone']
        if not re.fullmatch(r'\+?\d{7,15}', phone):
            raise forms.ValidationError("Enter a valid phone number with 7-15 digits, optional leading +.")
        return phone


class EmployeePasswordChangeView(PasswordChangeView):
    """
    Password change view for employee users.
    """
    template_name = 'hr_system/change_password.html'
    success_url = reverse_lazy('hr_system:employee_dashboard')


class CSVUploadForm(forms.Form):
    """
    Form for CSV file uploads with validation:
    - Must be a CSV file
    - File size limit 5 MB
    """
    csv_file = forms.FileField(label="Upload CSV file")

    def clean_csv_file(self):
        file = self.cleaned_data.get('csv_file')
        if file:
            if not file.name.endswith('.csv'):
                raise forms.ValidationError("Only CSV files are allowed.")
            if file.size > 5 * 1024 * 1024:  # 5 MB limit
                raise forms.ValidationError("File size must be under 5MB.")
        return file


class WrittenMarksForm(forms.ModelForm):
    """
    Form to input only written test marks.
    """
    class Meta:
        model = Marks
        fields = ['written_test']

    def clean_written_test(self):
        wt = self.cleaned_data['written_test']
        if wt is not None and (wt < 0 or wt > 100):
            raise forms.ValidationError("Written test score must be between 0 and 100.")
        return wt


class InterviewMarksForm(forms.ModelForm):
    """
    Form to input only interview marks.
    """
    class Meta:
        model = Marks
        fields = ['interview']

    def clean_interview(self):
        interview = self.cleaned_data['interview']
        if interview is not None and (interview < 0 or interview > 100):
            raise forms.ValidationError("Interview score must be between 0 and 100.")
        return interview


class AdminUserCreationForm(forms.ModelForm):
    """
    Admin user creation form with password confirmation and validation.
    """
    password = forms.CharField(widget=forms.PasswordInput)
    confirm_password = forms.CharField(widget=forms.PasswordInput)

    class Meta:
        model = User
        fields = ['username', 'email', 'password']

    def clean_username(self):
        username = self.cleaned_data['username']
        if User.objects.filter(username=username).exists():
            raise forms.ValidationError("Username already exists.")
        return username

    def clean_email(self):
        email = self.cleaned_data['email']
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError("Email already exists.")
        return email

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get("password")
        confirm_password = cleaned_data.get("confirm_password")
        if password and confirm_password:
            if password != confirm_password:
                raise forms.ValidationError("Passwords do not match.")
            validate_password_complexity(password)
        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password"])
        if commit:
            user.save()
        return user


class ReportSearchForm(forms.Form):
    """
    Simple search form for reports with optional name and date filters.
    """
    name = forms.CharField(required=False, label='Report Name')
    date = forms.DateField(
        required=False,
        label='Archived Date',
        widget=forms.DateInput(attrs={'type': 'date'})
    )
