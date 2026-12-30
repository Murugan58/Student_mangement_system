from django import forms
from django.db import transaction

from accounts.models import User
from .models import (
    Assignment,
    AttendanceSummary,
    Department,
    Faculty,
    Marks,
    Notification,
    Student,
    Subject,
)


class BootstrapFormMixin:
    """Apply consistent Bootstrap 5 classes to every form widget."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs.setdefault('class', 'form-check-input')
            elif isinstance(widget, forms.Select):
                widget.attrs.setdefault('class', 'form-select')
            elif isinstance(widget, forms.ClearableFileInput):
                widget.attrs.setdefault('class', 'form-control')
            else:
                widget.attrs.setdefault('class', 'form-control')


class DepartmentForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Department
        fields = ['department_id', 'name', 'code', 'hod_name', 'description']
        widgets = {
            'department_id': forms.TextInput(attrs={'placeholder': 'e.g., DEPT-CSE (auto-generated if blank)'}),
            'code': forms.TextInput(attrs={'placeholder': 'e.g., CSE'}),
            'description': forms.Textarea(attrs={'rows': 3}),
        }

    def clean_department_id(self):
        val = self.cleaned_data.get('department_id')
        if val:
            val = val.strip().upper()
            qs = Department.objects.filter(department_id__iexact=val)
            if self.instance and self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError('This Department ID is already in use.')
        return val

    def clean_code(self):
        code = (self.cleaned_data.get('code') or '').strip().upper()
        qs = Department.objects.filter(code__iexact=code)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError('A department with this code already exists.')
        return code


class FacultyForm(BootstrapFormMixin, forms.ModelForm):
    first_name = forms.CharField(max_length=100)
    last_name = forms.CharField(max_length=100, required=False)
    email = forms.EmailField()
    username = forms.CharField(max_length=150, required=False, help_text='Auto-generated from Employee ID if left blank.')
    password = forms.CharField(
        required=False,
        widget=forms.PasswordInput(attrs={'placeholder': 'Leave blank to keep/default (Faculty@123)'}),
        help_text='Minimum 8 characters for new accounts.',
    )

    class Meta:
        model = Faculty
        fields = [
            'employee_id', 'department', 'designation', 'qualification',
            'phone', 'joining_date', 'photo', 'is_active',
        ]
        widgets = {
            'joining_date': forms.DateInput(attrs={'type': 'date'}),
            'photo': forms.ClearableFileInput(attrs={'accept': 'image/*'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and self.instance.user_id:
            self.fields['first_name'].initial = self.instance.user.first_name
            self.fields['last_name'].initial = self.instance.user.last_name
            self.fields['email'].initial = self.instance.user.email
            self.fields['username'].initial = self.instance.user.username
            self.fields['username'].widget.attrs['readonly'] = True

    def clean_employee_id(self):
        emp_id = (self.cleaned_data.get('employee_id') or '').strip().upper()
        qs = Faculty.objects.filter(employee_id__iexact=emp_id)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError('This Faculty ID already exists. Please enter a unique ID.')
        return emp_id

    def clean_username(self):
        username = self.cleaned_data.get('username', '').strip()
        if not self.instance.pk and username and User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError('This username is already taken.')
        return username

    @transaction.atomic
    def save(self, commit=True):
        faculty = super().save(commit=False)
        if not faculty.user_id:
            raw_username = self.cleaned_data.get('username') or self.cleaned_data['employee_id'].lower()
            username = raw_username
            counter = 1
            while User.objects.filter(username=username).exists():
                username = f"{raw_username}{counter}"
                counter += 1
            user = User.objects.create_user(
                username=username,
                email=self.cleaned_data['email'],
                first_name=self.cleaned_data['first_name'],
                last_name=self.cleaned_data.get('last_name', ''),
                phone=self.cleaned_data.get('phone', ''),
                role=User.Role.FACULTY,
                password=self.cleaned_data.get('password') or 'Faculty@123',
            )
            faculty.user = user
        else:
            user = faculty.user
            user.first_name = self.cleaned_data['first_name']
            user.last_name = self.cleaned_data.get('last_name', '')
            user.email = self.cleaned_data['email']
            user.phone = self.cleaned_data.get('phone', '')
            if self.cleaned_data.get('password'):
                user.set_password(self.cleaned_data['password'])
            user.save()
        if faculty.photo:
            user.avatar = faculty.photo
            user.save(update_fields=['avatar'])
        if commit:
            faculty.save()
        return faculty


class StudentForm(BootstrapFormMixin, forms.ModelForm):
    username = forms.CharField(
        max_length=150,
        required=False,
        help_text='Optional. Defaults to register number (lowercase) for new students.',
    )
    password = forms.CharField(
        required=False,
        widget=forms.PasswordInput(attrs={'placeholder': 'Default: Student@123 (leave blank to keep existing)'}),
    )

    class Meta:
        model = Student
        fields = [
            'full_name', 'register_number', 'email', 'phone',
            'department', 'year', 'semester', 'advisor',
            'photo', 'date_of_birth', 'gender', 'admission_year',
            'guardian_name', 'guardian_phone', 'address', 'is_active',
        ]
        widgets = {
            'date_of_birth': forms.DateInput(attrs={'type': 'date'}),
            'address': forms.Textarea(attrs={'rows': 2}),
            'photo': forms.ClearableFileInput(attrs={'accept': 'image/*'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and self.instance.user_id:
            self.fields['username'].initial = self.instance.user.username
            self.fields['username'].widget.attrs['readonly'] = True

    def clean_register_number(self):
        reg = (self.cleaned_data.get('register_number') or '').strip().upper()
        qs = Student.objects.filter(register_number__iexact=reg)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError('This Register Number is already registered. Register Number must be unique.')
        return reg

    def clean_photo(self):
        photo = self.cleaned_data.get('photo')
        if photo and hasattr(photo, 'size') and photo.size > 3 * 1024 * 1024:
            raise forms.ValidationError('Profile photo must be smaller than 3 MB.')
        return photo

    def clean_employee_id(self):
        emp_id = (self.cleaned_data.get('employee_id') or '').strip().upper()
        qs = Faculty.objects.filter(employee_id__iexact=emp_id)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError('This Faculty ID already exists. Please enter a unique ID.')
        return emp_id

    def clean_username(self):
        username = self.cleaned_data.get('username', '').strip()
        if not self.instance.pk and username and User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError('This username is already taken.')
        return username

    @transaction.atomic
    def save(self, commit=True):
        student = super().save(commit=False)
        parts = student.full_name.strip().split(' ', 1)
        first_name = parts[0]
        last_name = parts[1] if len(parts) > 1 else ''
        if not student.user_id:
            raw_username = self.cleaned_data.get('username') or student.register_number.lower()
            username = raw_username
            counter = 1
            while User.objects.filter(username=username).exists():
                username = f"{raw_username}{counter}"
                counter += 1
            user = User.objects.create_user(
                username=username,
                email=student.email,
                first_name=first_name,
                last_name=last_name,
                phone=student.phone,
                role=User.Role.STUDENT,
                password=self.cleaned_data.get('password') or 'Student@123',
            )
            student.user = user
        else:
            user = student.user
            user.first_name = first_name
            user.last_name = last_name
            user.email = student.email
            user.phone = student.phone
            if self.cleaned_data.get('password'):
                user.set_password(self.cleaned_data['password'])
            user.save()
        if student.photo:
            user.avatar = student.photo
            user.save(update_fields=['avatar'])
        if commit:
            student.save()
        return student


class SubjectForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Subject
        fields = [
            'code', 'name', 'department', 'year', 'semester', 'credits',
            'faculty', 'max_internal', 'max_external', 'max_assignment', 'description',
        ]
        widgets = {
            'code': forms.TextInput(attrs={'placeholder': 'e.g., CS501'}),
            'description': forms.Textarea(attrs={'rows': 2}),
        }

    def clean_code(self):
        code = (self.cleaned_data.get('code') or '').strip().upper()
        qs = Subject.objects.filter(code__iexact=code)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError('A subject with this Subject Code already exists.')
        return code


class RegisterNumberChoiceField(forms.ModelChoiceField):
    """Display students by Register Number first for quick lookup."""

    def label_from_instance(self, obj):
        return f"{obj.register_number} — {obj.full_name} ({obj.department.code} Y{obj.year}/S{obj.semester})"


class MarksForm(BootstrapFormMixin, forms.ModelForm):
    student = RegisterNumberChoiceField(
        queryset=Student.objects.select_related('department').order_by('register_number'),
        empty_label='-- Select Student by Register Number --',
    )

    class Meta:
        model = Marks
        fields = [
            'student', 'semester', 'subject',
            'internal_marks', 'external_marks', 'assignment_marks',
            'attendance_percentage', 'remarks',
        ]
        widgets = {
            'internal_marks': forms.NumberInput(attrs={'step': '0.5', 'min': '0', 'id': 'id_internal_marks'}),
            'external_marks': forms.NumberInput(attrs={'step': '0.5', 'min': '0', 'id': 'id_external_marks'}),
            'assignment_marks': forms.NumberInput(attrs={'step': '0.5', 'min': '0', 'id': 'id_assignment_marks'}),
            'attendance_percentage': forms.NumberInput(attrs={'step': '0.1', 'min': '0', 'max': '100'}),
        }

    def __init__(self, *args, allowed_students=None, allowed_subjects=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['student'].widget.attrs['class'] = 'form-select'
        if allowed_students is not None:
            self.fields['student'].queryset = allowed_students.order_by('register_number')
        if allowed_subjects is not None:
            self.fields['subject'].queryset = allowed_subjects.order_by('code')


class AttendanceSummaryForm(BootstrapFormMixin, forms.ModelForm):
    """Manual Total Classes / Attended Classes entry with automatic percentage calculation."""

    student = RegisterNumberChoiceField(
        queryset=Student.objects.select_related('department').order_by('register_number'),
        empty_label='-- Select Student --',
    )

    class Meta:
        model = AttendanceSummary
        fields = [
            'department', 'year', 'semester', 'student', 'subject',
            'total_classes', 'attended_classes', 'remarks',
        ]
        widgets = {
            'total_classes': forms.NumberInput(attrs={'min': '1', 'id': 'id_total_classes', 'placeholder': 'e.g., 60'}),
            'attended_classes': forms.NumberInput(attrs={'min': '0', 'id': 'id_attended_classes', 'placeholder': 'e.g., 54'}),
            'remarks': forms.TextInput(attrs={'placeholder': 'Optional note'}),
        }

    def __init__(self, *args, allowed_students=None, allowed_subjects=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['subject'].required = False
        self.fields['subject'].empty_label = 'Overall Semester Attendance (All Subjects)'
        self.fields['student'].widget.attrs['class'] = 'form-select'
        if allowed_students is not None:
            self.fields['student'].queryset = allowed_students.order_by('register_number')
        if allowed_subjects is not None:
            self.fields['subject'].queryset = allowed_subjects.order_by('code')


class AssignmentForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Assignment
        fields = ['title', 'subject', 'faculty', 'due_date', 'max_marks', 'description']
        widgets = {
            'due_date': forms.DateInput(attrs={'type': 'date'}),
            'description': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, allowed_subjects=None, **kwargs):
        super().__init__(*args, **kwargs)
        if allowed_subjects is not None:
            self.fields['subject'].queryset = allowed_subjects


class NotificationForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Notification
        fields = ['title', 'message', 'notification_type', 'target_role', 'recipient']
        widgets = {
            'message': forms.Textarea(attrs={'rows': 3}),
        }
