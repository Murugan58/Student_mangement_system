from django.urls import path

from . import views

app_name = 'academics'

urlpatterns = [
    # Root & Dashboards
    path('', views.dashboard_redirect, name='dashboard_redirect'),
    path('dashboard/admin/', views.admin_dashboard, name='admin_dashboard'),
    path('dashboard/faculty/', views.faculty_dashboard, name='faculty_dashboard'),
    path('dashboard/student/', views.student_dashboard, name='student_dashboard'),

    # Students
    path('students/', views.student_list, name='student_list'),
    path('students/add/', views.student_create, name='student_create'),
    path('students/<int:pk>/', views.student_detail, name='student_detail'),
    path('students/<int:pk>/edit/', views.student_edit, name='student_edit'),
    path('students/<int:pk>/delete/', views.student_delete, name='student_delete'),
    path('students/<int:pk>/export/pdf/', views.export_student_pdf, name='export_student_pdf'),

    # Departments
    path('departments/', views.department_list, name='department_list'),
    path('departments/add/', views.department_create, name='department_create'),
    path('departments/<int:pk>/edit/', views.department_edit, name='department_edit'),
    path('departments/<int:pk>/delete/', views.department_delete, name='department_delete'),

    # Faculty
    path('faculty/', views.faculty_list, name='faculty_list'),
    path('faculty/add/', views.faculty_create, name='faculty_create'),
    path('faculty/<int:pk>/', views.faculty_detail, name='faculty_detail'),
    path('faculty/<int:pk>/edit/', views.faculty_edit, name='faculty_edit'),
    path('faculty/<int:pk>/delete/', views.faculty_delete, name='faculty_delete'),

    # Subjects
    path('subjects/', views.subject_list, name='subject_list'),
    path('subjects/add/', views.subject_create, name='subject_create'),
    path('subjects/<int:pk>/edit/', views.subject_edit, name='subject_edit'),
    path('subjects/<int:pk>/delete/', views.subject_delete, name='subject_delete'),

    # Marks / Performance & Marklist Generator
    path('marks/', views.marks_list, name='marks_list'),
    path('marks/add/', views.marks_create, name='marks_create'),
    path('marks/<int:pk>/edit/', views.marks_edit, name='marks_edit'),
    path('marks/<int:pk>/delete/', views.marks_delete, name='marks_delete'),
    path('marklist/', views.marklist_view, name='marklist'),

    # Attendance (Daily + Summary Total/Attended Classes)
    path('attendance/', views.attendance_list, name='attendance_list'),
    path('attendance/mark/', views.attendance_mark, name='attendance_mark'),
    path('attendance/summary/', views.attendance_summary_list, name='attendance_summary_list'),
    path('attendance/summary/add/', views.attendance_summary_create, name='attendance_summary_create'),
    path('attendance/summary/<int:pk>/edit/', views.attendance_summary_edit, name='attendance_summary_edit'),
    path('attendance/summary/<int:pk>/delete/', views.attendance_summary_delete, name='attendance_summary_delete'),

    # Assignments
    path('assignments/', views.assignment_list, name='assignment_list'),
    path('assignments/add/', views.assignment_create, name='assignment_create'),
    path('assignments/<int:pk>/grade/', views.assignment_grade, name='assignment_grade'),

    # Analytics & Exports
    path('analytics/', views.analytics_view, name='analytics'),
    path('exports/students/excel/', views.export_students_excel, name='export_students_excel'),
    path('exports/marks/excel/', views.export_marks_excel, name='export_marks_excel'),
    path('exports/analytics/pdf/', views.export_analytics_pdf, name='export_analytics_pdf'),

    # Notifications
    path('notifications/', views.notification_list, name='notification_list'),
    path('notifications/send/', views.notification_create, name='notification_create'),
    path('notifications/<int:pk>/read/', views.notification_mark_read, name='notification_mark_read'),
    path('notifications/read-all/', views.notification_mark_all_read, name='notification_mark_all_read'),

    # Global Search & Helper APIs
    path('search/', views.search_view, name='search'),
    path('api/search/', views.search_api, name='search_api'),
    path('api/students-filter/', views.students_by_filter_api, name='students_by_filter_api'),
    path('api/subject-meta/', views.subject_meta_api, name='subject_meta_api'),
]
