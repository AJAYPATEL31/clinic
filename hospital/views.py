from datetime import timedelta
from functools import wraps
import secrets
from django.conf import settings
from django.core.mail import send_mail
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.views.decorators.cache import never_cache
from django.contrib import messages
from django.db import IntegrityError, transaction
from django.db.models import Q, Count
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from .models import DoctorCategory, Department, LoginLog, CustomUser, DoctorRegister, UserRegistration, UserRegister, PasswordResetOTP
from .forms import (
    AdminLoginForm,
    PatientLoginForm,
    ForgotPasswordForm,
    OTPVerificationForm,
    ResetPasswordForm,
    DoctorCategoryForm,
    DepartmentForm,
    DoctorRegisterForm,
    UserRegisterForm,
)


def admin_required(view_func):
    """
    Task 2: Restrict view access to authenticated admin users only.
    - If user is not authenticated: redirects to login page.
    - If user is authenticated but not an Admin (and not staff/superuser): returns 403 Forbidden
      and displays an access restriction notice.
    """
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(f"{reverse('login')}?next={request.path}")
        if not (request.user.is_superuser or request.user.is_staff or getattr(request.user, 'role', '') == 'Admin'):
            messages.error(request, "Access restricted: Administrator privileges are required to view this page.")
            return render(request, 'hospital/access_denied.html', {
                'title': 'Access Restricted',
                'user': request.user
            }, status=403)
        return view_func(request, *args, **kwargs)
    return _wrapped_view


def get_client_ip(request):
    """Helper to extract visitor IP address for LoginLog"""
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        ip = x_forwarded_for.split(',')[0].strip()
    else:
        ip = request.META.get('REMOTE_ADDR')
    return ip


def get_user_profile_data(user):
    """
    Fetch normalized profile details from UserRegister (with email/UserRegistration fallback)
    and CustomUser for the logged-in user.
    """
    reg_profile = (
        UserRegister.objects.filter(user=user).first()
        or UserRegister.objects.filter(email__iexact=user.email).first()
    )
    fallback_reg = None if reg_profile else (
        UserRegistration.objects.filter(user=user).first()
        or UserRegistration.objects.filter(email__iexact=user.email).first()
    )

    profile_record = reg_profile or fallback_reg
    full_name = (
        profile_record.full_name
        if profile_record and profile_record.full_name
        else (f"{user.first_name} {user.last_name}".strip() or user.email)
    )
    return {
        'record': reg_profile,
        'full_name': full_name,
        'email': profile_record.email if profile_record else user.email,
        'contact_number': (
            (profile_record.contact_number if profile_record else None)
            or user.phone
            or 'Not provided'
        ),
        'role': getattr(reg_profile, 'role', None) or getattr(user, 'role', 'Patient'),
        'department_name': (
            (profile_record.department_name if profile_record else None)
            or 'General Outpatient'
        ),
        'registered_at': (
            profile_record.registered_at
            if profile_record
            else (getattr(user, 'created_at', None) or user.date_joined)
        ),
        'is_active': profile_record.is_active if profile_record else user.is_active,
        'last_login': user.last_login,
    }


# ==========================================
# Day 1 & Day 2: Admin Login & Logout Views
# ==========================================

