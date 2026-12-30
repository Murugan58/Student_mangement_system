import json
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Avg, Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import admin_required, faculty_or_admin_required, student_required
from accounts.models import ActivityLog
from .exports import (
    generate_analytics_pdf,
    generate_marks_excel,
    generate_student_pdf,
    generate_students_excel,
)
from .forms import (
    AssignmentForm,
    AttendanceSummaryForm,
    DepartmentForm,
    FacultyForm,
    MarksForm,
    NotificationForm,
    StudentForm,
    SubjectForm,
)
from .models import (
    Assignment,
    AssignmentSubmission,
    Attendance,
    AttendanceSummary,
    Department,
    Faculty,
    Marks,
    Notification,
    NotificationRead,
    Student,
    Subject,
)
from .services import (
    build_analytics_payload,
    calculate_semester_gpa,
    calculate_student_attendance_pct,
    calculate_student_avg_percentage,
    calculate_student_cgpa,
    get_faculty_students,
    get_faculty_subjects,
    get_student_rankings,
    get_user_notifications,
    log_activity,
    sync_attendance_to_marks,
)


# ---------------------------------------------------------------------------
# Error Handlers
# ---------------------------------------------------------------------------

def error_403(request, exception=None):
    return render(request, 'errors/403.html', status=403)


def error_404(request, exception=None):
    return render(request, 'errors/404.html', status=404)


def error_500(request):
    return render(request, 'errors/500.html', status=500)


# ---------------------------------------------------------------------------
# Helper Access Checks
# ---------------------------------------------------------------------------

def _get_accessible_students(user):
    if user.is_admin_role:
        return Student.objects.select_related('department', 'advisor', 'user')
    if user.is_faculty_role and hasattr(user, 'faculty_profile'):
        return get_faculty_students(user.faculty_profile)
    if user.is_student_role and hasattr(user, 'student_profile'):
        return Student.objects.filter(pk=user.student_profile.pk).select_related('department', 'advisor', 'user')
    return Student.objects.none()


def _get_accessible_subjects(user):
    if user.is_admin_role:
        return Subject.objects.select_related('department', 'faculty')
    if user.is_faculty_role and hasattr(user, 'faculty_profile'):
        return get_faculty_subjects(user.faculty_profile)
    return Subject.objects.none()


def _can_view_student(user, student):
    if user.is_admin_role:
        return True
    if user.is_student_role and hasattr(user, 'student_profile'):
        return user.student_profile.pk == student.pk
    if user.is_faculty_role and hasattr(user, 'faculty_profile'):
        return get_faculty_students(user.faculty_profile).filter(pk=student.pk).exists()
    return False


# ---------------------------------------------------------------------------
# Dashboards
# ---------------------------------------------------------------------------

@login_required
def dashboard_redirect(request):
    """Redirect authenticated users to their role-specific dashboard."""
    return redirect(request.user.get_dashboard_url_name())


@admin_required
def admin_dashboard(request):
    total_students = Student.objects.filter(is_active=True).count()
    total_faculty = Faculty.objects.filter(is_active=True).count()
    total_departments = Department.objects.count()
    total_subjects = Subject.objects.count()

    analytics = build_analytics_payload()
    recent_activities = ActivityLog.objects.select_related('user')[:8]
    notifications = get_user_notifications(request.user, limit=5)

    context = {
        'total_students': total_students,
        'total_faculty': total_faculty,
        'total_departments': total_departments,
        'total_subjects': total_subjects,
        'avg_performance': analytics['overall_avg'],
        'avg_attendance': analytics['overall_att'],
        'pass_rate': analytics['overall_pass_rate'],
        'top_students': analytics['top_students'][:5],
        'support_count': len(analytics['support_students']),
        'support_students': analytics['support_students'][:5],
        'recent_activities': recent_activities,
        'notifications': notifications,
        'charts_json': json.dumps(analytics['charts']),
    }
    return render(request, 'dashboards/admin_dashboard.html', context)


@login_required
def faculty_dashboard(request):
    if not (request.user.is_faculty_role or request.user.is_admin_role):
        raise PermissionDenied()

    faculty = getattr(request.user, 'faculty_profile', None)
    if faculty is None and request.user.is_admin_role:
        faculty = Faculty.objects.first()

    if faculty is None:
        messages.warning(request, 'No faculty profile is linked to your account yet.')
        return render(request, 'dashboards/faculty_dashboard.html', {'faculty': None})

    students_qs = get_faculty_students(faculty)
    subjects_qs = get_faculty_subjects(faculty)
    marks_qs = Marks.objects.filter(student__in=students_qs, subject__in=subjects_qs)
    avg_perf = marks_qs.aggregate(a=Avg('percentage'))['a']
    avg_perf = round(float(avg_perf), 2) if avg_perf is not None else 0.0

    att_qs = Attendance.objects.filter(student__in=students_qs, subject__in=subjects_qs)
    att_total = att_qs.count()
    att_present = att_qs.filter(status__in=['Present', 'Late', 'Excused']).count()
    avg_att = round((att_present / att_total * 100.0), 2) if att_total else 0.0

    assignments = Assignment.objects.filter(subject__in=subjects_qs).select_related('subject')[:6]
    pending_subs = AssignmentSubmission.objects.filter(
        assignment__subject__in=subjects_qs,
        status=AssignmentSubmission.Status.SUBMITTED,
    ).count()

    rankings = get_student_rankings(students_qs)
    support_students = [r for r in rankings if r['needs_support']][:5]

    subj_labels, subj_avgs = [], []
    for row in marks_qs.values('subject__code').annotate(a=Avg('percentage')).order_by('subject__code')[:8]:
        subj_labels.append(row['subject__code'])
        subj_avgs.append(round(float(row['a'] or 0), 2))

    grade_order = ['O', 'A+', 'A', 'B+', 'B', 'C', 'F']
    gmap = {g: 0 for g in grade_order}
    for row in marks_qs.values('grade').annotate(c=Count('id')):
        if row['grade'] in gmap:
            gmap[row['grade']] = row['c']

    context = {
        'faculty': faculty,
        'assigned_students_count': students_qs.count(),
        'assigned_subjects_count': subjects_qs.count(),
        'avg_performance': avg_perf,
        'avg_attendance': avg_att,
        'pending_subs': pending_subs,
        'subjects': subjects_qs[:6],
        'top_students': rankings[:5],
        'support_students': support_students,
        'assignments': assignments,
        'notifications': get_user_notifications(request.user, limit=5),
        'charts_json': json.dumps({
            'subjects': {'labels': subj_labels, 'avg': subj_avgs},
            'grades': {'labels': grade_order, 'counts': [gmap[g] for g in grade_order]},
        }),
    }
    return render(request, 'dashboards/faculty_dashboard.html', context)


