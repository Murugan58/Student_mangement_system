"""Academic calculation helpers, analytics builders, and RBAC query scopes."""
from collections import defaultdict
from decimal import Decimal

from django.db.models import Avg, Count, Q

from accounts.models import ActivityLog
from .models import Attendance, AttendanceSummary, Department, Marks, Notification, NotificationRead, Student, Subject


def log_activity(request, action, description, target_model=''):
    """Safely record an audit log entry."""
    xff = request.META.get('HTTP_X_FORWARDED_FOR')
    ip = xff.split(',')[0].strip() if xff else request.META.get('REMOTE_ADDR')
    ActivityLog.objects.create(
        user=request.user if request.user.is_authenticated else None,
        action=action,
        description=description[:255],
        target_model=target_model,
        ip_address=ip,
    )


def calculate_student_cgpa(student):
    """Credit-weighted CGPA across all graded marks records."""
    marks_qs = student.marks.select_related('subject')
    total_weighted = Decimal('0')
    total_credits = 0
    for m in marks_qs:
        credits = m.subject.credits or 1
        total_weighted += m.grade_point * Decimal(credits)
        total_credits += credits
    if total_credits == 0:
        return 0.0
    return round(float(total_weighted / Decimal(total_credits)), 2)


def calculate_semester_gpa(student, semester):
    """Credit-weighted SGPA for a specific semester."""
    marks_qs = student.marks.filter(semester=semester).select_related('subject')
    total_weighted = Decimal('0')
    total_credits = 0
    for m in marks_qs:
        credits = m.subject.credits or 1
        total_weighted += m.grade_point * Decimal(credits)
        total_credits += credits
    if total_credits == 0:
        return 0.0
    return round(float(total_weighted / Decimal(total_credits)), 2)


def calculate_student_avg_percentage(student):
    agg = student.marks.aggregate(avg=Avg('percentage'))
    return round(float(agg['avg']), 2) if agg['avg'] is not None else 0.0


def calculate_student_attendance_pct(student, subject=None):
    # Check manual AttendanceSummary first if subject or overall summary exists
    sum_qs = student.attendance_summaries.all()
    if subject is not None:
        sum_qs = sum_qs.filter(subject=subject)
    if sum_qs.exists():
        total_c = sum(s.total_classes for s in sum_qs)
        attended_c = sum(s.attended_classes for s in sum_qs)
        if total_c > 0:
            return round((attended_c / total_c) * 100.0, 2)

    qs = student.attendance_records.all()
    if subject is not None:
        qs = qs.filter(subject=subject)
    total = qs.count()
    if total == 0:
        # Fall back to stored marks attendance_percentage if no daily records exist
        m_qs = student.marks.all()
        if subject is not None:
            m_qs = m_qs.filter(subject=subject)
        avg = m_qs.aggregate(avg=Avg('attendance_percentage'))['avg']
        return round(float(avg), 2) if avg is not None else 0.0
    present = qs.filter(status__in=[Attendance.Status.PRESENT, Attendance.Status.LATE, Attendance.Status.EXCUSED]).count()
    return round((present / total) * 100.0, 2)


def sync_attendance_to_marks(student, subject):
    """Keep Marks.attendance_percentage synced with Attendance records."""
    pct = calculate_student_attendance_pct(student, subject)
    Marks.objects.filter(student=student, subject=subject).update(
        attendance_percentage=Decimal(str(pct))
    )


def get_faculty_students(faculty):
    """Return students assigned to a faculty member (advisees, department, or taught subjects)."""
    subject_depts = faculty.subjects.values_list('department_id', flat=True)
    return Student.objects.filter(
        Q(advisor=faculty)
        | Q(department=faculty.department)
        | Q(department_id__in=subject_depts)
    ).select_related('department', 'user').distinct()


def get_faculty_subjects(faculty):
    return Subject.objects.filter(
        Q(faculty=faculty) | Q(department=faculty.department)
    ).select_related('department', 'faculty').distinct()