def admin_login_view(request):
    """
    Day 1 Task 3 & Day 2 Task 1:
    Admin login page using Email & Password via Django's auth system (No signup).
    """
    if request.user.is_authenticated:
        if getattr(request.user, 'role', '') == 'Patient':
            return redirect('patient_dashboard')
        return redirect('dashboard')

    if request.method == 'POST':
        form = AdminLoginForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data.get('email').strip().lower()
            password = form.cleaned_data.get('password')

            # Django's authenticate uses USERNAME_FIELD which is email
            user = authenticate(request, username=email, password=password)

            if user is not None:
                if not user.is_active:
                    messages.error(request, "Your account has been deactivated. Please contact the administrator.")
                elif not (user.is_superuser or user.is_staff or user.role == 'Admin'):
                    messages.error(request, "Access restricted. Only authorized superusers/administrators can log in.")
                else:
                    login(request, user)
                    
                    # Record login in LoginLog model (Day 2 model requirement)
                    LoginLog.objects.create(
                        user=user,
                        login_time=timezone.now(),
                        ip_address=get_client_ip(request),
                        user_agent=request.META.get('HTTP_USER_AGENT', '')[:250],
                        status='Success'
                    )

                    messages.success(request, f"Welcome, {user.first_name or user.email}! Logged in as Superuser / Admin.")
                    next_url = request.GET.get('next')
                    return redirect(next_url if next_url else 'dashboard')
            else:
                messages.error(request, "Invalid email address or password. Please verify your superuser credentials.")
    else:
        form = AdminLoginForm()

    return render(request, 'hospital/login.html', {'form': form})


@login_required(login_url='login')
def admin_logout_view(request):
    """
    Day 2 Task 1: Logout view using Django's auth system.
    """
    logout(request)
    messages.info(request, "You have been logged out successfully. Have a great day!")
    return redirect('login')


# ==========================================
# Day 2: Admin Dashboard (Visible only to logged-in admin users)
# ==========================================

@admin_required
def admin_dashboard_view(request):
    """
    Day 2 Task 2:
    Dashboard page visible only to logged-in admin users.
    Displays metrics, quick actions, recent categories, and login log history.
    """
    total_categories = DoctorCategory.objects.count()
    active_categories = DoctorCategory.objects.filter(is_active=True).count()
    total_departments = Department.objects.count()
    active_departments = Department.objects.filter(is_active=True).count()
    total_doctors = DoctorRegister.objects.count()
    active_doctors = DoctorRegister.objects.filter(is_active=True).count()

    recent_categories = DoctorCategory.objects.select_related('department').order_by('-created_at')[:6]
    departments_summary = Department.objects.annotate(cat_count=Count('doctor_categories'))[:5]
    recent_logins = LoginLog.objects.filter(user=request.user).order_by('-login_time')[:5]
    recent_doctors = DoctorRegister.objects.select_related('department', 'category').order_by('-registration_date')[:5]

    context = {
        'total_categories': total_categories,
        'active_categories': active_categories,
        'total_departments': total_departments,
        'active_departments': active_departments,
        'total_doctors': total_doctors,
        'active_doctors': active_doctors,
        'recent_categories': recent_categories,
        'departments_summary': departments_summary,
        'recent_logins': recent_logins,
        'recent_doctors': recent_doctors,
    }
    return render(request, 'hospital/dashboard.html', context)


# ==========================================
# Day 3: Doctor Category Management (CRUD + Listing Table)
# ==========================================

@admin_required
def category_list_view(request):
    """
    Day 3 Task 1 & Task 3:
    Admin interface for listing doctor categories with search and filter.
    """
    search_query = request.GET.get('q', '').strip()
    selected_dept = request.GET.get('department', '').strip()
    status_filter = request.GET.get('status', '').strip()

    categories = DoctorCategory.objects.select_related('department').all()

    if search_query:
        categories = categories.filter(
            Q(name__icontains=search_query) |
            Q(description__icontains=search_query) |
            Q(department__name__icontains=search_query)
        )

    if selected_dept:
        categories = categories.filter(department_id=selected_dept)

    if status_filter == 'active':
        categories = categories.filter(is_active=True)
    elif status_filter == 'inactive':
        categories = categories.filter(is_active=False)

    departments = Department.objects.filter(is_active=True)

    context = {
        'categories': categories,
        'departments': departments,
        'search_query': search_query,
        'selected_dept': selected_dept,
        'status_filter': status_filter,
        'total_found': categories.count(),
    }
    return render(request, 'hospital/category_list.html', context)


