# hr_system/signals.py

from django.db.models.signals import post_save
from django.contrib.auth.models import User
from django.dispatch import receiver
from .models import EmployeeProfile

@receiver(post_save, sender=User)
def create_employee_profile(sender, instance, created, **kwargs):
    if created and not instance.is_staff:
        EmployeeProfile.objects.get_or_create(user=instance, first_login=True)
