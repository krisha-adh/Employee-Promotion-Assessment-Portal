from django.db import models
from django.contrib.auth.models import User


class EmployeeProfile(models.Model):
    """
    Extends Django's built-in User model with employee-specific information.
    """
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    employee_id = models.CharField(
        max_length=10,
        unique=True,
        help_text="Unique employee identifier, e.g. EMP001"
    )
    department = models.CharField(
        max_length=100,
        help_text="Department name, e.g. HR, Digital Operations"
    )
    phone = models.CharField(max_length=15, blank=True, null=True)
    date_joined = models.DateField(auto_now_add=True)
    password_changed = models.BooleanField(default=False)
    applied_role = models.CharField(max_length=100, default='unassigned')
    first_login = models.BooleanField(default=True)

    promotion_role_applies = models.CharField(
        max_length=100,
        blank=True,
        null=True,
        help_text="Role the employee has applied for promotion"
    )

    def __str__(self):
        # Display username and employee ID for easier identification in admin and queries
        return f"{self.user.username} ({self.employee_id})"


class Marks(models.Model):
    """
    Stores written test and interview marks for an employee.
    Linked one-to-one with EmployeeProfile.
    """
    employee = models.OneToOneField(EmployeeProfile, on_delete=models.CASCADE)
    written_test = models.FloatField(null=True, blank=True)
    interview = models.FloatField(null=True, blank=True)

    @property
    def total_score(self):
        """
        Calculates the total score as the sum of written test and interview scores.
        Returns None if either score is missing.
        """
        if self.written_test is not None and self.interview is not None:
            return self.written_test + self.interview
        return None

    @property
    def has_passed(self):
        """
        Returns True if both written test and interview scores are at least 40.
        """
        return (
            self.written_test is not None and
            self.interview is not None and
            self.written_test >= 40 and
            self.interview >= 40
        )

    def __str__(self):
        return f"Marks for {self.employee.user.username}"


class Report(models.Model):
    """
    Represents a generated report with a timestamp and a name.
    """
    generated_at = models.DateTimeField(auto_now_add=True)
    name = models.CharField(max_length=255, default='Unnamed Report')

    def __str__(self):
        return f"{self.name} - {self.generated_at.strftime('%Y-%m-%d %H:%M')}"


class ArchivedEmployee(models.Model):
    """
    Stores archived employee data related to a specific report.
    Contains employee details and their marks at the time of archiving.
    """
    report = models.ForeignKey(
        Report,
        on_delete=models.CASCADE,
        related_name='archived_employees'
    )
    username = models.CharField(max_length=150)
    employee_id = models.CharField(max_length=50)
    department = models.CharField(max_length=100)
    applied_role = models.CharField(max_length=100)

    written_test = models.IntegerField(null=True, blank=True)
    interview = models.IntegerField(null=True, blank=True)
    total_score = models.IntegerField(null=True, blank=True)

    has_passed = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.username} ({self.employee_id})"


class TemporaryPassword(models.Model):
    """
    Stores a temporary plaintext password for a user.
    Used for password reset or initial setup processes.
    """
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    plaintext_password = models.CharField(max_length=128)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Temporary password for {self.user.username}"