@admin_required
def category_add_view(request):
    """
    Day 3 Task 2: Add doctor category view
    """
    if request.method == 'POST':
        form = DoctorCategoryForm(request.POST)
        if form.is_valid():
            category = form.save()
            messages.success(request, f"Doctor Category '{category.name}' created successfully!")
            return redirect('category_list')
        else:
            messages.error(request, "Please check the form fields and correct the errors below.")
    else:
        form = DoctorCategoryForm()

    departments_exist = Department.objects.exists()
    return render(request, 'hospital/category_form.html', {
        'form': form,
        'title': 'Add New Doctor Category',
        'is_edit': False,
        'departments_exist': departments_exist,
    })


@admin_required
def category_edit_view(request, pk):
    """
    Day 3 Task 2: Edit doctor category view
    """
    category = get_object_or_404(DoctorCategory, pk=pk)

    if request.method == 'POST':
        form = DoctorCategoryForm(request.POST, instance=category)
        if form.is_valid():
            category = form.save()
            messages.success(request, f"Doctor Category '{category.name}' updated successfully!")
            return redirect('category_list')
        else:
            messages.error(request, "Please correct the errors indicated below.")
    else:
        form = DoctorCategoryForm(instance=category)

    return render(request, 'hospital/category_form.html', {
        'form': form,
        'category': category,
        'title': f"Edit Category: {category.name}",
        'is_edit': True,
        'departments_exist': True,
    })


@admin_required
def category_delete_view(request, pk):
    """
    Day 3 Task 2: Delete doctor category view
    """
    category = get_object_or_404(DoctorCategory, pk=pk)

    if request.method == 'POST':
        category_name = category.name
        category.delete()
        messages.success(request, f"Doctor Category '{category_name}' has been deleted successfully.")
        return redirect('category_list')

    return render(request, 'hospital/category_confirm_delete.html', {'category': category})


# ==========================================
# Bonus / Day 2 Department Management Views
# ==========================================

@admin_required
def department_list_view(request):
    """Department listing for managing hospital departments"""
    departments = Department.objects.annotate(doctor_count=Count('doctor_categories')).all()
    return render(request, 'hospital/department_list.html', {'departments': departments})


@admin_required
def department_add_view(request):
    """Add new department view"""
    if request.method == 'POST':
        form = DepartmentForm(request.POST)
        if form.is_valid():
            dept = form.save()
            messages.success(request, f"Department '{dept.name}' added successfully!")
            return redirect('department_list')
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = DepartmentForm()
    return render(request, 'hospital/department_form.html', {'form': form, 'title': 'Add Department', 'is_edit': False})


@admin_required
def department_edit_view(request, pk):
    """Edit department view"""
    dept = get_object_or_404(Department, pk=pk)
    if request.method == 'POST':
        form = DepartmentForm(request.POST, instance=dept)
        if form.is_valid():
            dept = form.save()
            messages.success(request, f"Department '{dept.name}' updated successfully!")
            return redirect('department_list')
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = DepartmentForm(instance=dept)
    return render(request, 'hospital/department_form.html', {'form': form, 'department': dept, 'title': f"Edit Department: {dept.name}", 'is_edit': True})


@admin_required
def department_delete_view(request, pk):
    """Delete department view"""
    dept = get_object_or_404(Department, pk=pk)
    if request.method == 'POST':
        dept_name = dept.name
        dept.delete()
        messages.success(request, f"Department '{dept_name}' deleted successfully.")
        return redirect('department_list')
    return render(request, 'hospital/department_confirm_delete.html', {'department': dept})


# ==========================================
# Task: Manual Doctor Registration & Listing Views
# ==========================================