@student_required
def student_dashboard(request):
    student = getattr(request.user, 'student_profile', None)
    if student is None:
        messages.error(request, 'No student profile is linked to this account. Please contact Admin.')
        return redirect('accounts:profile')

    marks_qs = student.marks.select_related('subject').order_by('semester', 'subject__code')
    semesters = sorted({m.semester for m in marks_qs})

    sem_filter = request.GET.get('semester')
    if sem_filter and sem_filter.isdigit():
        display_marks = marks_qs.filter(semester=int(sem_filter))
    else:
        display_marks = marks_qs

    cgpa = calculate_student_cgpa(student)
    avg_pct = calculate_student_avg_percentage(student)
    overall_att = calculate_student_attendance_pct(student)

    # Semester-wise progression chart
    sem_labels, sem_sgpas, sem_pcts = [], [], []
    for sem in semesters:
        sem_labels.append(f'Sem {sem}')
        sem_sgpas.append(calculate_semester_gpa(student, sem))
        sem_avg = marks_qs.filter(semester=sem).aggregate(a=Avg('percentage'))['a']
        sem_pcts.append(round(float(sem_avg or 0), 2))

    # Subject-wise chart (current or latest semester)
    latest_sem = int(sem_filter) if (sem_filter and sem_filter.isdigit()) else (semesters[-1] if semesters else student.semester)
    latest_marks = [m for m in marks_qs if m.semester == latest_sem]
    subj_labels = [m.subject.code for m in latest_marks]
    subj_scores = [float(m.percentage) for m in latest_marks]
    subj_att = [float(m.attendance_percentage) for m in latest_marks]

    # Attendance per subject summary
    subject_attendance = []
    for subj in Subject.objects.filter(department=student.department, semester=student.semester).order_by('code'):
        pct = calculate_student_attendance_pct(student, subj)
        total_cls = student.attendance_records.filter(subject=subj).count()
        present_cls = student.attendance_records.filter(subject=subj, status__in=['Present', 'Late', 'Excused']).count()
        subject_attendance.append({
            'subject': subj,
            'percentage': pct,
            'present': present_cls,
            'total': total_cls,
        })

    # Student's own assignments
    dept_assignments = Assignment.objects.filter(
        subject__department=student.department,
        subject__semester=student.semester,
    ).select_related('subject')
    sub_map = {
        sub.assignment_id: sub
        for sub in AssignmentSubmission.objects.filter(student=student)
    }
    assignment_rows = []
    for a in dept_assignments:
        assignment_rows.append({
            'assignment': a,
            'submission': sub_map.get(a.id),
        })

    context = {
        'student': student,
        'cgpa': cgpa,
        'avg_pct': avg_pct,
        'overall_att': overall_att,
        'marks': display_marks,
        'semesters': semesters,
        'selected_semester': sem_filter or '',
        'subject_attendance': subject_attendance,
        'assignment_rows': assignment_rows,
        'notifications': get_user_notifications(request.user, limit=5),
        'charts_json': json.dumps({
            'history': {'labels': sem_labels, 'sgpa': sem_sgpas, 'avg': sem_pcts},
            'subjects': {'labels': subj_labels, 'scores': subj_scores, 'attendance': subj_att},
        }),
    }
    return render(request, 'dashboards/student_dashboard.html', context)


# ---------------------------------------------------------------------------
# Student Management (CRUD)
# ---------------------------------------------------------------------------

@faculty_or_admin_required
def student_list(request):
    qs = _get_accessible_students(request.user)
    query = request.GET.get('q', '').strip()
    dept_id = request.GET.get('department', '').strip()
    year = request.GET.get('year', '').strip()
    status = request.GET.get('status', '').strip()

    if query:
        qs = qs.filter(
            Q(full_name__icontains=query)
            | Q(register_number__icontains=query)
            | Q(email__icontains=query)
            | Q(phone__icontains=query)
        )
    if dept_id.isdigit():
        qs = qs.filter(department_id=int(dept_id))
    if year.isdigit():
        qs = qs.filter(year=int(year))
    if status == 'active':
        qs = qs.filter(is_active=True)
    elif status == 'inactive':
        qs = qs.filter(is_active=False)

    paginator = Paginator(qs.order_by('register_number'), 12)
    page_obj = paginator.get_page(request.GET.get('page'))

    # Enrich page items with computed KPIs efficiently
    rankings_map = {r['student'].id: r for r in get_student_rankings(page_obj.object_list)}
    for s in page_obj.object_list:
        r = rankings_map.get(s.id, {})
        s.calc_cgpa = r.get('cgpa', 0.0)
        s.calc_att = r.get('attendance_pct', 0.0)
        s.calc_avg = r.get('avg_percentage', 0.0)

    context = {
        'page_obj': page_obj,
        'departments': Department.objects.all(),
        'query': query,
        'selected_dept': dept_id,
        'selected_year': year,
        'selected_status': status,
        'total_count': paginator.count,
    }
    return render(request, 'students/student_list.html', context)


@faculty_or_admin_required
def student_create(request):
    form = StudentForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        student = form.save()
        log_activity(request, 'create', f"Added student {student.full_name} ({student.register_number}).", 'Student')
        messages.success(request, f"Student '{student.full_name}' added successfully. Login username: {student.user.username}")
        return redirect('academics:student_detail', pk=student.pk)
    return render(request, 'students/student_form.html', {
        'form': form,
        'title': 'Add New Student',
        'is_edit': False,
    })


