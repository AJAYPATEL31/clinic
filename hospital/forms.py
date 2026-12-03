import re
from django import forms
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from .models import (
    DoctorCategory,
    Department,
    DoctorRegister,
    CustomUser,
    UserRegistration,
    UserRegister,
    PasswordResetOTP,
)


def validate_strong_password(password, email='', full_name=''):
    """
    Validate password strength rules and Django's configured AUTH_PASSWORD_VALIDATORS.
    Returns a list of validation error messages (empty if strong).
    """
    errors = []
    if len(password) < 8:
        errors.append("Password must be at least 8 characters long.")
    if not re.search(r'[A-Z]', password):
        errors.append("Password must contain at least one uppercase letter (A-Z).")
    if not re.search(r'[a-z]', password):
        errors.append("Password must contain at least one lowercase letter (a-z).")
    if not re.search(r'\d', password):
        errors.append("Password must contain at least one number (0-9).")
    if not re.search(r'[^A-Za-z0-9]', password):
        errors.append("Password must contain at least one special character (e.g. @, #, $, !).")

    temp_user = CustomUser(email=email or '', first_name=full_name or '')
    try:
        validate_password(password, user=temp_user)
    except DjangoValidationError as exc:
        for msg in exc.messages:
            if 'at least 8 characters' in msg and any('at least 8 characters' in e for e in errors):
                continue
            if msg not in errors:
                errors.append(msg)

    return errors


class AdminLoginForm(forms.Form):
    """
    Day 1 & Day 2: Form for Admin Login using Email and Password
    """
    email = forms.EmailField(
        label="Email Address",
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'admin@clinicon.com',
            'id': 'emailInput',
            'autocomplete': 'email',
            'required': True
        })
    )
    password = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': '••••••••',
            'id': 'passwordInput',
            'autocomplete': 'current-password',
            'required': True
        })
    )


class PatientLoginForm(forms.Form):
    """
    Patient Login Form using Email, Password, and optional Remember Me session persistence
    """
    email = forms.EmailField(
        label="Email Address",
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'patient@example.com',
            'id': 'patientEmailInput',
            'autocomplete': 'email',
            'required': True
        })
    )
    password = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': '••••••••',
            'id': 'patientPasswordInput',
            'autocomplete': 'current-password',
            'required': True
        })
    )
    remember_me = forms.BooleanField(
        required=False,
        label="Keep me signed in",
        widget=forms.CheckboxInput(attrs={
            'class': 'form-check-input',
            'id': 'rememberMeCheck'
        })
    )


class ForgotPasswordForm(forms.Form):
    """
    Form for Forgot Password email input and registered account verification.
    """
    email = forms.EmailField(
        label="Registered Email Address",
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter your registered email address',
            'id': 'forgotEmailInput',
            'autocomplete': 'email',
            'required': True
        })
    )

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if not CustomUser.objects.filter(email__iexact=email, is_active=True).exists():
            raise forms.ValidationError("No active account found with this email address.")
        return email


class OTPVerificationForm(forms.Form):
    """
    Task 1: OTP verification form for matching 6-digit OTP against temporary storage.
    """
    email = forms.EmailField(
        label="Registered Email Address",
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter your registered email address',
            'id': 'verifyEmailInput',
            'autocomplete': 'email',
            'required': True
        })
    )
    otp = forms.CharField(
        label="6-Digit OTP",
        min_length=6,
        max_length=6,
        widget=forms.TextInput(attrs={
            'class': 'form-control text-center fw-bold',
            'placeholder': 'Enter 6-digit OTP',
            'id': 'verifyOtpInput',
            'maxlength': '6',
            'inputmode': 'numeric',
            'autocomplete': 'one-time-code',
            'style': 'letter-spacing: 6px; font-size: 1.15rem;',
            'required': True
        })
    )

    def clean_email(self):
        return self.cleaned_data.get('email', '').strip().lower()

    def clean_otp(self):
        otp = self.cleaned_data.get('otp', '').strip()
        if not otp.isdigit() or len(otp) != 6:
            raise forms.ValidationError("Please enter a valid 6-digit numeric OTP.")
        return otp

    def clean(self):
        cleaned_data = super().clean()
        email = cleaned_data.get('email')
        otp = cleaned_data.get('otp')

        if email and otp:
            otp_record = (
                PasswordResetOTP.objects
                .filter(email__iexact=email, otp=otp, is_used=False)
                .order_by('-created_at')
                .first()
            )
            if not otp_record:
                raise forms.ValidationError("Invalid OTP or email address. Please check the 6-digit code and try again.")
            if otp_record.is_expired():
                raise forms.ValidationError("This OTP has expired. Please request a new 6-digit OTP.")
            cleaned_data['otp_record'] = otp_record

        return cleaned_data