@admin_required
def doctor_register_view(request):
    """
    Task 1 & 2: Form handling in Django views, input validation, upload & save doctor photo.
    """
    if request.method == 'POST':
        # Handles both text data (POST) and file uploads (FILES)
        form = DoctorRegisterForm(request.POST, request.FILES)
        if form.is_valid():
            doctor = form.save()
            messages.success(request, f"Doctor Dr. {doctor.full_name} has been successfully registered!")
            # Task 3: Display confirmation
            return redirect('doctor_confirmation', pk=doctor.pk)
        else:
            messages.error(request, "Form validation failed. Please correct the highlighted errors below.")
    else:
        form = DoctorRegisterForm()

    departments = Department.objects.filter(is_active=True)
    categories = DoctorCategory.objects.filter(is_active=True).select_related('department')

    return render(request, 'hospital/doctor_register.html', {
        'form': form,
        'departments': departments,
        'categories': categories,
        'title': 'Manual Doctor Registration',
    })


@admin_required
def doctor_confirmation_view(request, pk):
    """
    Task 3: Display confirmation of registered doctor
    """
    doctor = get_object_or_404(DoctorRegister.objects.select_related('department', 'category'), pk=pk)
    return render(request, 'hospital/doctor_confirmation.html', {'doctor': doctor})


@admin_required
def doctor_edit_view(request, pk):
    """
    Task 2: Implement edit doctor functionality with prefilled form
    """
    doctor = get_object_or_404(DoctorRegister, pk=pk)
    if request.method == 'POST':
        # Form handling: pass POST data, uploaded files, and the existing doctor instance
        form = DoctorRegisterForm(request.POST, request.FILES, instance=doctor)
        if form.is_valid():
            doctor = form.save()
            messages.success(request, f"Doctor Dr. {doctor.full_name}'s information has been updated successfully!")
            return redirect('doctor_list')
        else:
            messages.error(request, "Please correct the highlighted errors below before saving.")
    else:
        # GET request: prefill form with existing doctor data
        form = DoctorRegisterForm(instance=doctor)

    departments = Department.objects.filter(is_active=True)
    categories = DoctorCategory.objects.filter(is_active=True).select_related('department')

    return render(request, 'hospital/doctor_edit.html', {
        'form': form,
        'doctor': doctor,
        'departments': departments,
        'categories': categories,
        'title': f"Edit Doctor: Dr. {doctor.full_name}",
        'is_edit': True,
    })




@admin_required
def doctor_list_view(request):
    """
    Task 1: View list of all registered doctors with search, filter, and pagination.
    """
    search_query = request.GET.get('q', '').strip()
    selected_dept = request.GET.get('department', '').strip()
    selected_cat = request.GET.get('category', '').strip()

    doctors_qs = DoctorRegister.objects.select_related('department', 'category').all().order_by('-id')

    if search_query:
        doctors_qs = doctors_qs.filter(
            Q(full_name__icontains=search_query) |
            Q(email__icontains=search_query) |
            Q(phone__icontains=search_query) |
            Q(qualification__icontains=search_query) |
            Q(room_number__icontains=search_query)
        )

    if selected_dept:
        doctors_qs = doctors_qs.filter(department_id=selected_dept)

    if selected_cat:
        doctors_qs = doctors_qs.filter(category_id=selected_cat)

    total_doctors = doctors_qs.count()

    # Pagination: default 6 doctors per page
    per_page = request.GET.get('per_page', 6)
    try:
        per_page = int(per_page)
        if per_page < 1:
            per_page = 6
    except (ValueError, TypeError):
        per_page = 6

    paginator = Paginator(doctors_qs, per_page)
    page_number = request.GET.get('page', 1)
    try:
        page_obj = paginator.get_page(page_number)
    except (PageNotAnInteger, EmptyPage):
        page_obj = paginator.get_page(1)

    departments = Department.objects.filter(is_active=True)
    categories = DoctorCategory.objects.filter(is_active=True)

    return render(request, 'hospital/doctor_list.html', {
        'doctors': page_obj,
        'page_obj': page_obj,
        'paginator': paginator,
        'departments': departments,
        'categories': categories,
        'search_query': search_query,
        'selected_dept': selected_dept,
        'selected_cat': selected_cat,
        'total_doctors': total_doctors,
        'is_paginated': page_obj.has_other_pages(),
    })