@login_required
def student_detail(request, pk):
    student = get_object_or_404(Student.objects.select_related('department', 'advisor', 'user'), pk=pk)
    if not _can_view_student(request.user, student):
        raise PermissionDenied('You do not have permission to view this student record.')

    marks_qs = student.marks.select_related('subject').order_by('semester', 'subject__code')
    semesters = sorted({m.semester for m in marks_qs})
    sem_labels, sem_sgpas, sem_avgs = [], [], []
    for sem in semesters:
        sem_labels.append(f'Sem {sem}')
        sem_sgpas.append(calculate_semester_gpa(student, sem))
        avg = marks_qs.filter(semester=sem).aggregate(a=Avg('percentage'))['a']
        sem_avgs.append(round(float(avg or 0), 2))

    recent_attendance = student.attendance_records.select_related('subject').order_by('-date')[:15]
    submissions = student.assignment_submissions.select_related('assignment__subject').order_by('-assignment__due_date')

    context = {
        'student': student,
        'cgpa': calculate_student_cgpa(student),
        'avg_pct': calculate_student_avg_percentage(student),
        'overall_att': calculate_student_attendance_pct(student),
        'marks': marks_qs,
        'semesters': semesters,
        'recent_attendance': recent_attendance,
        'submissions': submissions,
        'can_edit': request.user.is_admin_role or request.user.is_faculty_role,
        'charts_json': json.dumps({
            'history': {'labels': sem_labels, 'sgpa': sem_sgpas, 'avg': sem_avgs},
            'subjects': {
                'labels': [m.subject.code for m in marks_qs[:10]],
                'scores': [float(m.percentage) for m in marks_qs[:10]],
            },
        }),
    }
    return render(request, 'students/student_detail.html', context)


@faculty_or_admin_required
def student_edit(request, pk):
    student = get_object_or_404(Student, pk=pk)
    if not _can_view_student(request.user, student):
        raise PermissionDenied()
    form = StudentForm(request.POST or None, request.FILES or None, instance=student)
    if request.method == 'POST' and form.is_valid():
        student = form.save()
        log_activity(request, 'update', f"Updated student {student.full_name} ({student.register_number}).", 'Student')
        messages.success(request, f"Student '{student.full_name}' updated successfully.")
        return redirect('academics:student_detail', pk=student.pk)
    return render(request, 'students/student_form.html', {
        'form': form,
        'student': student,
        'title': f'Edit Student — {student.full_name}',
        'is_edit': True,
    })


@faculty_or_admin_required
def student_delete(request, pk):
    student = get_object_or_404(Student, pk=pk)
    if not _can_view_student(request.user, student):
        raise PermissionDenied()
    if request.method == 'POST':
        name = student.full_name
        reg = student.register_number
        user = student.user
        student.delete()
        user.delete()
        log_activity(request, 'delete', f"Deleted student {name} ({reg}).", 'Student')
        messages.success(request, f"Student '{name}' ({reg}) has been deleted.")
        return redirect('academics:student_list')
    return render(request, 'students/student_confirm_delete.html', {'student': student})


# ---------------------------------------------------------------------------
# Departments (Admin)
# ---------------------------------------------------------------------------

@admin_required
def department_list(request):
    depts = Department.objects.annotate(
        student_count=Count('students', distinct=True),
        faculty_count=Count('faculty_members', distinct=True),
        subject_count=Count('subjects', distinct=True),
    ).order_by('code')
    query = request.GET.get('q', '').strip()
    if query:
        depts = depts.filter(
            Q(department_id__icontains=query)
            | Q(code__icontains=query)
            | Q(name__icontains=query)
            | Q(hod_name__icontains=query)
        )
    paginator = Paginator(depts, 12)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'academics/department_list.html', {
        'departments': page_obj.object_list,
        'page_obj': page_obj,
        'query': query,
    })


@admin_required
def department_create(request):
    form = DepartmentForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        dept = form.save()
        log_activity(request, 'create', f"Created department {dept.code} - {dept.name}.", 'Department')
        messages.success(request, f"Department '{dept.name}' created.")
        return redirect('academics:department_list')
    return render(request, 'academics/department_form.html', {'form': form, 'title': 'Add Department'})


@admin_required
def department_edit(request, pk):
    dept = get_object_or_404(Department, pk=pk)
    form = DepartmentForm(request.POST or None, instance=dept)
    if request.method == 'POST' and form.is_valid():
        dept = form.save()
        log_activity(request, 'update', f"Updated department {dept.code}.", 'Department')
        messages.success(request, f"Department '{dept.name}' updated.")
        return redirect('academics:department_list')
    return render(request, 'academics/department_form.html', {'form': form, 'title': f'Edit Department — {dept.code}'})


@admin_required
@require_POST
def department_delete(request, pk):
    dept = get_object_or_404(Department, pk=pk)
    if dept.students.exists() or dept.faculty_members.exists():
        messages.error(request, f"Cannot delete {dept.code} while students or faculty are assigned to it.")
    else:
        code = dept.code
        dept.delete()
        log_activity(request, 'delete', f"Deleted department {code}.", 'Department')
        messages.success(request, f"Department {code} deleted.")
    return redirect('academics:department_list')


# ---------------------------------------------------------------------------
# Faculty Management (Admin)
# ---------------------------------------------------------------------------

@admin_required
def faculty_list(request):
    qs = Faculty.objects.select_related('department', 'user').annotate(
        subject_count=Count('subjects', distinct=True),
        advisee_count=Count('advisees', distinct=True),
    )
    query = request.GET.get('q', '').strip()
    dept_id = request.GET.get('department', '').strip()
    if query:
        qs = qs.filter(
            Q(employee_id__icontains=query)
            | Q(user__first_name__icontains=query)
            | Q(user__last_name__icontains=query)
            | Q(user__email__icontains=query)
        )
    if dept_id.isdigit():
        qs = qs.filter(department_id=int(dept_id))
    paginator = Paginator(qs.order_by('employee_id'), 12)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'academics/faculty_list.html', {
        'faculty_members': page_obj.object_list,
        'page_obj': page_obj,
        'departments': Department.objects.all(),
        'query': query,
        'selected_dept': dept_id,
    })


@admin_required
def faculty_detail(request, pk):
    """View full faculty profile, assigned subjects, and advisee students."""
    faculty = get_object_or_404(
        Faculty.objects.select_related('department', 'user'),
        pk=pk,
    )
    subjects = faculty.subjects.select_related('department').order_by('semester', 'code')
    advisees = faculty.advisees.select_related('department').order_by('register_number')
    assignments = faculty.assignments.select_related('subject').order_by('-due_date')[:10]
    return render(request, 'academics/faculty_detail.html', {
        'faculty': faculty,
        'subjects': subjects,
        'advisees': advisees,
        'assignments': assignments,
    })


