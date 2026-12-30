from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone


phone_validator = RegexValidator(
    regex=r'^\+?[0-9\-\s]{7,15}$',
    message='Enter a valid phone number (7–15 digits).'
)


class User(AbstractUser):
    """Custom user model with role-based access control."""

    class Role(models.TextChoices):
        ADMIN = 'admin', 'Administrator'
        FACULTY = 'faculty', 'Faculty'
        STUDENT = 'student', 'Student'

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.STUDENT,
        db_index=True,
    )
    phone = models.CharField(
        max_length=20,
        blank=True,
        validators=[phone_validator],
    )
    avatar = models.ImageField(
        upload_to='avatars/',
        blank=True,
        null=True,
    )
    dark_mode = models.BooleanField(default=False)

    class Meta:
        ordering = ['username']
        verbose_name = 'User'
        verbose_name_plural = 'Users'

    @property
    def is_admin_role(self):
        return self.role == self.Role.ADMIN or self.is_superuser

    @property
    def is_faculty_role(self):
        return self.role == self.Role.FACULTY

    @property
    def is_student_role(self):
        return self.role == self.Role.STUDENT

    @property
    def display_name(self):
        full = self.get_full_name().strip()
        return full if full else self.username

    @property
    def initials(self):
        parts = self.display_name.split()
        if len(parts) >= 2:
            return (parts[0][0] + parts[-1][0]).upper()
        return self.display_name[:2].upper()

    @property
    def avatar_url(self):
        if self.avatar:
            return self.avatar.url
        if hasattr(self, 'student_profile') and self.student_profile.photo:
            return self.student_profile.photo.url
        if hasattr(self, 'faculty_profile') and self.faculty_profile.photo:
            return self.faculty_profile.photo.url
        return ''

    def get_dashboard_url_name(self):
        if self.is_admin_role:
            return 'academics:admin_dashboard'
        if self.is_faculty_role:
            return 'academics:faculty_dashboard'
        return 'academics:student_dashboard'

    def __str__(self):
        return f"{self.display_name} ({self.get_role_display()})"


class UserProfile(models.Model):
    """Extended profile metadata attached to every user."""

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='profile',
    )
    bio = models.TextField(blank=True, max_length=500)
    address = models.TextField(blank=True, max_length=300)
    designation_label = models.CharField(max_length=100, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Profile of {self.user.username}"


class ActivityLog(models.Model):
    """Audit trail of key actions shown on the Admin Dashboard."""

    ACTION_CHOICES = [
        ('login', 'Login'),
        ('logout', 'Logout'),
        ('create', 'Created'),
        ('update', 'Updated'),
        ('delete', 'Deleted'),
        ('export', 'Exported'),
        ('grade', 'Graded'),
        ('attendance', 'Attendance'),
    ]

    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='activities',
    )
    action = models.CharField(max_length=20, choices=ACTION_CHOICES, default='update')
    description = models.CharField(max_length=255)
    target_model = models.CharField(max_length=60, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Activity Log'
        verbose_name_plural = 'Activity Logs'

    def __str__(self):
        actor = self.user.username if self.user else 'System'
        return f"[{self.action}] {actor}: {self.description}"