@admin_required
def doctor_delete_view(request, pk):
    """Delete a registered doctor"""
    doctor = get_object_or_404(DoctorRegister, pk=pk)
    if request.method == 'POST':
        name = doctor.full_name
        doctor.delete()
        messages.success(request, f"Doctor Dr. {name} has been removed.")
        return redirect('doctor_list')
    return render(request, 'hospital/doctor_confirm_delete.html', {'doctor': doctor})


# ==========================================
# Task 3: User / Staff Registration View
# ==========================================

def user_register_view(request):
    """
    Backend form handler for user registration:
    - Validates form inputs, email uniqueness, and strong password rules.
    - Creates CustomUser account and saves registration data to UserRegister model.
    """
    if request.user.is_authenticated:
        if getattr(request.user, 'role', '') == 'Patient':
            return redirect('patient_dashboard')
        return redirect('dashboard')

    if request.method == 'POST':
        form = UserRegisterForm(request.POST)
        if form.is_valid():
            full_name = form.cleaned_data['full_name']
            email = form.cleaned_data['email']
            contact_number = form.cleaned_data['contact_number']
            role = form.cleaned_data['role']
            password = form.cleaned_data['password']

            name_parts = full_name.split(maxsplit=1)
            first_name = name_parts[0]
            last_name = name_parts[1] if len(name_parts) > 1 else ''

            is_admin = (role == 'Admin')

            try:
                with transaction.atomic():
                    user = CustomUser.objects.create_user(
                        email=email,
                        password=password,
                        first_name=first_name,
                        last_name=last_name,
                        phone=contact_number,
                        role=role,
                        is_staff=is_admin,
                        is_superuser=is_admin,
                        is_active=True
                    )

                    registration = form.save(commit=False)
                    registration.user = user
                    registration.email = email
                    registration.save()
            except IntegrityError:
                form.add_error('email', "An account with this email address already exists.")
                messages.error(request, "Registration failed. This email address is already registered.")
            else:
                request.session['registered_profile_id'] = registration.pk
                messages.success(request, f"Registration successful for {full_name}! You can now sign in with your credentials.")
                return redirect('register_success')
        else:
            messages.error(request, "Registration failed. Please check the highlighted fields below.")
    else:
        form = UserRegisterForm()

    return render(request, 'hospital/register.html', {
        'form': form,
        'title': 'User Registration - Clinic On',
    })


def register_success_view(request):
    """
    Task 1: Display registration success confirmation page with login link.
    """
    reg_id = request.session.get('registered_profile_id')
    registration = None
    if reg_id:
        registration = UserRegister.objects.filter(pk=reg_id).first()

    return render(request, 'hospital/register_success.html', {
        'registration': registration,
        'title': 'Registration Successful - Clinic On',
    })


# ==========================================
# Task 2 & 3: Patient Login & Session Auth Views
# ==========================================