@admin_required
def faculty_create(request):
    form = FacultyForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        faculty = form.save()
        log_activity(request, 'create', f"Added faculty {faculty.full_name} ({faculty.employee_id}).", 'Faculty')
        messages.success(request, f"Faculty '{faculty.full_name}' added. Username: {faculty.user.username}")
        return redirect('academics:faculty_list')
    return render(request, 'academics/faculty_form.html', {'form': form, 'title': 'Add Faculty Member'})


@admin_required
def faculty_edit(request, pk):
    faculty = get_object_or_404(Faculty, pk=pk)
    form = FacultyForm(request.POST or None, request.FILES or None, instance=faculty)
    if request.method == 'POST' and form.is_valid():
        faculty = form.save()
        log_activity(request, 'update', f"Updated faculty {faculty.full_name}.", 'Faculty')
        messages.success(request, f"Faculty '{faculty.full_name}' updated.")
        return redirect('academics:faculty_list')
    return render(request, 'academics/faculty_form.html', {'form': form, 'title': f'Edit Faculty — {faculty.full_name}'})


@admin_required
@require_POST
def faculty_delete(request, pk):
    faculty = get_object_or_404(Faculty, pk=pk)
    name = faculty.full_name
    user = faculty.user
    faculty.delete()
    user.delete()
    log_activity(request, 'delete', f"Deleted faculty {name}.", 'Faculty')
    messages.success(request, f"Faculty '{name}' deleted.")
    return redirect('academics:faculty_list')


# ---------------------------------------------------------------------------
# Subjects Management
# ---------------------------------------------------------------------------

@faculty_or_admin_required
def subject_list(request):
    qs = _get_accessible_subjects(request.user)
    dept_id = request.GET.get('department', '').strip()
    year = request.GET.get('year', '').strip()
    semester = request.GET.get('semester', '').strip()
    query = request.GET.get('q', '').strip()
    if query:
        qs = qs.filter(Q(code__icontains=query) | Q(name__icontains=query))
    if dept_id.isdigit():
        qs = qs.filter(department_id=int(dept_id))
    if year.isdigit():
        qs = qs.filter(year=int(year))
    if semester.isdigit():
        qs = qs.filter(semester=int(semester))
    paginator = Paginator(qs.order_by('department__code', 'year', 'semester', 'code'), 15)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'academics/subject_list.html', {
        'subjects': page_obj.object_list,
        'page_obj': page_obj,
        'departments': Department.objects.all(),
        'years': range(1, 5),
        'semesters': range(1, 9),
        'query': query,
        'selected_dept': dept_id,
        'selected_year': year,
        'selected_sem': semester,
    })


@admin_required
def subject_create(request):
    form = SubjectForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        subj = form.save()
        log_activity(request, 'create', f"Created subject {subj.code} - {subj.name}.", 'Subject')
        messages.success(request, f"Subject '{subj.code}' created.")
        return redirect('academics:subject_list')
    return render(request, 'academics/subject_form.html', {'form': form, 'title': 'Add Subject'})


@admin_required
def subject_edit(request, pk):
    subj = get_object_or_404(Subject, pk=pk)
    form = SubjectForm(request.POST or None, instance=subj)
    if request.method == 'POST' and form.is_valid():
        subj = form.save()
        log_activity(request, 'update', f"Updated subject {subj.code}.", 'Subject')
        messages.success(request, f"Subject '{subj.code}' updated.")
        return redirect('academics:subject_list')
    return render(request, 'academics/subject_form.html', {'form': form, 'title': f'Edit Subject — {subj.code}'})


@admin_required
@require_POST
def subject_delete(request, pk):
    subj = get_object_or_404(Subject, pk=pk)
    code = subj.code
    subj.delete()
    log_activity(request, 'delete', f"Deleted subject {code}.", 'Subject')
    messages.success(request, f"Subject '{code}' deleted.")
    return redirect('academics:subject_list')


# ---------------------------------------------------------------------------
# Marks & Performance Management
# ---------------------------------------------------------------------------

@faculty_or_admin_required
def marks_list(request):
    allowed_students = _get_accessible_students(request.user)
    allowed_subjects = _get_accessible_subjects(request.user)
    qs = Marks.objects.filter(
        student__in=allowed_students
    ).select_related('student__department', 'subject')

    query = request.GET.get('q', '').strip()
    dept_id = request.GET.get('department', '').strip()
    subject_id = request.GET.get('subject', '').strip()
    semester = request.GET.get('semester', '').strip()
    grade = request.GET.get('grade', '').strip()

    if query:
        qs = qs.filter(
            Q(student__full_name__icontains=query)
            | Q(student__register_number__icontains=query)
            | Q(subject__code__icontains=query)
            | Q(subject__name__icontains=query)
        )
    if dept_id.isdigit():
        qs = qs.filter(student__department_id=int(dept_id))
    if subject_id.isdigit():
        qs = qs.filter(subject_id=int(subject_id))
    if semester.isdigit():
        qs = qs.filter(semester=int(semester))
    if grade:
        qs = qs.filter(grade=grade)

    paginator = Paginator(qs.order_by('-updated_at'), 20)
    page_obj = paginator.get_page(request.GET.get('page'))

    return render(request, 'academics/marks_list.html', {
        'page_obj': page_obj,
        'departments': Department.objects.all(),
        'subjects': allowed_subjects,
        'semesters': range(1, 9),
        'grades': ['O', 'A+', 'A', 'B+', 'B', 'C', 'F'],
        'query': query,
        'selected_dept': dept_id,
        'selected_subject': subject_id,
        'selected_sem': semester,
        'selected_grade': grade,
    })


