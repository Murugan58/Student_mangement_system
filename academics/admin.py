from django.contrib import admin

from .models import (
    Assignment,
    AssignmentSubmission,
    Attendance,
    AttendanceSummary,
    Department,
    Faculty,
    Marks,
    Notification,
    Student,
    Subject,
)


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ('department_id', 'code', 'name', 'hod_name', 'student_count', 'created_at')
    search_fields = ('department_id', 'code', 'name', 'hod_name')

    def student_count(self, obj):
        return obj.students.count()
    student_count.short_description = 'Students'


@admin.register(Faculty)
class FacultyAdmin(admin.ModelAdmin):
    list_display = ('employee_id', 'full_name', 'department', 'designation', 'phone', 'is_active')
    list_filter = ('department', 'designation', 'is_active')
    search_fields = ('employee_id', 'user__first_name', 'user__last_name', 'user__email')
    raw_id_fields = ('user',)


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ('register_number', 'full_name', 'department', 'year', 'semester', 'email', 'is_active')
    list_filter = ('department', 'year', 'semester', 'gender', 'is_active')
    search_fields = ('register_number', 'full_name', 'email', 'phone')
    list_editable = ('semester', 'is_active')
    raw_id_fields = ('user',)


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'department', 'year', 'semester', 'credits', 'faculty')
    list_filter = ('department', 'year', 'semester', 'credits')
    search_fields = ('code', 'name')


@admin.register(Marks)
class MarksAdmin(admin.ModelAdmin):
    list_display = (
        'student', 'subject', 'semester', 'internal_marks',
        'external_marks', 'assignment_marks', 'total_marks',
        'grade', 'grade_point', 'attendance_percentage', 'is_pass',
    )
    list_filter = ('semester', 'grade', 'is_pass', 'subject__department')
    search_fields = ('student__register_number', 'student__full_name', 'subject__code', 'subject__name')
    readonly_fields = ('total_marks', 'percentage', 'grade', 'grade_point', 'is_pass', 'updated_at')


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ('date', 'student', 'subject', 'status', 'marked_by')
    list_filter = ('status', 'date', 'subject__department')
    search_fields = ('student__register_number', 'student__full_name', 'subject__code')
    date_hierarchy = 'date'


@admin.register(AttendanceSummary)
class AttendanceSummaryAdmin(admin.ModelAdmin):
    list_display = ('student', 'department', 'year', 'semester', 'subject', 'total_classes', 'attended_classes', 'attendance_percentage', 'updated_at')
    list_filter = ('department', 'year', 'semester')
    search_fields = ('student__register_number', 'student__full_name', 'subject__code')
    readonly_fields = ('attendance_percentage', 'created_at', 'updated_at')


class AssignmentSubmissionInline(admin.TabularInline):
    model = AssignmentSubmission
    extra = 0


@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    list_display = ('title', 'subject', 'faculty', 'due_date', 'max_marks')
    list_filter = ('subject__department', 'due_date')
    search_fields = ('title', 'subject__code', 'subject__name')
    inlines = [AssignmentSubmissionInline]


@admin.register(AssignmentSubmission)
class AssignmentSubmissionAdmin(admin.ModelAdmin):
    list_display = ('assignment', 'student', 'status', 'marks_obtained', 'submitted_at', 'graded_at')
    list_filter = ('status', 'assignment__subject__department')
    search_fields = ('student__register_number', 'student__full_name', 'assignment__title')


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('title', 'notification_type', 'target_role', 'recipient', 'is_read', 'created_at')
    list_filter = ('notification_type', 'target_role', 'is_read', 'created_at')
    search_fields = ('title', 'message')