def patient_login_view(request):
    """
    Patient login view using Django authentication and session management.
    Displays clear error on incorrect credentials and redirects to patient dashboard post-login.
    """
    if request.user.is_authenticated and (
        request.session.get('is_patient_logged_in') or getattr(request.user, 'role', '') == 'Patient'
    ):
        return redirect('patient_dashboard')

    if request.method == 'POST':
        form = PatientLoginForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data.get('email', '').strip().lower()
            password = form.cleaned_data.get('password')
            remember_me = form.cleaned_data.get('remember_me', False)

            user = authenticate(request, username=email, password=password)

            if user is not None:
                if not user.is_active:
                    inactive_msg = "Your patient account is inactive. Please contact clinic support."
                    form.add_error(None, inactive_msg)
                    messages.error(request, inactive_msg)
                elif user.role != 'Patient':
                    role_msg = "This portal is for patients only. Please use the Admin / Staff login page."
                    form.add_error(None, role_msg)
                    messages.error(request, role_msg)
                else:
                    login(request, user)

                    # Configure session lifetime based on Remember Me choice
                    request.session.set_expiry(1209600 if remember_me else 0)

                    # Store patient session metadata from fetched profile
                    profile_data = get_user_profile_data(user)
                    display_name = profile_data['full_name']
                    request.session['is_patient_logged_in'] = True
                    request.session['patient_id'] = user.id
                    request.session['patient_email'] = profile_data['email']
                    request.session['patient_name'] = display_name
                    request.session['patient_role'] = profile_data['role']
                    request.session['patient_login_at'] = timezone.localtime(timezone.now()).strftime('%d %b %Y, %I:%M %p')

                    LoginLog.objects.create(
                        user=user,
                        login_time=timezone.now(),
                        ip_address=get_client_ip(request),
                        user_agent=request.META.get('HTTP_USER_AGENT', '')[:250],
                        status='Patient Success'
                    )

                    messages.success(request, f"Welcome back, {display_name}! You are now signed in.")
                    next_url = request.GET.get('next') or request.POST.get('next')
                    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
                        return redirect(next_url)
                    return redirect('patient_dashboard')
            else:
                existing_user = CustomUser.objects.filter(email__iexact=email).first()
                if existing_user:
                    LoginLog.objects.create(
                        user=existing_user,
                        login_time=timezone.now(),
                        ip_address=get_client_ip(request),
                        user_agent=request.META.get('HTTP_USER_AGENT', '')[:250],
                        status='Patient Failed'
                    )
                err_msg = "Invalid email address or password. Please check your credentials and try again."
                form.add_error(None, err_msg)
                messages.error(request, err_msg)
        else:
            messages.error(request, "Please enter a valid email address and password.")
    else:
        form = PatientLoginForm()

    return render(request, 'hospital/patient_login.html', {
        'form': form,
        'title': 'Patient Login - Clinic On',
    })


def patient_required(view_func):
    """
    Restrict view access to authenticated Patient users with an active patient session.
    """
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if (
            not request.user.is_authenticated
            or not request.session.get('is_patient_logged_in')
            or getattr(request.user, 'role', '') != 'Patient'
        ):
            messages.info(request, "Please sign in to access your Patient Portal.")
            return redirect(f"{reverse('patient_login')}?next={request.path}")
        return view_func(request, *args, **kwargs)
    return _wrapped_view


def _patient_base_context(request):
    """Build shared profile and session context for Patient Portal views."""
    profile_data = get_user_profile_data(request.user)
    return {
        'patient_profile': profile_data['record'],
        'profile_data': profile_data,
        'session_data': {
            'patient_id': request.session.get('patient_id'),
            'patient_name': request.session.get('patient_name') or profile_data['full_name'],
            'patient_email': request.session.get('patient_email') or profile_data['email'],
            'patient_login_at': request.session.get('patient_login_at'),
        },
    }


@never_cache
@patient_required
def patient_dashboard_view(request):
    """
    Session-protected Patient Portal dashboard view.
    """
    context = _patient_base_context(request)
    recent_logins = LoginLog.objects.filter(user=request.user).order_by('-login_time')[:5]
    active_doctors_qs = DoctorRegister.objects.filter(is_active=True).select_related('department', 'category')
    active_departments_qs = Department.objects.filter(is_active=True)

    context.update({
        'recent_logins': recent_logins,
        'active_doctors': active_doctors_qs.order_by('full_name')[:6],
        'active_doctors_count': active_doctors_qs.count(),
        'active_departments': active_departments_qs[:6],
        'active_departments_count': active_departments_qs.count(),
        'title': 'Patient Portal - Clinic On',
    })
    return render(request, 'hospital/patient_dashboard.html', context)