@faculty_or_admin_required
def marks_create(request):
    allowed_students = _get_accessible_students(request.user)
    allowed_subjects = _get_accessible_subjects(request.user)
    initial = {}
    if request.GET.get('student'):
        initial['student'] = request.GET.get('student')
    if request.GET.get('subject'):
        initial['subject'] = request.GET.get('subject')
    form = MarksForm(
        request.POST or None,
        initial=initial,
        allowed_students=allowed_students,
        allowed_subjects=allowed_subjects,
    )
    if request.method == 'POST' and form.is_valid():
        marks = form.save(commit=False)
        marks.updated_by = request.user
        # Auto-fill attendance percentage from records if user left it 0
        if marks.attendance_percentage == 0:
            computed = calculate_student_attendance_pct(marks.student, marks.subject)
            if computed > 0:
                marks.attendance_percentage = Decimal(str(computed))
        marks.save()
        log_activity(request, 'grade', f"Recorded marks for {marks.student.register_number} in {marks.subject.code} ({marks.grade}).", 'Marks')
        messages.success(request, f"Marks saved for {marks.student.full_name} — Grade {marks.grade} ({marks.percentage}%).")
        return redirect('academics:marks_list')
    return render(request, 'academics/marks_form.html', {'form': form, 'title': 'Add / Record Student Marks'})


@faculty_or_admin_required
def marks_edit(request, pk):
    marks = get_object_or_404(Marks, pk=pk)
    if not _can_view_student(request.user, marks.student):
        raise PermissionDenied()
    form = MarksForm(
        request.POST or None,
        instance=marks,
        allowed_students=_get_accessible_students(request.user),
        allowed_subjects=_get_accessible_subjects(request.user),
    )
    if request.method == 'POST' and form.is_valid():
        updated = form.save(commit=False)
        updated.updated_by = request.user
        updated.save()
        log_activity(request, 'grade', f"Updated marks for {updated.student.register_number} in {updated.subject.code} ({updated.grade}).", 'Marks')
        messages.success(request, f"Marks updated — Total: {updated.total_marks}, Grade: {updated.grade}.")
        return redirect('academics:marks_list')
    return render(request, 'academics/marks_form.html', {
        'form': form,
        'marks': marks,
        'title': f'Edit Marks — {marks.student.full_name} ({marks.subject.code})',
    })


@faculty_or_admin_required
@require_POST
def marks_delete(request, pk):
    marks = get_object_or_404(Marks, pk=pk)
    if not _can_view_student(request.user, marks.student):
        raise PermissionDenied()
    label = f"{marks.student.register_number} - {marks.subject.code}"
    marks.delete()
    log_activity(request, 'delete', f"Deleted marks record {label}.", 'Marks')
    messages.success(request, f"Marks record ({label}) deleted.")
    return redirect('academics:marks_list')


@login_required
def marklist_view(request):
    """Generate and view an official semester-wise marklist by Register Number."""
    user = request.user
    if user.is_student_role and hasattr(user, 'student_profile'):
        allowed_students = Student.objects.filter(pk=user.student_profile.pk).select_related('department')
        reg_no = user.student_profile.register_number
    else:
        allowed_students = _get_accessible_students(user).order_by('register_number')
        reg_no = request.GET.get('register_number', '').strip()

    semester = request.GET.get('semester', '').strip()
    selected_student = None
    marks_rows = []
    sgpa = 0.0
    cgpa = 0.0
    total_obtained = Decimal('0.00')
    total_max = 0
    overall_pct = 0.0
    available_semesters = []

    if reg_no:
        selected_student = allowed_students.filter(register_number__iexact=reg_no).first()
        if not selected_student and user.is_student_role:
            raise PermissionDenied('You can only view your own marklist.')
        if selected_student:
            qs = selected_student.marks.select_related('subject').order_by('semester', 'subject__code')
            available_semesters = sorted({m.semester for m in qs})
            if semester.isdigit():
                qs = qs.filter(semester=int(semester))
                sgpa = calculate_semester_gpa(selected_student, int(semester))
            marks_rows = list(qs)
            cgpa = calculate_student_cgpa(selected_student)
            total_obtained = sum((m.total_marks for m in marks_rows), Decimal('0.00'))
            total_max = sum(m.subject.max_total for m in marks_rows)
            overall_pct = round(float((total_obtained / Decimal(total_max)) * Decimal('100')), 2) if total_max else 0.0

    return render(request, 'academics/marklist.html', {
        'students': allowed_students,
        'selected_student': selected_student,
        'register_number': reg_no,
        'selected_sem': semester,
        'semesters': range(1, 9),
        'available_semesters': available_semesters,
        'marks_rows': marks_rows,
        'sgpa': sgpa,
        'cgpa': cgpa,
        'total_obtained': total_obtained,
        'total_max': total_max,
        'overall_pct': overall_pct,
    })


# ---------------------------------------------------------------------------
# Attendance Summary Management (Total Classes & Attended Classes)
# ---------------------------------------------------------------------------

@faculty_or_admin_required
def attendance_summary_list(request):
    allowed_students = _get_accessible_students(request.user)
    qs = AttendanceSummary.objects.filter(
        student__in=allowed_students
    ).select_related('student__department', 'department', 'subject', 'recorded_by')

    query = request.GET.get('q', '').strip()
    dept_id = request.GET.get('department', '').strip()
    year = request.GET.get('year', '').strip()
    semester = request.GET.get('semester', '').strip()

    if query:
        qs = qs.filter(
            Q(student__register_number__icontains=query)
            | Q(student__full_name__icontains=query)
            | Q(subject__code__icontains=query)
        )
    if dept_id.isdigit():
        qs = qs.filter(department_id=int(dept_id))
    if year.isdigit():
        qs = qs.filter(year=int(year))
    if semester.isdigit():
        qs = qs.filter(semester=int(semester))

    paginator = Paginator(qs.order_by('-updated_at'), 15)
    page_obj = paginator.get_page(request.GET.get('page'))

    return render(request, 'academics/attendance_summary_list.html', {
        'page_obj': page_obj,
        'departments': Department.objects.all(),
        'years': range(1, 5),
        'semesters': range(1, 9),
        'query': query,
        'selected_dept': dept_id,
        'selected_year': year,
        'selected_sem': semester,
    })


@faculty_or_admin_required
def attendance_summary_create(request):
    allowed_students = _get_accessible_students(request.user)
    allowed_subjects = _get_accessible_subjects(request.user)
    form = AttendanceSummaryForm(
        request.POST or None,
        allowed_students=allowed_students,
        allowed_subjects=allowed_subjects,
    )
    if request.method == 'POST' and form.is_valid():
        summary = form.save(commit=False)
        summary.recorded_by = request.user
        summary.save()
        log_activity(
            request,
            'attendance',
            f"Recorded attendance summary for {summary.student.register_number} ({summary.attended_classes}/{summary.total_classes} = {summary.attendance_percentage}%).",
            'AttendanceSummary',
        )
        messages.success(
            request,
            f"Attendance saved for {summary.student.full_name}: {summary.attended_classes}/{summary.total_classes} ({summary.attendance_percentage}%).",
        )
        return redirect('academics:attendance_summary_list')
    return render(request, 'academics/attendance_summary_form.html', {
        'form': form,
        'title': 'Add Attendance Entry (Total & Attended Classes)',
    })