def get_user_notifications(user, limit=None):
    """Fetch notifications visible to a user with computed `read_by_user` attribute."""
    qs = Notification.objects.filter(
        Q(recipient=user)
        | (Q(recipient__isnull=True) & (Q(target_role='all') | Q(target_role=user.role)))
    ).select_related('created_by').order_by('-created_at')

    if user.is_superuser:
        qs = Notification.objects.all().select_related('created_by').order_by('-created_at')

    if limit:
        items = list(qs[:limit])
    else:
        items = list(qs)

    read_ids = set(
        NotificationRead.objects.filter(
            user=user,
            notification_id__in=[n.id for n in items],
        ).values_list('notification_id', flat=True)
    )
    for n in items:
        if n.recipient_id == user.id:
            n.read_by_user = n.is_read
        else:
            n.read_by_user = n.id in read_ids
    return items


def get_unread_notification_count(user):
    items = get_user_notifications(user)
    return sum(1 for n in items if not n.read_by_user)


def get_student_rankings(students_qs=None):
    """Compute academic summary metrics for each student and sort by CGPA desc."""
    if students_qs is None:
        students_qs = Student.objects.filter(is_active=True).select_related('department')
    students = list(students_qs)
    marks_by_student = defaultdict(list)
    for m in Marks.objects.filter(student__in=students).select_related('subject'):
        marks_by_student[m.student_id].append(m)

    att_stats = {}
    for row in Attendance.objects.filter(student__in=students).values('student_id').annotate(
        total=Count('id'),
        present=Count('id', filter=Q(status__in=['Present', 'Late', 'Excused'])),
    ):
        pct = round((row['present'] / row['total']) * 100.0, 2) if row['total'] else 0.0
        att_stats[row['student_id']] = pct

    rows = []
    for s in students:
        s_marks = marks_by_student.get(s.id, [])
        total_credits = sum(m.subject.credits for m in s_marks)
        weighted_gp = sum(float(m.grade_point) * m.subject.credits for m in s_marks)
        cgpa = round(weighted_gp / total_credits, 2) if total_credits else 0.0
        avg_pct = round(sum(float(m.percentage) for m in s_marks) / len(s_marks), 2) if s_marks else 0.0
        failed_count = sum(1 for m in s_marks if not m.is_pass)
        att_pct = att_stats.get(s.id)
        if att_pct is None and s_marks:
            att_pct = round(sum(float(m.attendance_percentage) for m in s_marks) / len(s_marks), 2)
        att_pct = att_pct or 0.0

        rows.append({
            'student': s,
            'cgpa': cgpa,
            'avg_percentage': avg_pct,
            'attendance_pct': att_pct,
            'subjects_count': len(s_marks),
            'failed_count': failed_count,
            'needs_support': (avg_pct < 55 and len(s_marks) > 0) or (att_pct < 75 and (att_pct > 0 or len(s_marks) > 0)) or failed_count > 0,
        })

    rows.sort(key=lambda r: (r['cgpa'], r['avg_percentage']), reverse=True)
    return rows