@never_cache
@patient_required
def patient_profile_view(request):
    """
    Task 3: Separate session-protected Patient Profile page displaying full user details.
    """
    context = _patient_base_context(request)
    recent_logins = LoginLog.objects.filter(user=request.user).order_by('-login_time')[:5]
    context.update({
        'recent_logins': recent_logins,
        'title': 'My Profile - Clinic On',
    })
    return render(request, 'hospital/patient_profile.html', context)


@never_cache
@patient_required
def patient_appointments_view(request):
    """
    Patient Portal Appointments overview page listing specialists and OPD schedules.
    """
    context = _patient_base_context(request)
    specialists = DoctorRegister.objects.filter(is_active=True).select_related('department', 'category').order_by('full_name')
    context.update({
        'specialists': specialists,
        'title': 'Appointments - Clinic On',
    })
    return render(request, 'hospital/patient_appointments.html', context)


@never_cache
@patient_required
def patient_suggestions_view(request):
    """
    Patient Portal Health & Care Suggestions page.
    """
    context = _patient_base_context(request)
    departments = Department.objects.filter(is_active=True).order_by('name')
    context.update({
        'departments': departments,
        'title': 'Suggestions - Clinic On',
    })
    return render(request, 'hospital/patient_suggestions.html', context)


@never_cache
@patient_required
def patient_services_view(request):
    """
    Patient Portal Clinical Services & Consultation Categories page.
    """
    context = _patient_base_context(request)
    departments = Department.objects.filter(is_active=True).order_by('name')
    categories = DoctorCategory.objects.filter(is_active=True).select_related('department').order_by('department__name', 'name')
    context.update({
        'departments': departments,
        'categories': categories,
        'title': 'Services - Clinic On',
    })
    return render(request, 'hospital/patient_services.html', context)


def patient_logout_view(request):
    """
    Clear patient session and log out user.
    """
    for key in ('is_patient_logged_in', 'patient_id', 'patient_email', 'patient_name', 'patient_role', 'patient_login_at'):
        request.session.pop(key, None)
    logout(request)
    messages.info(request, "You have been signed out from the Patient Portal.")
    return redirect('patient_login')


# ==========================================
# Forgot Password & 6-Digit OTP Simulation
# ==========================================

@never_cache
def forgot_password_view(request):
    """
    Forgot Password view:
    1. Renders email input form.
    2. Generates a temporary 6-digit OTP and stores it in DB (PasswordResetOTP) & session.
    3. Simulates email delivery by printing the OTP to the console.
    """
    otp_sent = False
    target_email = None

    if request.method == 'POST':
        form = ForgotPasswordForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data['email']
            user = CustomUser.objects.filter(email__iexact=email, is_active=True).first()
            otp = str(secrets.randbelow(900000) + 100000)
            expires_at = timezone.now() + timedelta(minutes=10)

            # Invalidate previous unused OTPs and store new temporary OTP in DB
            PasswordResetOTP.objects.filter(email__iexact=email, is_used=False).update(is_used=True)
            PasswordResetOTP.objects.create(
                user=user,
                email=user.email,
                otp=otp,
                expires_at=expires_at,
                is_used=False
            )

            # Store temporary OTP in session and clear any prior verified reset state
            request.session['password_reset_email'] = user.email
            request.session['password_reset_otp'] = otp
            request.session['password_reset_expires_at'] = expires_at.isoformat()
            for key in ('otp_verified', 'verified_reset_email', 'verified_otp_id'):
                request.session.pop(key, None)

            # Simulate sending email by printing OTP to console
            subject = "Clinic On - Password Reset OTP"
            email_body = (
                f"Hello {user.first_name or user.email},\n\n"
                f"Your 6-digit Password Reset OTP is: {otp}\n"
                f"This OTP is valid for 10 minutes.\n\n"
                f"Regards,\nClinic On Support"
            )
            print("\n" + "=" * 54)
            print("EMAIL SIMULATION: PASSWORD RESET OTP")
            print(f"To      : {user.email}")
            print(f"Subject : {subject}")
            print(f"OTP     : {otp}")
            print("Expires : 10 minutes")
            print("=" * 54 + "\n")

            send_mail(
                subject=subject,
                message=email_body,
                from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@clinicon.com'),
                recipient_list=[user.email],
                fail_silently=False,
            )

            otp_sent = True
            target_email = user.email
            messages.success(
                request,
                f"A 6-digit OTP has been generated for {user.email} and sent to the console (valid for 10 minutes)."
            )
        else:
            messages.error(request, "Please check the email address and try again.")
    else:
        form = ForgotPasswordForm()

    return render(request, 'hospital/forgot_password.html', {
        'form': form,
        'otp_sent': otp_sent,
        'target_email': target_email,
        'title': 'Forgot Password - Clinic On',
    })