@faculty_or_admin_required
def attendance_summary_edit(request, pk):
    summary = get_object_or_404(AttendanceSummary, pk=pk)
    if not _can_view_student(request.user, summary.student):
        raise PermissionDenied()
    form = AttendanceSummaryForm(
        request.POST or None,
        instance=summary,
        allowed_students=_get_accessible_students(request.user),
        allowed_subjects=_get_accessible_subjects(request.user),
    )
    if request.method == 'POST' and form.is_valid():
        updated = form.save(commit=False)
        updated.recorded_by = request.user
        updated.save()
        log_activity(
            request,
            'attendance',
            f"Updated attendance summary for {updated.student.register_number} ({updated.attendance_percentage}%).",
            'AttendanceSummary',
        )
        messages.success(
            request,
            f"Attendance updated: {updated.attended_classes}/{updated.total_classes} ({updated.attendance_percentage}%).",
        )
        return redirect('academics:attendance_summary_list')
    return render(request, 'academics/attendance_summary_form.html', {
        'form': form,
        'summary': summary,
        'title': f'Edit Attendance — {summary.student.register_number}',
    })


@faculty_or_admin_required
@require_POST
def attendance_summary_delete(request, pk):
    summary = get_object_or_404(AttendanceSummary, pk=pk)
    if not _can_view_student(request.user, summary.student):
        raise PermissionDenied()
    label = f"{summary.student.register_number} Sem {summary.semester}"
    summary.delete()
    log_activity(request, 'delete', f"Deleted attendance summary ({label}).", 'AttendanceSummary')
    messages.success(request, f"Attendance summary ({label}) deleted.")
    return redirect('academics:attendance_summary_list')


# ---------------------------------------------------------------------------
# Dynamic Form Helper APIs
# ---------------------------------------------------------------------------

@faculty_or_admin_required
def students_by_filter_api(request):
    qs = _get_accessible_students(request.user).filter(is_active=True)
    dept_id = request.GET.get('department', '').strip()
    year = request.GET.get('year', '').strip()
    semester = request.GET.get('semester', '').strip()
    if dept_id.isdigit():
        qs = qs.filter(department_id=int(dept_id))
    if year.isdigit():
        qs = qs.filter(year=int(year))
    if semester.isdigit():
        qs = qs.filter(semester=int(semester))
    data = [
        {
            'id': s.id,
            'label': f"{s.register_number} — {s.full_name} ({s.department.code} Y{s.year}/S{s.semester})",
            'department_id': s.department_id,
            'year': s.year,
            'semester': s.semester,
        }
        for s in qs.order_by('register_number')
    ]
    return JsonResponse({'students': data})


@faculty_or_admin_required
def subject_meta_api(request):
    subjects = _get_accessible_subjects(request.user)
    data = {
        str(s.id): {
            'max_internal': s.max_internal,
            'max_external': s.max_external,
            'max_assignment': s.max_assignment,
            'max_total': s.max_total,
            'semester': s.semester,
            'year': s.year,
            'department_id': s.department_id,
        }
        for s in subjects
    }
    return JsonResponse({'subjects': data})


# ---------------------------------------------------------------------------
# Attendance Management
# ---------------------------------------------------------------------------

@faculty_or_admin_required
def attendance_list(request):
    allowed_students = _get_accessible_students(request.user)
    allowed_subjects = _get_accessible_subjects(request.user)
    qs = Attendance.objects.filter(
        student__in=allowed_students
    ).select_related('student__department', 'subject', 'marked_by')

    subject_id = request.GET.get('subject', '').strip()
    status = request.GET.get('status', '').strip()
    date_str = request.GET.get('date', '').strip()
    query = request.GET.get('q', '').strip()

    if query:
        qs = qs.filter(Q(student__full_name__icontains=query) | Q(student__register_number__icontains=query))
    if subject_id.isdigit():
        qs = qs.filter(subject_id=int(subject_id))
    if status:
        qs = qs.filter(status=status)
    if date_str:
        qs = qs.filter(date=date_str)

    total = qs.count()
    present = qs.filter(status__in=['Present', 'Late', 'Excused']).count()
    pct = round((present / total * 100.0), 2) if total else 0.0

    paginator = Paginator(qs.order_by('-date', 'student__register_number'), 25)
    page_obj = paginator.get_page(request.GET.get('page'))

    return render(request, 'academics/attendance_list.html', {
        'page_obj': page_obj,
        'subjects': allowed_subjects,
        'statuses': Attendance.Status.choices,
        'selected_subject': subject_id,
        'selected_status': status,
        'selected_date': date_str,
        'query': query,
        'total_records': total,
        'attendance_pct': pct,
    })


@faculty_or_admin_required
def attendance_mark(request):
    allowed_subjects = _get_accessible_subjects(request.user)
    subject_id = request.POST.get('subject') or request.GET.get('subject')
    date_str = request.POST.get('date') or request.GET.get('date') or timezone.localdate().isoformat()

    selected_subject = None
    student_rows = []

    if subject_id and str(subject_id).isdigit():
        selected_subject = get_object_or_404(allowed_subjects, pk=int(subject_id))
        students = Student.objects.filter(
            department=selected_subject.department,
            semester=selected_subject.semester,
            is_active=True,
        ).order_by('register_number')
        if not students.exists():
            students = Student.objects.filter(
                department=selected_subject.department,
                is_active=True,
            ).order_by('register_number')

        existing_map = {
            a.student_id: a
            for a in Attendance.objects.filter(subject=selected_subject, date=date_str)
        }

        if request.method == 'POST' and 'save_attendance' in request.POST:
            count = 0
            for s in students:
                status_val = request.POST.get(f'status_{s.id}', Attendance.Status.PRESENT)
                if status_val not in dict(Attendance.Status.choices):
                    status_val = Attendance.Status.PRESENT
                remarks_val = request.POST.get(f'remarks_{s.id}', '').strip()[:200]
                Attendance.objects.update_or_create(
                    student=s,
                    subject=selected_subject,
                    date=date_str,
                    defaults={
                        'status': status_val,
                        'remarks': remarks_val,
                        'marked_by': request.user,
                    },
                )
                sync_attendance_to_marks(s, selected_subject)
                count += 1
            log_activity(request, 'attendance', f"Marked attendance for {count} students in {selected_subject.code} ({date_str}).", 'Attendance')
            messages.success(request, f"Attendance saved for {count} students in {selected_subject.code} on {date_str}.")
            return redirect(f"{reverse('academics:attendance_mark')}?subject={selected_subject.id}&date={date_str}")

        for s in students:
            rec = existing_map.get(s.id)
            student_rows.append({
                'student': s,
                'status': rec.status if rec else Attendance.Status.PRESENT,
                'remarks': rec.remarks if rec else '',
                'overall_pct': calculate_student_attendance_pct(s, selected_subject),
            })

    return render(request, 'academics/attendance_mark.html', {
        'subjects': allowed_subjects,
        'selected_subject': selected_subject,
        'selected_date': date_str,
        'student_rows': student_rows,
        'statuses': Attendance.Status.choices,
    })


