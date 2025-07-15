"""
URL configuration for hr_portal project.

The `urlpatterns` list routes URLs to views. For more information please see:
https://docs.djangoproject.com/en/5.2/topics/http/urls/

Examples:
Function views
    1. Import: from my_app import views
    2. Add URL: path('', views.home, name='home')

Class-based views
    1. Import: from other_app.views import Home
    2. Add URL: path('', Home.as_view(), name='home')

Including another URLconf
    1. Import: from django.urls import include, path
    2. Add URL: path('blog/', include('blog.urls'))
"""

from django.contrib import admin
from django.urls import path, include
from hr_system import views
from django.contrib.auth import views as auth_views  # Django's built-in auth views

urlpatterns = [
    # Admin site URLs
    path('admin/', admin.site.urls),

    # Custom login view for user authentication
    path('login/', views.login_view, name='login'),

    # Logout view using Django's built-in LogoutView
    # Redirects to login page after logout
    path('logout/', auth_views.LogoutView.as_view(next_page='login'), name='logout'),

    # Dashboard route - directs users based on role or status
    path('dashboard/', views.dashboard_router, name='dashboard'),

    # Optional direct views for adding employees and marks
    path('add-employee/', views.add_employee, name='add_employee'),
    path('add-marks/<int:employee_id>/', views.add_marks, name='add_marks'),

    # Include all URLs defined in hr_system app under 'employees/' path
    path('employees/', include(('hr_system.urls', 'hr_system'), namespace='hr_system')),
]