@never_cache
def verify_otp_view(request):
    """
    Task 1: Verify the 6-digit OTP before allowing password reset.
    """
    if request.method == 'POST':
        form = OTPVerificationForm(request.POST)
        if form.is_valid():
            otp_record = form.cleaned_data['otp_record']
            request.session['otp_verified'] = True
            request.session['verified_reset_email'] = otp_record.email
            request.session['verified_otp_id'] = otp_record.pk
            messages.success(request, "OTP verified successfully! Please enter your new password.")
            return redirect('reset_password')
        else:
            messages.error(request, "OTP verification failed. Please check the error below.")
    else:
        initial_data = {}
        if request.session.get('password_reset_email'):
            initial_data['email'] = request.session['password_reset_email']
        form = OTPVerificationForm(initial=initial_data)

    return render(request, 'hospital/verify_otp.html', {
        'form': form,
        'session_email': request.session.get('password_reset_email'),
        'title': 'Verify OTP - Clinic On',
    })


@never_cache
def reset_password_view(request):
    """
    Task 2: Reset user password only when a matching OTP has been verified.
    """
    otp_verified = request.session.get('otp_verified')
    verified_otp_id = request.session.get('verified_otp_id')

    otp_record = None
    if otp_verified and verified_otp_id:
        otp_record = (
            PasswordResetOTP.objects
            .filter(pk=verified_otp_id, is_used=False)
            .select_related('user')
            .first()
        )

    if not otp_record or otp_record.is_expired():
        for key in ('otp_verified', 'verified_reset_email', 'verified_otp_id'):
            request.session.pop(key, None)
        messages.error(request, "Please verify a valid 6-digit OTP before resetting your password.")
        return redirect('verify_otp')

    target_user = otp_record.user
    if request.method == 'POST':
        form = ResetPasswordForm(request.POST, user=target_user)
        if form.is_valid():
            new_password = form.cleaned_data['new_password']
            with transaction.atomic():
                target_user.set_password(new_password)
                target_user.save()
                otp_record.is_used = True
                otp_record.save(update_fields=['is_used'])
                PasswordResetOTP.objects.filter(email__iexact=target_user.email, is_used=False).update(is_used=True)

            for key in (
                'password_reset_email',
                'password_reset_otp',
                'password_reset_expires_at',
                'otp_verified',
                'verified_reset_email',
                'verified_otp_id',
            ):
                request.session.pop(key, None)

            messages.success(request, "Your password has been reset successfully! You can now sign in with your new password.")
            if getattr(target_user, 'role', '') == 'Patient':
                return redirect('patient_login')
            return redirect('login')
        else:
            messages.error(request, "Please fix the password errors below.")
    else:
        form = ResetPasswordForm(user=target_user)

    return render(request, 'hospital/reset_password.html', {
        'form': form,
        'target_email': target_user.email,
        'title': 'Reset Password - Clinic On',
    })