def build_analytics_payload(department_id=None, semester=None):
    """Build Chart.js-ready analytics dictionaries for dashboards and analytics page."""
    marks_qs = Marks.objects.select_related('student__department', 'subject')
    att_qs = Attendance.objects.select_related('student__department', 'subject')
    students_qs = Student.objects.filter(is_active=True).select_related('department')

    if department_id:
        marks_qs = marks_qs.filter(student__department_id=department_id)
        att_qs = att_qs.filter(student__department_id=department_id)
        students_qs = students_qs.filter(department_id=department_id)
    if semester:
        marks_qs = marks_qs.filter(semester=semester)
        att_qs = att_qs.filter(subject__semester=semester)

    # 1. Semester comparison (average percentage & pass rate)
    sem_labels, sem_avgs, sem_pass = [], [], []
    for row in marks_qs.values('semester').annotate(
        avg_pct=Avg('percentage'),
        total=Count('id'),
        passed=Count('id', filter=Q(is_pass=True)),
    ).order_by('semester'):
        sem_labels.append(f"Sem {row['semester']}")
        sem_avgs.append(round(float(row['avg_pct'] or 0), 2))
        pass_rate = (row['passed'] / row['total'] * 100.0) if row['total'] else 0.0
        sem_pass.append(round(pass_rate, 2))

    # 2. Department comparison
    dept_labels, dept_avgs, dept_counts, dept_att = [], [], [], []
    for dept in Department.objects.all().order_by('code'):
        d_marks = Marks.objects.filter(student__department=dept)
        if semester:
            d_marks = d_marks.filter(semester=semester)
        d_avg = d_marks.aggregate(a=Avg('percentage'))['a']
        d_att_qs = Attendance.objects.filter(student__department=dept)
        if semester:
            d_att_qs = d_att_qs.filter(subject__semester=semester)
        t = d_att_qs.count()
        p = d_att_qs.filter(status__in=['Present', 'Late', 'Excused']).count()
        dept_labels.append(dept.code)
        dept_avgs.append(round(float(d_avg or 0), 2))
        dept_counts.append(dept.students.filter(is_active=True).count())
        dept_att.append(round((p / t * 100.0), 2) if t else 0.0)

    # 3. Subject-wise analysis (top 10 subjects by code)
    subj_labels, subj_avgs, subj_pass = [], [], []
    for row in marks_qs.values('subject__code', 'subject__name').annotate(
        avg_pct=Avg('percentage'),
        total=Count('id'),
        passed=Count('id', filter=Q(is_pass=True)),
    ).order_by('subject__code')[:12]:
        subj_labels.append(row['subject__code'])
        subj_avgs.append(round(float(row['avg_pct'] or 0), 2))
        subj_pass.append(round((row['passed'] / row['total'] * 100.0), 2) if row['total'] else 0.0)

    # 4. Grade distribution
    grade_order = ['O', 'A+', 'A', 'B+', 'B', 'C', 'F']
    grade_counts_map = {g: 0 for g in grade_order}
    for row in marks_qs.values('grade').annotate(c=Count('id')):
        if row['grade'] in grade_counts_map:
            grade_counts_map[row['grade']] = row['c']
    grade_counts = [grade_counts_map[g] for g in grade_order]

    # 5. Attendance breakdown
    att_status_map = {'Present': 0, 'Absent': 0, 'Late': 0, 'Excused': 0}
    for row in att_qs.values('status').annotate(c=Count('id')):
        att_status_map[row['status']] = row['c']

    # 6. Rankings
    rankings = get_student_rankings(students_qs)
    top_students = rankings[:10]
    support_students = [r for r in rankings if r['needs_support']]
    support_students.sort(key=lambda r: (r['avg_percentage'], r['attendance_pct']))

    overall_avg = marks_qs.aggregate(a=Avg('percentage'))['a']
    overall_avg = round(float(overall_avg), 2) if overall_avg is not None else 0.0
    total_att = att_qs.count()
    present_att = att_qs.filter(status__in=['Present', 'Late', 'Excused']).count()
    overall_att = round((present_att / total_att) * 100.0, 2) if total_att else 0.0
    total_marks_cnt = marks_qs.count()
    pass_cnt = marks_qs.filter(is_pass=True).count()
    overall_pass_rate = round((pass_cnt / total_marks_cnt) * 100.0, 2) if total_marks_cnt else 0.0

    return {
        'overall_avg': overall_avg,
        'overall_att': overall_att,
        'overall_pass_rate': overall_pass_rate,
        'top_students': top_students,
        'support_students': support_students,
        'charts': {
            'semester': {'labels': sem_labels, 'avg': sem_avgs, 'pass_rate': sem_pass},
            'department': {'labels': dept_labels, 'avg': dept_avgs, 'students': dept_counts, 'attendance': dept_att},
            'subject': {'labels': subj_labels, 'avg': subj_avgs, 'pass_rate': subj_pass},
            'grades': {'labels': grade_order, 'counts': grade_counts},
            'attendance': {
                'labels': list(att_status_map.keys()),
                'counts': list(att_status_map.values()),
            },
        },
    }