# ---------------------------------------------------------------------------
# Assignments
# ---------------------------------------------------------------------------

@login_required
def assignment_list(request):
    if request.user.is_student_role and hasattr(request.user, 'student_profile'):
        student = request.user.student_profile
        assignments = Assignment.objects.filter(
            subject__department=student.department,
            subject__semester=student.semester,
        ).select_related('subject', 'faculty')
        sub_map = {s.assignment_id: s for s in AssignmentSubmission.objects.filter(student=student)}
        rows = [{'assignment': a, 'submission': sub_map.get(a.id)} for a in assignments]
        return render(request, 'academics/assignment_list.html', {
            'is_student': True,
            'rows': rows,
        })

    subjects = _get_accessible_subjects(request.user)
    assignments = Assignment.objects.filter(
        subject__in=subjects
    ).select_related('subject', 'faculty').annotate(
        submission_count=Count('submissions'),
        graded_count=Count('submissions', filter=Q(submissions__status='Graded')),
    )
    return render(request, 'academics/assignment_list.html', {
        'is_student': False,
        'assignments': assignments,
    })


@faculty_or_admin_required
def assignment_create(request):
    allowed_subjects = _get_accessible_subjects(request.user)
    form = AssignmentForm(request.POST or None, allowed_subjects=allowed_subjects)
    if request.method == 'POST' and form.is_valid():
        assignment = form.save(commit=False)
        if not assignment.faculty and hasattr(request.user, 'faculty_profile'):
            assignment.faculty = request.user.faculty_profile
        assignment.save()
        # Pre-create pending submission rows for department students in that semester
        students = Student.objects.filter(
            department=assignment.subject.department,
            semester=assignment.subject.semester,
            is_active=True,
        )
        for s in students:
            AssignmentSubmission.objects.get_or_create(assignment=assignment, student=s)
        log_activity(request, 'create', f"Created assignment '{assignment.title}' ({assignment.subject.code}).", 'Assignment')
        messages.success(request, f"Assignment '{assignment.title}' created for {students.count()} students.")
        return redirect('academics:assignment_list')
    return render(request, 'academics/assignment_form.html', {'form': form, 'title': 'Create Assignment'})


@faculty_or_admin_required
def assignment_grade(request, pk):
    assignment = get_object_or_404(Assignment.objects.select_related('subject'), pk=pk)
    if request.user.is_faculty_role and hasattr(request.user, 'faculty_profile'):
        if not get_faculty_subjects(request.user.faculty_profile).filter(pk=assignment.subject_id).exists():
            raise PermissionDenied()

    # Ensure every relevant student has a submission entry
    students = Student.objects.filter(
        department=assignment.subject.department,
        semester=assignment.subject.semester,
        is_active=True,
    )
    for s in students:
        AssignmentSubmission.objects.get_or_create(assignment=assignment, student=s)

    submissions = assignment.submissions.select_related('student').order_by('student__register_number')

    if request.method == 'POST':
        updated = 0
        for sub in submissions:
            raw_marks = request.POST.get(f'marks_{sub.id}', '').strip()
            status_val = request.POST.get(f'status_{sub.id}', sub.status)
            feedback_val = request.POST.get(f'feedback_{sub.id}', '').strip()
            if raw_marks != '':
                try:
                    val = Decimal(raw_marks)
                    if Decimal('0') <= val <= Decimal(assignment.max_marks):
                        sub.marks_obtained = val
                        sub.status = AssignmentSubmission.Status.GRADED
                        sub.graded_at = timezone.now()
                except InvalidOperation:
                    pass
            elif status_val in dict(AssignmentSubmission.Status.choices):
                sub.status = status_val
            sub.feedback = feedback_val
            sub.save()
            updated += 1
        log_activity(request, 'grade', f"Graded {updated} submissions for '{assignment.title}'.", 'Assignment')
        messages.success(request, f"Saved grades for '{assignment.title}'.")
        return redirect('academics:assignment_grade', pk=assignment.pk)

    return render(request, 'academics/assignment_grade.html', {
        'assignment': assignment,
        'submissions': submissions,
        'statuses': AssignmentSubmission.Status.choices,
    })


# ---------------------------------------------------------------------------
# Advanced Analytics
# ---------------------------------------------------------------------------

@faculty_or_admin_required
def analytics_view(request):
    dept_id = request.GET.get('department', '').strip()
    semester = request.GET.get('semester', '').strip()

    dept_val = int(dept_id) if dept_id.isdigit() else None
    sem_val = int(semester) if semester.isdigit() else None

    payload = build_analytics_payload(department_id=dept_val, semester=sem_val)

    return render(request, 'academics/analytics.html', {
        'analytics': payload,
        'departments': Department.objects.all(),
        'semesters': range(1, 9),
        'selected_dept': dept_id,
        'selected_sem': semester,
        'charts_json': json.dumps(payload['charts']),
    })


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------

@login_required
def notification_list(request):
    notifications = get_user_notifications(request.user)
    return render(request, 'academics/notification_list.html', {
        'notifications': notifications,
        'can_send': request.user.is_admin_role or request.user.is_faculty_role,
    })