class ResetPasswordForm(forms.Form):
    """
    Task 2: Form to set a new strong password after OTP verification succeeds.
    """
    new_password = forms.CharField(
        label="New Password",
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': '••••••••',
            'id': 'resetNewPassword',
            'autocomplete': 'new-password',
            'required': True
        })
    )
    confirm_password = forms.CharField(
        label="Confirm New Password",
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': '••••••••',
            'id': 'resetConfirmPassword',
            'autocomplete': 'new-password',
            'required': True
        })
    )

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_new_password(self):
        password = self.cleaned_data.get('new_password', '')
        email = self.user.email if self.user else ''
        full_name = self.user.first_name if self.user else ''
        errors = validate_strong_password(password, email=email, full_name=full_name)
        if errors:
            raise forms.ValidationError(errors)
        return password

    def clean(self):
        cleaned_data = super().clean()
        new_password = cleaned_data.get('new_password')
        confirm_password = cleaned_data.get('confirm_password')
        if new_password and confirm_password and new_password != confirm_password:
            self.add_error('confirm_password', "Passwords do not match.")
        return cleaned_data


class DoctorCategoryForm(forms.ModelForm):
    """
    Day 3: Model Form for Doctor Category Add/Edit
    """
    class Meta:
        model = DoctorCategory
        fields = ['name', 'department', 'consultation_fee', 'is_active', 'description']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Senior Cardiologist, Pediatric Surgeon',
                'required': True
            }),
            'department': forms.Select(attrs={
                'class': 'form-select',
                'required': True
            }),
            'consultation_fee': forms.NumberInput(attrs={
                'class': 'form-control',
                'step': '10.00',
                'min': '0',
                'placeholder': '500.00'
            }),
            'is_active': forms.CheckboxInput(attrs={
                'class': 'form-check-input',
                'role': 'switch'
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'Provide details on required qualifications, responsibilities, or special notes...'
            }),
        }


class DepartmentForm(forms.ModelForm):
    """
    Model Form for Department management
    """
    class Meta:
        model = Department
        fields = ['name', 'code', 'head_of_department', 'is_active', 'description']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Cardiology, Neurology',
                'required': True
            }),
            'code': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. CARD-01, NEUR-02'
            }),
            'head_of_department': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Dr. Rajesh Sharma'
            }),
            'is_active': forms.CheckboxInput(attrs={
                'class': 'form-check-input',
                'role': 'switch'
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Department description and scope...'
            }),
        }


class DoctorRegisterForm(forms.ModelForm):
    """
    Form for manual Doctor Registration in HTML with photo upload and validation
    """
    class Meta:
        model = DoctorRegister
        fields = [
            'full_name', 'email', 'phone', 'photo', 'department', 'category',
            'qualification', 'experience_years', 'consultation_fee',
            'room_number', 'address', 'is_active'
        ]
        widgets = {
            'full_name': forms.TextInput(attrs={
                'class': 'form-control',
                'id': 'docFullName',
                'placeholder': 'e.g. Dr. Ramesh Kumar',
                'required': True
            }),
            'email': forms.EmailInput(attrs={
                'class': 'form-control',
                'id': 'docEmail',
                'placeholder': 'doctor@clinicon.com',
                'required': True
            }),
            'phone': forms.TextInput(attrs={
                'class': 'form-control',
                'id': 'docPhone',
                'placeholder': '+91 98765 43210',
                'required': True
            }),
            'photo': forms.FileInput(attrs={
                'class': 'form-control',
                'id': 'docPhoto',
                'accept': 'image/*'
            }),
            'department': forms.Select(attrs={
                'class': 'form-select',
                'id': 'docDepartment',
                'required': True
            }),
            'category': forms.Select(attrs={
                'class': 'form-select',
                'id': 'docCategory',
                'required': True
            }),
            'qualification': forms.TextInput(attrs={
                'class': 'form-control',
                'id': 'docQualification',
                'placeholder': 'e.g. MBBS, MD (Cardiology)',
                'required': True
            }),
            'experience_years': forms.NumberInput(attrs={
                'class': 'form-control',
                'id': 'docExperience',
                'min': '0',
                'placeholder': '5',
                'required': True
            }),
            'consultation_fee': forms.NumberInput(attrs={
                'class': 'form-control',
                'id': 'docFee',
                'step': '10.00',
                'min': '0',
                'placeholder': '500.00',
                'required': True
            }),
            'room_number': forms.TextInput(attrs={
                'class': 'form-control',
                'id': 'docRoom',
                'placeholder': 'OPD Room 104'
            }),
            'address': forms.Textarea(attrs={
                'class': 'form-control',
                'id': 'docAddress',
                'rows': 2,
                'placeholder': 'Clinic / Residential address'
            }),
            'is_active': forms.CheckboxInput(attrs={
                'class': 'form-check-input',
                'role': 'switch'
            }),
        }

    def clean_full_name(self):
        name = self.cleaned_data.get('full_name', '').strip()
        if len(name) < 3:
            raise forms.ValidationError("Doctor full name must be at least 3 characters long.")
        return name

    def clean_phone(self):
        phone = self.cleaned_data.get('phone', '').strip()
        # Remove common phone separators
        digits = ''.join(filter(str.isdigit, phone))
        if len(digits) < 8:
            raise forms.ValidationError("Please provide a valid contact number (at least 8 digits).")
        return phone

    def clean_consultation_fee(self):
        fee = self.cleaned_data.get('consultation_fee')
        if fee is not None and fee < 0:
            raise forms.ValidationError("Consultation fee cannot be negative.")
        return fee

    def clean_photo(self):
        photo = self.cleaned_data.get('photo')
        if photo:
            # 5MB limit
            max_size = 5 * 1024 * 1024
            if photo.size > max_size:
                raise forms.ValidationError("Doctor photo size must be less than 5MB.")
            # Check content type / extension
            valid_types = ['image/jpeg', 'image/png', 'image/jpg', 'image/webp']
            if hasattr(photo, 'content_type') and photo.content_type not in valid_types:
                raise forms.ValidationError("Please upload a valid image file (JPEG, PNG, or WebP).")
        return photo


