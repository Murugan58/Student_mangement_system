from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.utils import timezone


phone_validator = RegexValidator(
    regex=r'^\+?[0-9\-\s]{7,15}$',
    message='Enter a valid phone number (7–15 digits).'
)


class Department(models.Model):
    """Academic department (e.g., Computer Science, Electronics)."""

    department_id = models.CharField(
        'Department ID',
        max_length=25,
        unique=True,
        null=True,
        blank=True,
        db_index=True,
        help_text='Unique identifier such as DEPT-CSE or D001.',
    )
    name = models.CharField(max_length=120, unique=True)
    code = models.CharField(max_length=15, unique=True, db_index=True)
    description = models.TextField(blank=True)
    hod_name = models.CharField('Head of Department', max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['code']
        verbose_name = 'Department'
        verbose_name_plural = 'Departments'

    def save(self, *args, **kwargs):
        if not self.department_id and self.code:
            self.department_id = f'DEPT-{self.code.upper()}'
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.code} - {self.name}"


class Faculty(models.Model):
    """Faculty profile linked to a custom User account."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='faculty_profile',
    )
    employee_id = models.CharField(max_length=30, unique=True, db_index=True)
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name='faculty_members',
    )
    designation = models.CharField(max_length=100, default='Assistant Professor')
    qualification = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=20, blank=True, validators=[phone_validator])
    joining_date = models.DateField(default=timezone.localdate)
    photo = models.ImageField(upload_to='faculty/', blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['employee_id']
        verbose_name = 'Faculty Member'
        verbose_name_plural = 'Faculty Members'

    @property
    def full_name(self):
        return self.user.display_name

    @property
    def email(self):
        return self.user.email

    def __str__(self):
        return f"{self.full_name} ({self.employee_id})"


class Student(models.Model):
    """Student academic profile linked to a custom User account."""

    YEAR_CHOICES = [(1, 'Year 1'), (2, 'Year 2'), (3, 'Year 3'), (4, 'Year 4')]
    SEMESTER_CHOICES = [(i, f'Semester {i}') for i in range(1, 9)]
    GENDER_CHOICES = [('Male', 'Male'), ('Female', 'Female'), ('Other', 'Other')]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='student_profile',
    )
    full_name = models.CharField(max_length=150, db_index=True)
    register_number = models.CharField(max_length=30, unique=True, db_index=True)
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=20, blank=True, validators=[phone_validator])
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name='students',
    )
    year = models.PositiveSmallIntegerField(choices=YEAR_CHOICES, default=1)
    semester = models.PositiveSmallIntegerField(choices=SEMESTER_CHOICES, default=1)
    advisor = models.ForeignKey(
        Faculty,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='advisees',
    )
    photo = models.ImageField(upload_to='students/', blank=True, null=True)
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=15, choices=GENDER_CHOICES, blank=True)
    address = models.TextField(blank=True)
    guardian_name = models.CharField(max_length=120, blank=True)
    guardian_phone = models.CharField(max_length=20, blank=True, validators=[phone_validator])
    admission_year = models.PositiveSmallIntegerField(default=2024)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['register_number']
        verbose_name = 'Student'
        verbose_name_plural = 'Students'

    def clean(self):
        super().clean()
        expected_semesters = (self.year * 2 - 1, self.year * 2)
        if self.semester not in expected_semesters:
            raise ValidationError({
                'semester': f"Semester for Year {self.year} should typically be {expected_semesters[0]} or {expected_semesters[1]}."
            })

    @property
    def initials(self):
        parts = self.full_name.split()
        if len(parts) >= 2:
            return (parts[0][0] + parts[-1][0]).upper()
        return self.full_name[:2].upper()

    @property
    def cgpa(self):
        from .services import calculate_student_cgpa
        return calculate_student_cgpa(self)

    @property
    def overall_attendance(self):
        from .services import calculate_student_attendance_pct
        return calculate_student_attendance_pct(self)

    @property
    def average_percentage(self):
        from .services import calculate_student_avg_percentage
        return calculate_student_avg_percentage(self)

    def __str__(self):
        return f"{self.full_name} ({self.register_number})"


class Subject(models.Model):
    """Course subject offered by a department in a specific semester."""

    name = models.CharField(max_length=150)
    code = models.CharField(max_length=20, unique=True, db_index=True)
    department = models.ForeignKey(
        Department,
        on_delete=models.CASCADE,
        related_name='subjects',
    )
    year = models.PositiveSmallIntegerField(
        choices=Student.YEAR_CHOICES,
        default=1,
    )
    semester = models.PositiveSmallIntegerField(
        choices=Student.SEMESTER_CHOICES,
        default=1,
    )
    credits = models.PositiveSmallIntegerField(
        default=4,
        validators=[MinValueValidator(1), MaxValueValidator(6)],
    )
    faculty = models.ForeignKey(
        Faculty,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='subjects',
    )
    max_internal = models.PositiveSmallIntegerField(default=30)
    max_external = models.PositiveSmallIntegerField(default=50)
    max_assignment = models.PositiveSmallIntegerField(default=20)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ['department__code', 'semester', 'code']
        verbose_name = 'Subject'
        verbose_name_plural = 'Subjects'

    def save(self, *args, **kwargs):
        if self.semester and not kwargs.get('update_fields'):
            expected_year = (self.semester + 1) // 2
            if self.year not in (1, 2, 3, 4):
                self.year = min(4, max(1, expected_year))
        super().save(*args, **kwargs)

    @property
    def max_total(self):
        return self.max_internal + self.max_external + self.max_assignment

    def __str__(self):
        return f"{self.code} - {self.name}"


class Marks(models.Model):
    """Academic marks record per student, subject, and semester."""

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name='marks',
    )
    subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE,
        related_name='marks',
    )
    semester = models.PositiveSmallIntegerField(choices=Student.SEMESTER_CHOICES)
    internal_marks = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0'))],
    )
    external_marks = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0'))],
    )
    assignment_marks = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0'))],
    )
    total_marks = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        default=Decimal('0.00'),
        editable=False,
    )
    percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('0.00'),
        editable=False,
    )
    attendance_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('100'))],
    )
    grade = models.CharField(max_length=5, default='F', editable=False)
    grade_point = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        default=Decimal('0.00'),
        editable=False,
    )
    is_pass = models.BooleanField(default=False, editable=False)
    remarks = models.CharField(max_length=255, blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='updated_marks',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['semester', 'subject__code']
        unique_together = ('student', 'subject', 'semester')
        verbose_name = 'Marks Record'
        verbose_name_plural = 'Marks Records'

    def clean(self):
        super().clean()
        if self.subject_id:
            if self.internal_marks > self.subject.max_internal:
                raise ValidationError({
                    'internal_marks': f'Cannot exceed {self.subject.max_internal}.'
                })
            if self.external_marks > self.subject.max_external:
                raise ValidationError({
                    'external_marks': f'Cannot exceed {self.subject.max_external}.'
                })
            if self.assignment_marks > self.subject.max_assignment:
                raise ValidationError({
                    'assignment_marks': f'Cannot exceed {self.subject.max_assignment}.'
                })

    @staticmethod
    def compute_grade(pct):
        p = float(pct)
        if p >= 90:
            return 'O', Decimal('10.00'), True
        if p >= 80:
            return 'A+', Decimal('9.00'), True
        if p >= 70:
            return 'A', Decimal('8.00'), True
        if p >= 60:
            return 'B+', Decimal('7.00'), True
        if p >= 50:
            return 'B', Decimal('6.00'), True
        if p >= 40:
            return 'C', Decimal('5.00'), True
        return 'F', Decimal('0.00'), False

    def save(self, *args, **kwargs):
        self.total_marks = (
            Decimal(self.internal_marks)
            + Decimal(self.external_marks)
            + Decimal(self.assignment_marks)
        )
        max_total = self.subject.max_total or 100
        self.percentage = round((self.total_marks / Decimal(max_total)) * Decimal('100'), 2)
        self.grade, self.grade_point, self.is_pass = self.compute_grade(self.percentage)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.student.register_number} | {self.subject.code} | Sem {self.semester} | {self.grade}"


class Attendance(models.Model):
    """Daily attendance entry for a student in a subject."""

    class Status(models.TextChoices):
        PRESENT = 'Present', 'Present'
        ABSENT = 'Absent', 'Absent'
        LATE = 'Late', 'Late'
        EXCUSED = 'Excused', 'Excused'

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name='attendance_records',
    )
    subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE,
        related_name='attendance_records',
    )
    date = models.DateField(default=timezone.localdate, db_index=True)
    status = models.CharField(
        max_length=15,
        choices=Status.choices,
        default=Status.PRESENT,
    )
    remarks = models.CharField(max_length=200, blank=True)
    marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='marked_attendances',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', 'student__register_number']
        unique_together = ('student', 'subject', 'date')
        verbose_name = 'Attendance'
        verbose_name_plural = 'Attendance Records'

    def __str__(self):
        return f"{self.student.register_number} | {self.subject.code} | {self.date} ({self.status})"


class AttendanceSummary(models.Model):
    """Aggregate attendance summary (Total Classes & Attended Classes) per student/semester."""

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name='attendance_summaries',
    )
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name='attendance_summaries',
    )
    year = models.PositiveSmallIntegerField(choices=Student.YEAR_CHOICES, default=1)
    semester = models.PositiveSmallIntegerField(choices=Student.SEMESTER_CHOICES, default=1)
    subject = models.ForeignKey(
        Subject,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='attendance_summaries',
        help_text='Optional. Leave blank for overall semester attendance.',
    )
    total_classes = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    attended_classes = models.PositiveIntegerField(default=0)
    attendance_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('0.00'),
        editable=False,
    )
    remarks = models.CharField(max_length=200, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='recorded_attendance_summaries',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at', 'student__register_number']
        unique_together = ('student', 'semester', 'subject')
        verbose_name = 'Attendance Summary'
        verbose_name_plural = 'Attendance Summaries'

    def clean(self):
        super().clean()
        if self.total_classes is not None and self.total_classes <= 0:
            raise ValidationError({'total_classes': 'Total classes must be greater than zero.'})
        if self.attended_classes is not None and self.total_classes is not None:
            if self.attended_classes > self.total_classes:
                raise ValidationError({
                    'attended_classes': 'Attended classes cannot exceed total classes.'
                })

    def save(self, *args, **kwargs):
        if self.student_id and not self.department_id:
            self.department_id = self.student.department_id
        if self.total_classes and self.total_classes > 0:
            self.attendance_percentage = round(
                (Decimal(self.attended_classes) / Decimal(self.total_classes)) * Decimal('100'),
                2,
            )
        else:
            self.attendance_percentage = Decimal('0.00')
        super().save(*args, **kwargs)
        # Sync to matching Marks row when subject is specified
        if self.subject_id:
            Marks.objects.filter(
                student_id=self.student_id,
                subject_id=self.subject_id,
                semester=self.semester,
            ).update(attendance_percentage=self.attendance_percentage)

    def __str__(self):
        subj = self.subject.code if self.subject else 'Overall'
        return f"{self.student.register_number} | Sem {self.semester} | {subj} | {self.attendance_percentage}%"


class Assignment(models.Model):
    """Course assignment created by faculty."""

    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE,
        related_name='assignments',
    )
    faculty = models.ForeignKey(
        Faculty,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assignments',
    )
    due_date = models.DateField()
    max_marks = models.PositiveSmallIntegerField(default=20)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-due_date', '-created_at']
        verbose_name = 'Assignment'
        verbose_name_plural = 'Assignments'

    def __str__(self):
        return f"{self.subject.code}: {self.title}"


class AssignmentSubmission(models.Model):
    """Tracks each student's submission and marks for an assignment."""

    class Status(models.TextChoices):
        PENDING = 'Pending', 'Pending'
        SUBMITTED = 'Submitted', 'Submitted'
        GRADED = 'Graded', 'Graded'
        LATE = 'Late', 'Late'

    assignment = models.ForeignKey(
        Assignment,
        on_delete=models.CASCADE,
        related_name='submissions',
    )
    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name='assignment_submissions',
    )
    marks_obtained = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal('0'))],
    )
    status = models.CharField(
        max_length=15,
        choices=Status.choices,
        default=Status.PENDING,
    )
    feedback = models.TextField(blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    graded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['student__register_number']
        unique_together = ('assignment', 'student')
        verbose_name = 'Assignment Submission'
        verbose_name_plural = 'Assignment Submissions'

    def __str__(self):
        return f"{self.student.register_number} - {self.assignment.title} ({self.status})"


class Notification(models.Model):
    """Targeted or broadcast system notifications."""

    class Type(models.TextChoices):
        INFO = 'info', 'Information'
        SUCCESS = 'success', 'Success'
        WARNING = 'warning', 'Warning'
        DANGER = 'danger', 'Alert'

    class Audience(models.TextChoices):
        ALL = 'all', 'All Users'
        ADMIN = 'admin', 'Administrators'
        FACULTY = 'faculty', 'Faculty'
        STUDENT = 'student', 'Students'

    title = models.CharField(max_length=160)
    message = models.TextField()
    notification_type = models.CharField(
        max_length=15,
        choices=Type.choices,
        default=Type.INFO,
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='direct_notifications',
        help_text='Leave blank to broadcast to the target role.',
    )
    target_role = models.CharField(
        max_length=15,
        choices=Audience.choices,
        default=Audience.ALL,
    )
    is_read = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='sent_notifications',
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Notification'
        verbose_name_plural = 'Notifications'

    def __str__(self):
        return f"{self.title} ({self.get_target_role_display()})"


class NotificationRead(models.Model):
    """Per-user read receipt for broadcast notifications."""

    notification = models.ForeignKey(
        Notification,
        on_delete=models.CASCADE,
        related_name='read_receipts',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notification_reads',
    )
    read_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('notification', 'user')