@faculty_or_admin_required
def notification_create(request):
    form = NotificationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        notif = form.save(commit=False)
        notif.created_by = request.user
        notif.save()
        log_activity(request, 'create', f"Sent notification '{notif.title}'.", 'Notification')
        messages.success(request, 'Notification sent successfully.')
        return redirect('academics:notification_list')
    return render(request, 'academics/notification_form.html', {'form': form})


@login_required
@require_POST
def notification_mark_read(request, pk):
    notif = get_object_or_404(Notification, pk=pk)
    if notif.recipient_id == request.user.id:
        notif.is_read = True
        notif.save(update_fields=['is_read'])
    else:
        NotificationRead.objects.get_or_create(notification=notif, user=request.user)
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'status': 'ok'})
    return redirect('academics:notification_list')


@login_required
@require_POST
def notification_mark_all_read(request):
    items = get_user_notifications(request.user)
    for n in items:
        if n.recipient_id == request.user.id:
            if not n.is_read:
                n.is_read = True
                n.save(update_fields=['is_read'])
        else:
            NotificationRead.objects.get_or_create(notification=n, user=request.user)
    messages.success(request, 'All notifications marked as read.')
    return redirect('academics:notification_list')


# ---------------------------------------------------------------------------
# Global Search (Page + Live JSON API)
# ---------------------------------------------------------------------------

@login_required
def search_view(request):
    query = request.GET.get('q', '').strip()
    students, faculty_list_res, subjects, departments = [], [], [], []

    if query:
        if request.user.is_admin_role or request.user.is_faculty_role:
            students = _get_accessible_students(request.user).filter(
                Q(full_name__icontains=query)
                | Q(register_number__icontains=query)
                | Q(email__icontains=query)
            )[:20]
            subjects = _get_accessible_subjects(request.user).filter(
                Q(code__icontains=query) | Q(name__icontains=query)
            )[:20]
            departments = Department.objects.filter(
                Q(code__icontains=query) | Q(name__icontains=query)
            )[:10]
            if request.user.is_admin_role:
                faculty_list_res = Faculty.objects.filter(
                    Q(employee_id__icontains=query)
                    | Q(user__first_name__icontains=query)
                    | Q(user__last_name__icontains=query)
                ).select_related('department', 'user')[:20]
        elif request.user.is_student_role and hasattr(request.user, 'student_profile'):
            s = request.user.student_profile
            subjects = Subject.objects.filter(
                department=s.department
            ).filter(Q(code__icontains=query) | Q(name__icontains=query))[:20]

    return render(request, 'academics/search_results.html', {
        'query': query,
        'students': students,
        'faculty_list': faculty_list_res,
        'subjects': subjects,
        'departments': departments,
    })


@login_required
def search_api(request):
    query = request.GET.get('q', '').strip()
    results = []
    if len(query) >= 2:
        if request.user.is_admin_role or request.user.is_faculty_role:
            for s in _get_accessible_students(request.user).filter(
                Q(full_name__icontains=query) | Q(register_number__icontains=query)
            )[:5]:
                results.append({
                    'type': 'Student',
                    'title': s.full_name,
                    'subtitle': f'{s.register_number} • {s.department.code}',
                    'url': reverse('academics:student_detail', args=[s.pk]),
                    'icon': 'fa-user-graduate',
                })
            for subj in _get_accessible_subjects(request.user).filter(
                Q(code__icontains=query) | Q(name__icontains=query)
            )[:4]:
                results.append({
                    'type': 'Subject',
                    'title': f'{subj.code} — {subj.name}',
                    'subtitle': f'Sem {subj.semester} • {subj.department.code}',
                    'url': f"{reverse('academics:subject_list')}?q={subj.code}",
                    'icon': 'fa-book-open',
                })
        elif request.user.is_student_role and hasattr(request.user, 'student_profile'):
            s = request.user.student_profile
            for subj in Subject.objects.filter(department=s.department).filter(
                Q(code__icontains=query) | Q(name__icontains=query)
            )[:5]:
                results.append({
                    'type': 'Subject',
                    'title': f'{subj.code} — {subj.name}',
                    'subtitle': f'Sem {subj.semester}',
                    'url': reverse('academics:student_dashboard'),
                    'icon': 'fa-book-open',
                })
    return JsonResponse({'results': results})


# ---------------------------------------------------------------------------
# Exports (PDF & Excel)
# ---------------------------------------------------------------------------

@login_required
def export_student_pdf(request, pk):
    student = get_object_or_404(Student.objects.select_related('department', 'advisor'), pk=pk)
    if not _can_view_student(request.user, student):
        raise PermissionDenied()
    log_activity(request, 'export', f"Exported PDF report for {student.register_number}.", 'Student')
    return generate_student_pdf(student)


@faculty_or_admin_required
def export_analytics_pdf(request):
    dept_id = request.GET.get('department', '').strip()
    semester = request.GET.get('semester', '').strip()
    dept_val = int(dept_id) if dept_id.isdigit() else None
    sem_val = int(semester) if semester.isdigit() else None
    log_activity(request, 'export', 'Exported academic analytics PDF report.', 'Analytics')
    return generate_analytics_pdf(department_id=dept_val, semester=sem_val)


@faculty_or_admin_required
def export_students_excel(request):
    qs = _get_accessible_students(request.user)
    dept_id = request.GET.get('department', '').strip()
    year = request.GET.get('year', '').strip()
    if dept_id.isdigit():
        qs = qs.filter(department_id=int(dept_id))
    if year.isdigit():
        qs = qs.filter(year=int(year))
    log_activity(request, 'export', 'Exported students directory to Excel.', 'Student')
    return generate_students_excel(qs.order_by('register_number'))


@faculty_or_admin_required
def export_marks_excel(request):
    qs = Marks.objects.filter(
        student__in=_get_accessible_students(request.user)
    ).select_related('student__department', 'subject').order_by('student__register_number', 'semester', 'subject__code')
    dept_id = request.GET.get('department', '').strip()
    semester = request.GET.get('semester', '').strip()
    if dept_id.isdigit():
        qs = qs.filter(student__department_id=int(dept_id))
    if semester.isdigit():
        qs = qs.filter(semester=int(semester))
    log_activity(request, 'export', 'Exported marks report to Excel.', 'Marks')
    return generate_marks_excel(qs)