class UserRegisterForm(forms.ModelForm):
    """
    Task 3: User / Admin Registration Form with proper fields and validation
    """
    full_name = forms.CharField(
        max_length=150,
        label="Full Name",
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g. Dr. Rajesh Sharma, Priya Patel',
            'id': 'regFullName',
            'required': True
        })
    )
    email = forms.EmailField(
        label="Email Address",
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'admin@clinicon.com',
            'id': 'regEmail',
            'required': True
        })
    )
    contact_number = forms.CharField(
        max_length=20,
        label="Contact Number",
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': '+91 98765 43210',
            'id': 'regContact',
            'required': True
        })
    )
    role = forms.ChoiceField(
        choices=CustomUser.ROLE_CHOICES,
        label="Account Role",
        initial='Patient',
        widget=forms.Select(attrs={
            'class': 'form-select',
            'id': 'regRole',
            'required': True
        })
    )
    department_name = forms.CharField(
        max_length=100,
        required=False,
        label="Department / Unit",
        initial='General Outpatient',
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g. General Outpatient, Administration, Cardiology',
            'id': 'regDepartment',
        })
    )
    password = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': '••••••••',
            'id': 'regPassword',
            'required': True
        })
    )
    confirm_password = forms.CharField(
        label="Confirm Password",
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': '••••••••',
            'id': 'regConfirmPassword',
            'required': True
        })
    )

    class Meta:
        model = UserRegister
        fields = ['full_name', 'email', 'contact_number', 'role', 'department_name']

    def clean_full_name(self):
        name = self.cleaned_data.get('full_name', '').strip()
        if len(name) < 3:
            raise forms.ValidationError("Full name must be at least 3 characters long.")
        return name

    def clean_contact_number(self):
        contact = self.cleaned_data.get('contact_number', '').strip()
        digits = ''.join(filter(str.isdigit, contact))
        if len(digits) < 8:
            raise forms.ValidationError("Please provide a valid contact number (at least 8 digits).")
        return contact

    def clean_department_name(self):
        dept = (self.cleaned_data.get('department_name') or '').strip()
        role = self.cleaned_data.get('role') or 'Patient'
        if not dept:
            return 'General Outpatient' if role == 'Patient' else 'Administration'
        return dept

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if not email:
            raise forms.ValidationError("Email address is required.")

        user_register_qs = UserRegister.objects.filter(email__iexact=email)
        if self.instance and self.instance.pk:
            user_register_qs = user_register_qs.exclude(pk=self.instance.pk)

        if (
            CustomUser.objects.filter(email__iexact=email).exists()
            or user_register_qs.exists()
            or UserRegistration.objects.filter(email__iexact=email).exists()
        ):
            raise forms.ValidationError("An account with this email address already exists.")
        return email

    def clean_password(self):
        password = self.cleaned_data.get('password', '')
        email = self.cleaned_data.get('email') or ''
        full_name = self.cleaned_data.get('full_name') or ''
        errors = validate_strong_password(password, email=email, full_name=full_name)
        if errors:
            raise forms.ValidationError(errors)
        return password

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        confirm_password = cleaned_data.get('confirm_password')

        if password and confirm_password and password != confirm_password:
            self.add_error('confirm_password', "Passwords do not match.")

        return cleaned_data


