from datetime import timedelta
import io
from contextlib import redirect_stdout
from django.core import mail
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from django.core.files.uploadedfile import SimpleUploadedFile
from hospital.models import CustomUser, UserRegistration, UserRegister, LoginLog, Department, DoctorCategory, DoctorRegister, PasswordResetOTP


class ClinicOnProjectTests(TestCase):
    def setUp(self):
        self.client = Client()

        # Create test admin user (Day 1 & Day 2)
        self.admin_email = 'testadmin@clinicon.com'
        self.admin_password = 'adminpassword123'
        self.admin_user = CustomUser.objects.create_superuser(
            email=self.admin_email,
            password=self.admin_password,
            first_name='Admin',
            last_name='User',
            role='Admin'
        )

        # Create department (Day 2)
        self.department = Department.objects.create(
            name='Cardiology',
            code='CARD-01',
            head_of_department='Dr. Rajesh Sharma',
            description='Heart and cardiovascular treatment'
        )

        # Create doctor category (Day 2 & Day 3)
        self.category = DoctorCategory.objects.create(
            name='Senior Cardiologist',
            department=self.department,
            consultation_fee=1000.00,
            description='Specialist in coronary procedures',
            is_active=True
        )

    # ----------------------------------------------------
    # Day 1 Tests: Settings, Project, HTML Login Page
    # ----------------------------------------------------
    def test_login_page_renders_html_without_signup(self):
        """Day 1 Task 3: HTML login page with email & password (no signup)"""
        response = self.client.get(reverse('login'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'hospital/login.html')
        content = response.content.decode('utf-8')
        self.assertIn('email', content.lower())
        self.assertIn('password', content.lower())
        self.assertNotIn('sign up', content.lower())
        self.assertNotIn('register here', content.lower())

    # ----------------------------------------------------
    # Day 2 Tests: Auth System, Login/Logout, Dashboard, Models
    # ----------------------------------------------------
    def test_models_exist_and_persist(self):
        """Day 2 Task 1 & 3: Login/Register models and DoctorCategory/Department models"""
        self.assertEqual(CustomUser.objects.count(), 1)
        self.assertEqual(Department.objects.count(), 1)
        self.assertEqual(DoctorCategory.objects.count(), 1)

        # UserRegistration model
        reg = UserRegistration.objects.create(
            user=self.admin_user,
            full_name='Admin User',
            email=self.admin_email,
            contact_number='1234567890'
        )
        self.assertEqual(UserRegistration.objects.count(), 1)
        self.assertEqual(str(reg), f"Admin User ({self.admin_email})")

    def test_login_success_and_loginlog_created(self):
        """Day 2 Task 1: Login using Django auth with email and password"""
        response = self.client.post(reverse('login'), {
            'email': self.admin_email,
            'password': self.admin_password,
        }, follow=True)

        self.assertEqual(response.status_code, 200)
        # Should redirect to dashboard
        self.assertTrue(response.context['user'].is_authenticated)
        # Should have recorded in LoginLog
        self.assertEqual(LoginLog.objects.filter(user=self.admin_user).count(), 1)

    def test_login_failure_with_wrong_password(self):
        """Day 2 Task 1: Login with invalid password fails"""
        response = self.client.post(reverse('login'), {
            'email': self.admin_email,
            'password': 'wrongpassword',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.wsgi_request.user.is_authenticated)

    def test_dashboard_visible_only_to_logged_in_users(self):
        """Day 2 Task 2: Dashboard is protected, anonymous users redirected to login"""
        # Anonymous request
        anon_response = self.client.get(reverse('dashboard'))
        self.assertEqual(anon_response.status_code, 302)
        self.assertIn('/login/', anon_response.url)

        # Logged in request
        self.client.login(username=self.admin_email, password=self.admin_password)
        auth_response = self.client.get(reverse('dashboard'))
        self.assertEqual(auth_response.status_code, 200)
        self.assertTemplateUsed(auth_response, 'hospital/dashboard.html')

    def test_logout_redirects_to_login(self):
        """Day 2 Task 1: Logout works and redirects to login"""
        self.client.login(username=self.admin_email, password=self.admin_password)
        logout_response = self.client.get(reverse('logout'), follow=True)
        self.assertFalse(logout_response.context['user'].is_authenticated)
        self.assertTemplateUsed(logout_response, 'hospital/login.html')

    # ----------------------------------------------------
    # Day 3 Tests: Doctor Category Management (CRUD + Listing Table)
    # ----------------------------------------------------
    def test_category_list_table_page(self):
        """Day 3 Task 1 & 3: Category listing table page"""
        self.client.login(username=self.admin_email, password=self.admin_password)
        response = self.client.get(reverse('category_list'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'hospital/category_list.html')
        self.assertIn('Senior Cardiologist', response.content.decode('utf-8'))
        self.assertIn('₹1000.00', response.content.decode('utf-8'))

    def test_category_add_view(self):
        """Day 3 Task 2: Add doctor category view"""
        self.client.login(username=self.admin_email, password=self.admin_password)
        response = self.client.post(reverse('category_add'), {
            'name': 'Pediatric Cardiologist',
            'department': self.department.id,
            'consultation_fee': '1100.00',
            'description': 'Children heart defect specialist',
            'is_active': True,
        }, follow=True)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(DoctorCategory.objects.filter(name='Pediatric Cardiologist').exists())

    def test_category_edit_view(self):
        """Day 3 Task 2: Edit doctor category view"""
        self.client.login(username=self.admin_email, password=self.admin_password)
        response = self.client.post(reverse('category_edit', args=[self.category.pk]), {
            'name': 'Chief Cardiologist',
            'department': self.department.id,
            'consultation_fee': '1500.00',
            'description': 'Head of heart surgery unit',
            'is_active': True,
        }, follow=True)

        self.assertEqual(response.status_code, 200)
        self.category.refresh_from_db()
        self.assertEqual(self.category.name, 'Chief Cardiologist')
        self.assertEqual(float(self.category.consultation_fee), 1500.00)

    def test_category_delete_view(self):
        """Day 3 Task 2: Delete doctor category view"""
        self.client.login(username=self.admin_email, password=self.admin_password)
        response = self.client.post(reverse('category_delete', args=[self.category.pk]), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(DoctorCategory.objects.filter(pk=self.category.pk).exists())

    # ----------------------------------------------------
    # New Task Tests: Frontend Validation & Doctor Registration
    # ----------------------------------------------------
    def test_category_frontend_validation_markup(self):
        """Task 1: Category form includes frontend validation attributes & script"""
        self.client.login(username=self.admin_email, password=self.admin_password)
        response = self.client.get(reverse('category_add'))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')
        # Check form id and novalidate
        self.assertIn('id="categoryForm"', content)
        self.assertIn('novalidate', content)
        # Check invalid-feedback containers
        self.assertIn('invalid-feedback', content)
        self.assertIn('nameFeedback', content)
        self.assertIn('feeFeedback', content)
        # Check frontend validation JS
        self.assertIn('validateName', content)
        self.assertIn('validateDepartment', content)
        self.assertIn('validateFee', content)

    def test_doctor_register_model_and_creation(self):
        """Task 2: Use DoctorRegister model to store doctor details"""
        doc = DoctorRegister.objects.create(
            full_name='Dr. Test Kumar',
            email='test.kumar@clinicon.com',
            phone='+91 99999 88888',
            department=self.department,
            category=self.category,
            qualification='MBBS, MD',
            experience_years=8,
            consultation_fee=900.00,
            room_number='OPD 101'
        )
        self.assertEqual(DoctorRegister.objects.count(), 1)
        self.assertIn('Dr. Dr. Test Kumar', str(doc))

    def test_manual_doctor_registration_view(self):
        """Task 3: Manual doctor registration form in HTML (GET & POST)"""
        self.client.login(username=self.admin_email, password=self.admin_password)
        # GET form page
        get_resp = self.client.get(reverse('doctor_register'))
        self.assertEqual(get_resp.status_code, 200)
        self.assertTemplateUsed(get_resp, 'hospital/doctor_register.html')
        content = get_resp.content.decode('utf-8')
        self.assertIn('Manual Doctor Registration', content)
        self.assertIn('id="doctorRegisterForm"', content)
        self.assertIn('enctype="multipart/form-data"', content)

        # POST form submission with photo upload
        small_image = (
            b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\n\x00\x00\x00\n'
            b'\x08\x02\x00\x00\x00\x02PX\xea\x00\x00\x00\x13IDATx\x9cc\xfc\xcf'
            b'\x80\x0f0\xe1\x95e\x18\xa9\xd2\x00A,\x01\x13y\xed\xba&\x00\x00\x00\x00IEND\xaeB`\x82'
        )
        photo = SimpleUploadedFile('doctor_test.png', small_image, content_type='image/png')

        post_resp = self.client.post(reverse('doctor_register'), {
            'full_name': 'Anil Deshmukh',
            'email': 'dr.anil@clinicon.com',
            'phone': '+91 91234 56789',
            'department': self.department.id,
            'category': self.category.id,
            'qualification': 'MBBS, MS (General Surgery)',
            'experience_years': 10,
            'consultation_fee': '750.00',
            'room_number': 'Cabin 202',
            'address': 'Staff Quarters, Clinic On',
            'photo': photo,
            'is_active': True,
        }, follow=True)

        self.assertEqual(post_resp.status_code, 200)
        doctor = DoctorRegister.objects.filter(email='dr.anil@clinicon.com').first()
        self.assertIsNotNone(doctor)
        self.assertTrue(bool(doctor.photo))
        # Checks confirmation page is displayed
        self.assertTemplateUsed(post_resp, 'hospital/doctor_confirmation.html')
        self.assertIn('Doctor Registration Confirmed', post_resp.content.decode('utf-8'))

    def test_doctor_form_input_validation(self):
        """Task 2: Validate form inputs on server side"""
        self.client.login(username=self.admin_email, password=self.admin_password)
        # Invalid: short name, negative fee, short phone
        invalid_resp = self.client.post(reverse('doctor_register'), {
            'full_name': 'A',
            'email': 'invalid-email',
            'phone': '123',
            'department': self.department.id,
            'category': self.category.id,
            'qualification': '',
            'experience_years': 0,
            'consultation_fee': '-50.00',
        })
        self.assertEqual(invalid_resp.status_code, 200)
        form = invalid_resp.context['form']
        self.assertFormError(form, 'full_name', 'Doctor full name must be at least 3 characters long.')
        self.assertFormError(form, 'phone', 'Please provide a valid contact number (at least 8 digits).')
        self.assertFormError(form, 'consultation_fee', 'Consultation fee cannot be negative.')

    def test_doctor_list_and_delete_view(self):
        """Test Doctor listing table and delete functionality"""
        self.client.login(username=self.admin_email, password=self.admin_password)
        doc = DoctorRegister.objects.create(
            full_name='Vikram Seth',
            email='dr.vikram@clinicon.com',
            phone='+91 95555 44444',
            department=self.department,
            category=self.category,
            qualification='MBBS',
            experience_years=4,
            consultation_fee=500.00
        )
        # Listing table
        list_resp = self.client.get(reverse('doctor_list'))
        self.assertEqual(list_resp.status_code, 200)
        self.assertIn('Vikram Seth', list_resp.content.decode('utf-8'))

        # Delete
        del_resp = self.client.post(reverse('doctor_delete', args=[doc.pk]), follow=True)
        self.assertEqual(del_resp.status_code, 200)
        self.assertFalse(DoctorRegister.objects.filter(pk=doc.pk).exists())

    def test_doctor_edit_view_get_prefill(self):
        """Task 1 & 2: Doctor Edit view loads prefilled form with doctor data"""
        self.client.login(username=self.admin_email, password=self.admin_password)
        doc = DoctorRegister.objects.create(
            full_name='Sunita Rao',
            email='dr.sunita@clinicon.com',
            phone='+91 98888 77777',
            department=self.department,
            category=self.category,
            qualification='MBBS, DNB (Cardiology)',
            experience_years=12,
            consultation_fee=1200.00,
            room_number='OPD 305',
            is_active=True
        )

        edit_url = reverse('doctor_edit', args=[doc.pk])
        resp = self.client.get(edit_url)
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'hospital/doctor_edit.html')

        content = resp.content.decode('utf-8')
        # Check prefilled values in HTML form
        self.assertIn('Sunita Rao', content)
        self.assertIn('dr.sunita@clinicon.com', content)
        self.assertIn('+91 98888 77777', content)
        self.assertIn('MBBS, DNB (Cardiology)', content)
        self.assertIn('1200', content)
        self.assertIn('OPD 305', content)
        self.assertIn('Edit Doctor - Dr. Sunita Rao', content)

    def test_doctor_edit_view_post_update(self):
        """Task 2: Doctor Edit view successfully updates doctor details"""
        self.client.login(username=self.admin_email, password=self.admin_password)
        doc = DoctorRegister.objects.create(
            full_name='Manoj Verma',
            email='dr.manoj@clinicon.com',
            phone='+91 97777 66666',
            department=self.department,
            category=self.category,
            qualification='MBBS',
            experience_years=5,
            consultation_fee=600.00,
            room_number='OPD 102',
            is_active=True
        )

        edit_url = reverse('doctor_edit', args=[doc.pk])
        update_data = {
            'full_name': 'Manoj K. Verma',
            'email': 'dr.manoj.updated@clinicon.com',
            'phone': '+91 97777 88888',
            'department': self.department.id,
            'category': self.category.id,
            'qualification': 'MBBS, MD (Medicine)',
            'experience_years': 7,
            'consultation_fee': '850.00',
            'room_number': 'OPD 204',
            'address': 'Senior Doctors Block A',
            'is_active': True,
        }

        resp = self.client.post(edit_url, update_data, follow=True)
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'hospital/doctor_list.html')

        # Check DB update
        doc.refresh_from_db()
        self.assertEqual(doc.full_name, 'Manoj K. Verma')
        self.assertEqual(doc.email, 'dr.manoj.updated@clinicon.com')
        self.assertEqual(doc.phone, '+91 97777 88888')
        self.assertEqual(doc.qualification, 'MBBS, MD (Medicine)')
        self.assertEqual(doc.experience_years, 7)
        self.assertEqual(float(doc.consultation_fee), 850.00)
        self.assertEqual(doc.room_number, 'OPD 204')

    def test_doctor_confirm_delete_get_view(self):
        """Task 3: Doctor Delete GET view renders confirmation page with doctor info"""
        self.client.login(username=self.admin_email, password=self.admin_password)
        doc = DoctorRegister.objects.create(
            full_name='Ramesh Dave',
            email='dr.ramesh@clinicon.com',
            phone='+91 94444 33333',
            department=self.department,
            category=self.category,
            qualification='MBBS, MS',
            experience_years=9,
            consultation_fee=800.00
        )

        del_url = reverse('doctor_delete', args=[doc.pk])
        resp = self.client.get(del_url)
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'hospital/doctor_confirm_delete.html')
        content = resp.content.decode('utf-8')
        self.assertIn('Ramesh Dave', content)
        self.assertIn('Confirm Doctor Removal', content)
        self.assertIn('Cardiology', content)

    # ----------------------------------------------------
    # Today's Tasks Tests:
    # 1. Pagination & Search on Doctor List
    # 2. Authenticated Admin User Access Restrictions
    # 3. User / Admin Registration HTML Page & Form Handling
    # ----------------------------------------------------

    def test_doctor_pagination_and_search(self):
        """Task 1: Pagination and search on doctor listing view and HTML page"""
        self.client.login(username=self.admin_email, password=self.admin_password)

        # Create 8 doctors to test pagination (default 6 per page)
        doctors = []
        for i in range(1, 9):
            doctors.append(DoctorRegister(
                full_name=f'Doctor Number {i}',
                email=f'doc{i}@clinicon.com',
                phone=f'+91 90000 0000{i}',
                department=self.department,
                category=self.category,
                qualification=f'MBBS {i}',
                experience_years=i,
                consultation_fee=500.00 + (i * 50)
            ))
        DoctorRegister.objects.bulk_create(doctors)

        # Page 1
        resp_p1 = self.client.get(reverse('doctor_list'))
        self.assertEqual(resp_p1.status_code, 200)
        self.assertTrue(resp_p1.context['is_paginated'])
        self.assertEqual(len(resp_p1.context['doctors']), 6)
        self.assertEqual(resp_p1.context['page_obj'].number, 1)
        self.assertEqual(resp_p1.context['paginator'].num_pages, 2)
        content_p1 = resp_p1.content.decode('utf-8')
        self.assertIn('Page', content_p1)
        self.assertIn('pagination', content_p1)

        # Page 2
        resp_p2 = self.client.get(reverse('doctor_list') + '?page=2')
        self.assertEqual(resp_p2.status_code, 200)
        self.assertEqual(len(resp_p2.context['doctors']), 2)
        self.assertEqual(resp_p2.context['page_obj'].number, 2)

        # Search filter
        search_resp = self.client.get(reverse('doctor_list') + '?q=Doctor Number 3')
        self.assertEqual(search_resp.status_code, 200)
        self.assertEqual(search_resp.context['total_doctors'], 1)
        self.assertIn('Doctor Number 3', search_resp.content.decode('utf-8'))

    def test_admin_access_restrictions(self):
        """Task 2: Restrict access to authenticated admin users in views and HTML"""
        # 1. Unauthenticated access should redirect to login
        anon_resp = self.client.get(reverse('doctor_register'))
        self.assertEqual(anon_resp.status_code, 302)
        self.assertIn('/login/', anon_resp.url)

        # 2. Authenticated non-admin staff user should get 403 Forbidden with access_denied page
        staff_user = CustomUser.objects.create_user(
            email='staffmember@clinicon.com',
            password='staffpassword123',
            role='Staff',
            is_staff=False,
            is_superuser=False
        )
        self.client.login(username='staffmember@clinicon.com', password='staffpassword123')

        restricted_resp = self.client.get(reverse('doctor_register'))
        self.assertEqual(restricted_resp.status_code, 403)
        self.assertTemplateUsed(restricted_resp, 'hospital/access_denied.html')
        self.assertIn('Administrator Privileges Required', restricted_resp.content.decode('utf-8'))

        # Also restricted on dashboard
        dash_resp = self.client.get(reverse('dashboard'))
        self.assertEqual(dash_resp.status_code, 403)

        # 3. Authenticated admin user should have full access (200 OK)
        self.client.login(username=self.admin_email, password=self.admin_password)
        admin_resp = self.client.get(reverse('doctor_register'))
        self.assertEqual(admin_resp.status_code, 200)

    def test_user_registration_page_get_and_post(self):
        """Task 3: Registration HTML page with proper fields and form handling"""
        # GET registration page
        get_resp = self.client.get(reverse('register'))
        self.assertEqual(get_resp.status_code, 200)
        self.assertTemplateUsed(get_resp, 'hospital/register.html')
        content = get_resp.content.decode('utf-8')

        # Check required fields exist in HTML
        self.assertIn('name="full_name"', content)
        self.assertIn('name="email"', content)
        self.assertIn('name="contact_number"', content)
        self.assertIn('name="role"', content)
        self.assertIn('name="department_name"', content)
        self.assertIn('name="password"', content)
        self.assertIn('name="confirm_password"', content)

        # POST valid registration with strong password
        post_resp = self.client.post(reverse('register'), {
            'full_name': 'Dr. Alok Verma',
            'email': 'dr.alok@clinicon.com',
            'contact_number': '+91 98888 12345',
            'department_name': 'Neurology',
            'role': 'Admin',
            'password': 'StrongPassword@123',
            'confirm_password': 'StrongPassword@123',
        }, follow=True)

        self.assertEqual(post_resp.status_code, 200)
        # Should redirect to registration success page with login link
        self.assertTemplateUsed(post_resp, 'hospital/register_success.html')
        success_content = post_resp.content.decode('utf-8')
        self.assertIn('Registration Successful!', success_content)
        self.assertIn(reverse('login'), success_content)
        self.assertIn(reverse('patient_login'), success_content)

        # Verify CustomUser and UserRegister record in database
        new_user = CustomUser.objects.filter(email='dr.alok@clinicon.com').first()
        self.assertIsNotNone(new_user)
        self.assertEqual(new_user.role, 'Admin')
        self.assertTrue(new_user.is_staff)

        user_reg = UserRegister.objects.filter(email='dr.alok@clinicon.com').first()
        self.assertIsNotNone(user_reg)
        self.assertEqual(user_reg.user, new_user)
        self.assertEqual(user_reg.full_name, 'Dr. Alok Verma')
        self.assertEqual(user_reg.role, 'Admin')
        self.assertEqual(user_reg.department_name, 'Neurology')
        self.assertEqual(user_reg.contact_number, '+91 98888 12345')

        # POST with password mismatch
        mismatch_resp = self.client.post(reverse('register'), {
            'full_name': 'Mismatched User',
            'email': 'mismatch@clinicon.com',
            'contact_number': '+91 98888 99999',
            'department_name': 'Administration',
            'role': 'Staff',
            'password': 'StrongPassword@123',
            'confirm_password': 'DifferentPassword@123',
        })
        self.assertEqual(mismatch_resp.status_code, 200)
        self.assertIn('Passwords do not match', mismatch_resp.content.decode('utf-8'))
        self.assertFalse(CustomUser.objects.filter(email='mismatch@clinicon.com').exists())
        self.assertFalse(UserRegister.objects.filter(email='mismatch@clinicon.com').exists())

    def test_user_register_email_uniqueness(self):
        """Task 2: Validate email uniqueness across existing users and UserRegister records"""
        # Duplicate of existing CustomUser email (different case)
        dup_resp = self.client.post(reverse('register'), {
            'full_name': 'Duplicate Admin',
            'email': self.admin_email.upper(),
            'contact_number': '+91 98888 11111',
            'department_name': 'Administration',
            'role': 'Staff',
            'password': 'StrongPassword@123',
            'confirm_password': 'StrongPassword@123',
        })
        self.assertEqual(dup_resp.status_code, 200)
        self.assertFormError(dup_resp.context['form'], 'email', 'An account with this email address already exists.')
        self.assertFalse(UserRegister.objects.filter(email__iexact=self.admin_email).exists())

        # Duplicate of existing UserRegister email
        UserRegister.objects.create(
            full_name='Existing Staff',
            email='existing.staff@clinicon.com',
            contact_number='+91 97777 11111',
            role='Staff',
            department_name='Cardiology'
        )
        dup_reg_resp = self.client.post(reverse('register'), {
            'full_name': 'Another Staff',
            'email': 'Existing.Staff@clinicon.com',
            'contact_number': '+91 97777 22222',
            'department_name': 'Cardiology',
            'role': 'Staff',
            'password': 'StrongPassword@123',
            'confirm_password': 'StrongPassword@123',
        })
        self.assertEqual(dup_reg_resp.status_code, 200)
        self.assertFormError(dup_reg_resp.context['form'], 'email', 'An account with this email address already exists.')
        self.assertEqual(UserRegister.objects.filter(email__iexact='existing.staff@clinicon.com').count(), 1)

    def test_user_register_strong_password_validation(self):
        """Task 2: Validate strong password rules on registration"""
        weak_passwords = [
            ('Short1!', 'Password must be at least 8 characters long.'),
            ('alllowercase1!', 'Password must contain at least one uppercase letter (A-Z).'),
            ('ALLUPPERCASE1!', 'Password must contain at least one lowercase letter (a-z).'),
            ('NoDigitsHere!', 'Password must contain at least one number (0-9).'),
            ('NoSpecial123', 'Password must contain at least one special character (e.g. @, #, $, !).'),
        ]

        for idx, (weak_pw, expected_msg) in enumerate(weak_passwords):
            email = f'weak{idx}@clinicon.com'
            resp = self.client.post(reverse('register'), {
                'full_name': 'Weak Password User',
                'email': email,
                'contact_number': '+91 96666 55555',
                'department_name': 'Administration',
                'role': 'Staff',
                'password': weak_pw,
                'confirm_password': weak_pw,
            })
            self.assertEqual(resp.status_code, 200)
            self.assertFormError(resp.context['form'], 'password', expected_msg)
            self.assertFalse(UserRegister.objects.filter(email=email).exists())
            self.assertFalse(CustomUser.objects.filter(email=email).exists())

    def test_user_register_model_persistence(self):
        """Task 3: Create UserRegister model and verify persisted fields"""
        reg = UserRegister.objects.create(
            user=self.admin_user,
            full_name='Priya Patel',
            email='priya.patel@clinicon.com',
            contact_number='+91 98111 22233',
            role='Doctor',
            department_name='Pediatrics',
        )
        self.assertEqual(UserRegister.objects.count(), 1)
        self.assertEqual(str(reg), 'Priya Patel (priya.patel@clinicon.com) - Doctor')
        self.assertTrue(reg.is_active)

    # ----------------------------------------------------
    # Today's Tasks Tests:
    # 1. Registration Success Page & Login Link
    # 2. Patient HTML Login Page
    # 3. Session-Based Login Logic in Django Views
    # ----------------------------------------------------

    def test_registration_success_page_for_patient_and_login_link(self):
        """Task 1: Registration success page displays patient details and patient login link"""
        resp = self.client.post(reverse('register'), {
            'full_name': 'Aarav Mehta',
            'email': 'aarav.mehta@example.com',
            'contact_number': '+91 98765 11223',
            'department_name': 'General Medicine',
            'role': 'Patient',
            'password': 'PatientPass@123',
            'confirm_password': 'PatientPass@123',
        }, follow=True)

        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'hospital/register_success.html')
        content = resp.content.decode('utf-8')
        self.assertIn('Registration Successful!', content)
        self.assertIn('Aarav Mehta', content)
        self.assertIn('aarav.mehta@example.com', content)
        self.assertIn('Proceed to Patient Login', content)
        self.assertIn(reverse('patient_login'), content)

        # Direct GET on success page still renders cleanly with login links
        direct_resp = self.client.get(reverse('register_success'))
        self.assertEqual(direct_resp.status_code, 200)
        self.assertIn(reverse('patient_login'), direct_resp.content.decode('utf-8'))

    def test_patient_registration_with_same_email_prefix_and_blank_department(self):
        """Patient registration succeeds even if another user shares email local-part or department is blank"""
        CustomUser.objects.create_user(
            email='clinicon@gmail.com',
            password='ExistingUser@123',
            username='clinicon',
            role='Admin'
        )
        resp = self.client.post(reverse('register'), {
            'full_name': 'Kiran Joshi',
            'email': 'clinicon@yahoo.com',
            'contact_number': '+91 98765 44332',
            'department_name': '',
            'role': 'Patient',
            'password': 'KiranStrong@123',
            'confirm_password': 'KiranStrong@123',
        }, follow=True)
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'hospital/register_success.html')
        created_reg = UserRegister.objects.filter(email='clinicon@yahoo.com').first()
        self.assertIsNotNone(created_reg)
        self.assertEqual(created_reg.role, 'Patient')
        self.assertEqual(created_reg.department_name, 'General Outpatient')

    def test_patient_login_page_renders_html(self):
        """Task 2: Dedicated HTML login page for patients"""
        resp = self.client.get(reverse('patient_login'))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'hospital/patient_login.html')
        content = resp.content.decode('utf-8')
        self.assertIn('Patient Sign In', content)
        self.assertIn('name="email"', content)
        self.assertIn('name="password"', content)
        self.assertIn('name="remember_me"', content)
        self.assertIn(reverse('register'), content)
        self.assertIn(reverse('login'), content)

    def test_patient_session_login_dashboard_and_logout(self):
        """Task 3: Session-based patient login, dashboard protection, remember me, and logout"""
        patient_email = 'patient.riya@example.com'
        patient_password = 'RiyaStrong@123'
        patient_user = CustomUser.objects.create_user(
            email=patient_email,
            password=patient_password,
            first_name='Riya',
            last_name='Sharma',
            phone='+91 98111 44556',
            role='Patient',
            is_active=True
        )
        UserRegister.objects.create(
            user=patient_user,
            full_name='Riya Sharma',
            email=patient_email,
            contact_number='+91 98111 44556',
            role='Patient',
            department_name='Cardiology'
        )

        # 1. Unauthenticated access to patient_dashboard redirects to patient_login
        anon_dash = self.client.get(reverse('patient_dashboard'))
        self.assertEqual(anon_dash.status_code, 302)
        self.assertIn(reverse('patient_login'), anon_dash.url)

        # 2. Wrong password and unknown email display error on patient login page
        bad_login = self.client.post(reverse('patient_login'), {
            'email': patient_email,
            'password': 'WrongPassword@1',
        })
        self.assertEqual(bad_login.status_code, 200)
        self.assertTemplateUsed(bad_login, 'hospital/patient_login.html')
        self.assertIn('Invalid email address or password', bad_login.content.decode('utf-8'))
        self.assertFalse(bad_login.wsgi_request.user.is_authenticated)
        self.assertFalse(self.client.session.get('is_patient_logged_in', False))
        self.assertEqual(LoginLog.objects.filter(user=patient_user, status='Patient Failed').count(), 1)

        unknown_login = self.client.post(reverse('patient_login'), {
            'email': 'nobody@example.com',
            'password': 'SomePassword@1',
        })
        self.assertEqual(unknown_login.status_code, 200)
        self.assertIn('Invalid email address or password', unknown_login.content.decode('utf-8'))
        self.assertFalse(unknown_login.wsgi_request.user.is_authenticated)

        # 3. Admin user is blocked from patient portal login
        admin_attempt = self.client.post(reverse('patient_login'), {
            'email': self.admin_email,
            'password': self.admin_password,
        })
        self.assertEqual(admin_attempt.status_code, 200)
        self.assertIn('for patients only', admin_attempt.content.decode('utf-8'))
        self.assertFalse(admin_attempt.wsgi_request.user.is_authenticated)

        # 4. Valid patient login redirects directly to patient_dashboard and populates session
        login_resp = self.client.post(reverse('patient_login'), {
            'email': patient_email.upper(),
            'password': patient_password,
            'remember_me': 'on',
        })
        self.assertRedirects(login_resp, reverse('patient_dashboard'))

        dash_resp = self.client.get(reverse('patient_dashboard'))
        self.assertEqual(dash_resp.status_code, 200)
        self.assertTemplateUsed(dash_resp, 'hospital/patient_dashboard.html')
        self.assertTrue(dash_resp.context['user'].is_authenticated)
        self.assertTrue(self.client.session.get('is_patient_logged_in'))
        self.assertEqual(self.client.session.get('patient_id'), patient_user.id)
        self.assertEqual(self.client.session.get('patient_email'), patient_email)
        self.assertEqual(self.client.session.get('patient_name'), 'Riya Sharma')
        self.assertEqual(self.client.session.get('patient_role'), 'Patient')
        self.assertEqual(self.client.session.get_expiry_age(), 1209600)
        self.assertEqual(LoginLog.objects.filter(user=patient_user, status='Patient Success').count(), 1)
        dash_html = dash_resp.content.decode('utf-8')
        self.assertIn('Riya Sharma', dash_html)
        self.assertIn('id="patientLogoutBtn"', dash_html)

        # 5. Logout button POST clears patient session keys and redirects to patient_login
        logout_resp = self.client.post(reverse('patient_logout'), follow=True)
        self.assertRedirects(logout_resp, reverse('patient_login'))
        self.assertTemplateUsed(logout_resp, 'hospital/patient_login.html')
        self.assertFalse(logout_resp.context['user'].is_authenticated)
        self.assertIsNone(self.client.session.get('is_patient_logged_in'))
        self.assertIsNone(self.client.session.get('patient_id'))

    # ----------------------------------------------------
    # Today's Tasks Tests:
    # 1. Forgot Password HTML Form for Email Input
    # 2. Generate 6-Digit OTP & Store Temporarily (Session + DB)
    # 3. Simulate Email by Printing OTP to Console
    # ----------------------------------------------------

    def test_forgot_password_page_and_otp_generation_console_simulation(self):
        """Forgot password form renders, generates 6-digit OTP in DB & session, and prints to console"""
        patient_email = 'forgot.patient@example.com'
        patient_user = CustomUser.objects.create_user(
            email=patient_email,
            password='PatientStrong@123',
            first_name='Meera',
            role='Patient',
            is_active=True
        )

        # 1. GET forgot password HTML form
        get_resp = self.client.get(reverse('forgot_password'))
        self.assertEqual(get_resp.status_code, 200)
        self.assertTemplateUsed(get_resp, 'hospital/forgot_password.html')
        get_html = get_resp.content.decode('utf-8')
        self.assertIn('Forgot Password', get_html)
        self.assertIn('name="email"', get_html)
        self.assertIn('id="forgotPasswordForm"', get_html)

        # 2. Unregistered email fails validation and generates no OTP
        invalid_resp = self.client.post(reverse('forgot_password'), {
            'email': 'unknown@example.com',
        })
        self.assertEqual(invalid_resp.status_code, 200)
        self.assertFormError(
            invalid_resp.context['form'],
            'email',
            'No active account found with this email address.'
        )
        self.assertEqual(PasswordResetOTP.objects.count(), 0)

        # 3. Valid email generates 6-digit OTP, stores in DB + session, and prints to console
        console_buf = io.StringIO()
        with redirect_stdout(console_buf):
            post_resp = self.client.post(reverse('forgot_password'), {
                'email': patient_email.upper(),
            })

        self.assertEqual(post_resp.status_code, 200)
        self.assertTemplateUsed(post_resp, 'hospital/forgot_password.html')
        self.assertIn('6-Digit OTP Generated', post_resp.content.decode('utf-8'))

        # Verify DB temporary OTP storage
        otp_record = PasswordResetOTP.objects.filter(user=patient_user, is_used=False).first()
        self.assertIsNotNone(otp_record)
        self.assertEqual(otp_record.email, patient_email)
        self.assertEqual(len(otp_record.otp), 6)
        self.assertTrue(otp_record.otp.isdigit())
        self.assertFalse(otp_record.is_expired())

        # Verify session temporary OTP storage
        self.assertEqual(self.client.session.get('password_reset_email'), patient_email)
        self.assertEqual(self.client.session.get('password_reset_otp'), otp_record.otp)
        self.assertIsNotNone(self.client.session.get('password_reset_expires_at'))

        # Verify console print + email simulation
        console_output = console_buf.getvalue()
        self.assertIn('EMAIL SIMULATION: PASSWORD RESET OTP', console_output)
        self.assertIn(patient_email, console_output)
        self.assertIn(otp_record.otp, console_output)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(otp_record.otp, mail.outbox[0].body)

        # 4. Requesting another OTP invalidates the previous unused OTP
        second_buf = io.StringIO()
        with redirect_stdout(second_buf):
            self.client.post(reverse('forgot_password'), {'email': patient_email})
        otp_record.refresh_from_db()
        self.assertTrue(otp_record.is_used)
        self.assertEqual(PasswordResetOTP.objects.filter(user=patient_user, is_used=False).count(), 1)

    # ----------------------------------------------------
    # Today's Tasks Tests:
    # 1. OTP Verification Form
    # 2. Password Reset if OTP Matches
    # 3. Patient Dashboard HTML Template Design
    # ----------------------------------------------------

    def test_otp_verification_and_password_reset_flow(self):
        """Task 1 & 2: Verify OTP form validates OTP and resets password only when OTP matches"""
        patient_email = 'reset.patient@example.com'
        patient_user = CustomUser.objects.create_user(
            email=patient_email,
            password='OldPassword@123',
            first_name='Neha',
            role='Patient',
            is_active=True
        )

        # 1. Direct access to reset_password without verified OTP redirects to verify_otp
        unverified_reset = self.client.get(reverse('reset_password'))
        self.assertRedirects(unverified_reset, reverse('verify_otp'))

        # 2. Request OTP
        with redirect_stdout(io.StringIO()):
            self.client.post(reverse('forgot_password'), {'email': patient_email})
        otp_record = PasswordResetOTP.objects.filter(user=patient_user, is_used=False).first()
        self.assertIsNotNone(otp_record)

        # 3. GET verify_otp prefills session email and renders OTP form
        verify_get = self.client.get(reverse('verify_otp'))
        self.assertEqual(verify_get.status_code, 200)
        self.assertTemplateUsed(verify_get, 'hospital/verify_otp.html')
        verify_html = verify_get.content.decode('utf-8')
        self.assertIn('id="verifyOtpForm"', verify_html)
        self.assertIn('name="otp"', verify_html)
        self.assertIn(patient_email, verify_html)

        # 4. Wrong OTP fails verification and does not allow password reset
        wrong_otp = '000000' if otp_record.otp != '000000' else '111111'
        bad_verify = self.client.post(reverse('verify_otp'), {
            'email': patient_email,
            'otp': wrong_otp,
        })
        self.assertEqual(bad_verify.status_code, 200)
        self.assertIn('Invalid OTP or email address', bad_verify.content.decode('utf-8'))
        self.assertFalse(self.client.session.get('otp_verified', False))

        # 5. Matching OTP succeeds and redirects to reset_password
        good_verify = self.client.post(reverse('verify_otp'), {
            'email': patient_email.upper(),
            'otp': otp_record.otp,
        })
        self.assertRedirects(good_verify, reverse('reset_password'))
        self.assertTrue(self.client.session.get('otp_verified'))

        # 6. Weak password on reset form fails and preserves old password
        weak_reset = self.client.post(reverse('reset_password'), {
            'new_password': 'weak',
            'confirm_password': 'weak',
        })
        self.assertEqual(weak_reset.status_code, 200)
        self.assertTemplateUsed(weak_reset, 'hospital/reset_password.html')
        patient_user.refresh_from_db()
        self.assertTrue(patient_user.check_password('OldPassword@123'))

        # 7. Strong matching password resets password, marks OTP used, clears session, and redirects to patient_login
        strong_reset = self.client.post(reverse('reset_password'), {
            'new_password': 'NewStrongPass@456',
            'confirm_password': 'NewStrongPass@456',
        })
        self.assertRedirects(strong_reset, reverse('patient_login'))

        patient_user.refresh_from_db()
        self.assertTrue(patient_user.check_password('NewStrongPass@456'))
        self.assertFalse(patient_user.check_password('OldPassword@123'))

        otp_record.refresh_from_db()
        self.assertTrue(otp_record.is_used)
        self.assertIsNone(self.client.session.get('otp_verified'))
        self.assertIsNone(self.client.session.get('password_reset_otp'))

        # 8. Re-using the same OTP fails
        reuse_resp = self.client.post(reverse('verify_otp'), {
            'email': patient_email,
            'otp': otp_record.otp,
        })
        self.assertEqual(reuse_resp.status_code, 200)
        self.assertIn('Invalid OTP or email address', reuse_resp.content.decode('utf-8'))

    def test_expired_otp_rejected_in_verification(self):
        """Task 1 & 2: Expired OTP cannot be verified"""
        patient_email = 'expired.otp@example.com'
        patient_user = CustomUser.objects.create_user(
            email=patient_email,
            password='OldPassword@123',
            role='Patient',
            is_active=True
        )
        PasswordResetOTP.objects.create(
            user=patient_user,
            email=patient_email,
            otp='654321',
            expires_at=timezone.now() - timedelta(minutes=1),
            is_used=False
        )
        resp = self.client.post(reverse('verify_otp'), {
            'email': patient_email,
            'otp': '654321',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertIn('This OTP has expired', resp.content.decode('utf-8'))

    def test_patient_dashboard_template_sections_and_specialists(self):
        """Task 3: Patient dashboard HTML template renders sidebar, profile, departments, and specialists"""
        DoctorRegister.objects.create(
            full_name='Asha Kulkarni',
            email='dr.asha@clinicon.com',
            phone='+91 98765 00001',
            department=self.department,
            category=self.category,
            qualification='MBBS, DM (Cardiology)',
            experience_years=11,
            consultation_fee=950.00,
            room_number='OPD 108',
            is_active=True
        )
        patient_email = 'dash.patient@example.com'
        patient_user = CustomUser.objects.create_user(
            email=patient_email,
            password='DashPass@123',
            first_name='Sonal',
            last_name='Desai',
            phone='+91 98222 33445',
            role='Patient',
            is_active=True
        )
        UserRegister.objects.create(
            user=patient_user,
            full_name='Sonal Desai',
            email=patient_email,
            contact_number='+91 98222 33445',
            role='Patient',
            department_name='General Outpatient'
        )

        self.client.post(reverse('patient_login'), {
            'email': patient_email,
            'password': 'DashPass@123',
        })
        resp = self.client.get(reverse('patient_dashboard'))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'hospital/patient_dashboard.html')
        html = resp.content.decode('utf-8')
        self.assertIn('id="patientSidebar"', html)
        self.assertIn('Welcome, Sonal Desai', html)
        self.assertIn('My Patient Profile', html)
        self.assertIn('Available Hospital Specialists', html)
        self.assertIn('Dr. Asha Kulkarni', html)
        self.assertIn('Cardiology', html)
        self.assertIn('id="patientLogoutBtn"', html)
        self.assertIn(reverse('forgot_password'), html)

    def test_fetch_and_display_user_profile_data_after_login(self):
        """Task 1: Fetch complete user profile data (including email fallback) and display after login"""
        patient_email = 'profile.fetch@example.com'
        patient_user = CustomUser.objects.create_user(
            email=patient_email,
            password='ProfilePass@123',
            first_name='Rohan',
            last_name='Mehta',
            phone='+91 90000 12345',
            role='Patient',
            is_active=True
        )
        # Create UserRegister record linked by email (without explicit user FK) to test fallback lookup
        UserRegister.objects.create(
            user=None,
            full_name='Rohan K. Mehta',
            email=patient_email,
            contact_number='+91 98989 76767',
            role='Patient',
            department_name='Orthopedics',
            is_active=True
        )

        login_resp = self.client.post(reverse('patient_login'), {
            'email': patient_email,
            'password': 'ProfilePass@123',
        }, follow=True)

        self.assertEqual(login_resp.status_code, 200)
        self.assertTemplateUsed(login_resp, 'hospital/patient_dashboard.html')
        html = login_resp.content.decode('utf-8')
        self.assertIn('Rohan K. Mehta', html)
        self.assertIn(patient_email, html)
        self.assertIn('+91 98989 76767', html)
        self.assertIn('Orthopedics', html)
        self.assertIn('Active Account', html)
        self.assertEqual(login_resp.context['profile_data']['full_name'], 'Rohan K. Mehta')
        self.assertEqual(login_resp.context['profile_data']['department_name'], 'Orthopedics')
        self.assertIsNotNone(login_resp.context['profile_data']['registered_at'])
        self.assertEqual(patient_user.email, patient_email)

    def test_patient_navigation_links_appointments_suggestions_services(self):
        """Task 2: Navigation links (Appointments, Suggestions, Services) render and serve pages"""
        patient_email = 'nav.patient@example.com'
        patient_user = CustomUser.objects.create_user(
            email=patient_email,
            password='NavPass@123',
            first_name='Aarti',
            role='Patient',
            is_active=True
        )
        UserRegister.objects.create(
            user=patient_user,
            full_name='Aarti Shah',
            email=patient_email,
            contact_number='+91 98111 00099',
            role='Patient',
            department_name='General Outpatient'
        )

        # Unauthenticated access to navigation pages redirects to patient_login
        for url_name in ('patient_appointments', 'patient_suggestions', 'patient_services'):
            anon_resp = self.client.get(reverse(url_name))
            self.assertEqual(anon_resp.status_code, 302)
            self.assertIn(reverse('patient_login'), anon_resp.url)

        # Log in as patient
        self.client.post(reverse('patient_login'), {
            'email': patient_email,
            'password': 'NavPass@123',
        })

        # Dashboard includes Appointments, Suggestions, and Services navigation links
        dash_resp = self.client.get(reverse('patient_dashboard'))
        self.assertEqual(dash_resp.status_code, 200)
        dash_html = dash_resp.content.decode('utf-8')
        self.assertIn(reverse('patient_appointments'), dash_html)
        self.assertIn(reverse('patient_suggestions'), dash_html)
        self.assertIn(reverse('patient_services'), dash_html)
        self.assertIn('Appointments', dash_html)
        self.assertIn('Suggestions', dash_html)
        self.assertIn('Services', dash_html)

        # Each navigation route renders cleanly for authenticated patient
        appt_resp = self.client.get(reverse('patient_appointments'))
        self.assertEqual(appt_resp.status_code, 200)
        self.assertTemplateUsed(appt_resp, 'hospital/patient_appointments.html')
        self.assertIn('Doctor Appointments', appt_resp.content.decode('utf-8'))

        sugg_resp = self.client.get(reverse('patient_suggestions'))
        self.assertEqual(sugg_resp.status_code, 200)
        self.assertTemplateUsed(sugg_resp, 'hospital/patient_suggestions.html')
        self.assertIn('Care &amp; Visit Suggestions', sugg_resp.content.decode('utf-8'))

        serv_resp = self.client.get(reverse('patient_services'))
        self.assertEqual(serv_resp.status_code, 200)
        self.assertTemplateUsed(serv_resp, 'hospital/patient_services.html')
        self.assertIn('Hospital Clinical Services', serv_resp.content.decode('utf-8'))

    def test_separate_patient_profile_page_and_view(self):
        """Task 3: Separate profile HTML page and session-protected view"""
        patient_email = 'separate.profile@example.com'
        patient_user = CustomUser.objects.create_user(
            email=patient_email,
            password='ProfileView@123',
            first_name='Kavita',
            last_name='Nair',
            phone='+91 97111 22334',
            role='Patient',
            is_active=True
        )
        UserRegister.objects.create(
            user=patient_user,
            full_name='Kavita Nair',
            email=patient_email,
            contact_number='+91 97111 22334',
            role='Patient',
            department_name='Pediatrics',
            is_active=True
        )

        # Unauthenticated access redirects to patient_login
        anon_resp = self.client.get(reverse('patient_profile'))
        self.assertEqual(anon_resp.status_code, 302)
        self.assertIn(reverse('patient_login'), anon_resp.url)

        # Log in and open separate profile page
        self.client.post(reverse('patient_login'), {
            'email': patient_email,
            'password': 'ProfileView@123',
        })
        prof_resp = self.client.get(reverse('patient_profile'))
        self.assertEqual(prof_resp.status_code, 200)
        self.assertTemplateUsed(prof_resp, 'hospital/patient_profile.html')
        html = prof_resp.content.decode('utf-8')
        self.assertIn('Patient Profile', html)
        self.assertIn('Kavita Nair', html)
        self.assertIn(patient_email, html)
        self.assertIn('+91 97111 22334', html)
        self.assertIn('Pediatrics', html)
        self.assertIn('Active Account', html)
        self.assertIn('Recent Login Activity', html)
        self.assertIn(reverse('forgot_password'), html)
        self.assertIn('id="patientLogoutBtn"', html)

    def test_patient_portal_bootstrap_clean_layout(self):
        """Bootstrap 5 clean layout classes and offcanvas/navbar components render on patient pages"""
        patient_email = 'bootstrap.patient@example.com'
        patient_user = CustomUser.objects.create_user(
            email=patient_email,
            password='BootPass@123',
            first_name='Pooja',
            role='Patient',
            is_active=True
        )
        UserRegister.objects.create(
            user=patient_user,
            full_name='Pooja Verma',
            email=patient_email,
            contact_number='+91 98333 44556',
            role='Patient',
            department_name='General Outpatient',
            is_active=True
        )
        self.client.post(reverse('patient_login'), {
            'email': patient_email,
            'password': 'BootPass@123',
        })

        for url_name in ('patient_dashboard', 'patient_profile', 'patient_appointments', 'patient_suggestions', 'patient_services'):
            resp = self.client.get(reverse(url_name))
            self.assertEqual(resp.status_code, 200)
            html = resp.content.decode('utf-8')
            self.assertIn('bootstrap@5.3.3/dist/css/bootstrap.min.css', html)
            self.assertIn('offcanvas-lg offcanvas-start', html)
            self.assertIn('navbar navbar-expand-lg', html)
            self.assertIn('nav nav-pills', html)
            self.assertIn('container-fluid', html)
            self.assertIn('custom.css', html)




