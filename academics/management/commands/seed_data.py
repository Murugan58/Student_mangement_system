"""Populate the Student Management System with rich, realistic sample data."""
import datetime
import random
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import ActivityLog, User
from academics.models import (
    Assignment,
    AssignmentSubmission,
    Attendance,
    Department,
    Faculty,
    Marks,
    Notification,
    Student,
    Subject,
)
from academics.services import sync_attendance_to_marks


class Command(BaseCommand):
    help = 'Seed the database with realistic sample departments, users, students, marks, attendance, and notifications.'

    @transaction.atomic
    def handle(self, *args, **options):
        rng = random.Random(42)
        today = timezone.localdate()

        self.stdout.write('Seeding EduPulse SMS database...')

        # 1. Admin Account
        admin_user, created = User.objects.get_or_create(
            username='admin',
            defaults={
                'email': 'admin@edupulse.edu',
                'first_name': 'System',
                'last_name': 'Administrator',
                'role': User.Role.ADMIN,
                'phone': '+91 98400 10001',
                'is_staff': True,
                'is_superuser': True,
            },
        )
        if created:
            admin_user.set_password('Admin@123')
            admin_user.save()

        # 2. Departments
        dept_specs = [
            ('CSE', 'Computer Science & Engineering', 'Dr. Kavitha Sundaram', 'Software engineering, AI, databases, and distributed systems.'),
            ('ECE', 'Electronics & Communication', 'Dr. Ramesh Babu', 'Embedded systems, VLSI, signal processing, and networking.'),
            ('IT', 'Information Technology', 'Dr. Priya Nair', 'Web technologies, cloud infrastructure, and cybersecurity.'),
            ('MECH', 'Mechanical Engineering', 'Dr. Suresh Menon', 'Thermodynamics, robotics, CAD/CAM, and manufacturing.'),
        ]
        departments = {}
        for code, name, hod, desc in dept_specs:
            dept, _ = Department.objects.get_or_create(
                code=code,
                defaults={'name': name, 'hod_name': hod, 'description': desc},
            )
            departments[code] = dept

        # 3. Faculty Members
        faculty_specs = [
            ('faculty1', 'FAC001', 'CSE', 'Kavitha', 'Sundaram', 'Professor & HOD', 'Ph.D. Computer Science'),
            ('faculty2', 'FAC002', 'CSE', 'Arjun', 'Prakash', 'Associate Professor', 'M.Tech AI & Data Science'),
            ('faculty3', 'FAC003', 'ECE', 'Ramesh', 'Babu', 'Professor & HOD', 'Ph.D. Electronics'),
            ('faculty4', 'FAC004', 'IT', 'Priya', 'Nair', 'Professor & HOD', 'Ph.D. Information Systems'),
            ('faculty5', 'FAC005', 'MECH', 'Suresh', 'Menon', 'Professor & HOD', 'Ph.D. Robotics'),
            ('faculty6', 'FAC006', 'IT', 'Deepak', 'Sharma', 'Assistant Professor', 'M.Tech Cloud Computing'),
        ]
        faculties = {}
        for uname, emp_id, dept_code, fname, lname, desig, qual in faculty_specs:
            u, u_created = User.objects.get_or_create(
                username=uname,
                defaults={
                    'email': f'{uname}@edupulse.edu',
                    'first_name': fname,
                    'last_name': lname,
                    'role': User.Role.FACULTY,
                    'phone': f'+91 98401 {rng.randint(10000, 99999)}',
                },
            )
            if u_created:
                u.set_password('Faculty@123')
                u.save()
            fac, _ = Faculty.objects.get_or_create(
                employee_id=emp_id,
                defaults={
                    'user': u,
                    'department': departments[dept_code],
                    'designation': desig,
                    'qualification': qual,
                    'phone': u.phone,
                    'joining_date': datetime.date(2020, rng.randint(1, 12), rng.randint(1, 20)),
                },
            )
            faculties[emp_id] = fac

        # 4. Subjects across semesters (1..6) for each dept
        subject_specs = [
            # CSE
            ('CS301', 'Data Structures & Algorithms', 'CSE', 3, 4, 'FAC001'),
            ('CS302', 'Database Management Systems', 'CSE', 3, 4, 'FAC002'),
            ('CS401', 'Operating Systems', 'CSE', 4, 4, 'FAC001'),
            ('CS402', 'Computer Networks', 'CSE', 4, 3, 'FAC002'),
            ('CS501', 'Machine Learning', 'CSE', 5, 4, 'FAC002'),
            ('CS502', 'Web Engineering with Django', 'CSE', 5, 3, 'FAC001'),
            # ECE
            ('EC301', 'Digital Signal Processing', 'ECE', 3, 4, 'FAC003'),
            ('EC302', 'Microprocessors & Controllers', 'ECE', 3, 4, 'FAC003'),
            ('EC401', 'VLSI Design Fundamentals', 'ECE', 4, 3, 'FAC003'),
            ('EC402', 'Communication Systems', 'ECE', 4, 4, 'FAC003'),
            # IT
            ('IT301', 'Object Oriented Programming', 'IT', 3, 4, 'FAC004'),
            ('IT302', 'Cloud Computing Essentials', 'IT', 3, 3, 'FAC006'),
            ('IT501', 'Cybersecurity & Cryptography', 'IT', 5, 4, 'FAC004'),
            ('IT502', 'Full Stack Development', 'IT', 5, 4, 'FAC006'),
            # MECH
            ('ME301', 'Engineering Thermodynamics', 'MECH', 3, 4, 'FAC005'),
            ('ME302', 'CAD/CAM & Automation', 'MECH', 3, 4, 'FAC005'),
        ]
        subjects = {}
        for code, name, dept_code, sem, credits, fac_id in subject_specs:
            subj, _ = Subject.objects.get_or_create(
                code=code,
                defaults={
                    'name': name,
                    'department': departments[dept_code],
                    'semester': sem,
                    'credits': credits,
                    'faculty': faculties[fac_id],
                },
            )
            subjects[code] = subj

        # 5. Students (24 realistic students)
        student_specs = [
            # (username, reg, name, dept, year, sem, advisor, tier)
            ('student1', '2024CSE001', 'Aarav Krishnan', 'CSE', 3, 5, 'FAC001', 'top'),
            ('student2', '2024CSE002', 'Ananya Iyer', 'CSE', 3, 5, 'FAC001', 'top'),
            ('student3', '2024CSE003', 'Vikram Patel', 'CSE', 3, 5, 'FAC002', 'good'),
            ('student4', '2024CSE004', 'Sneha Reddy', 'CSE', 3, 5, 'FAC002', 'good'),
            ('student5', '2024CSE005', 'Rohan Verma', 'CSE', 2, 4, 'FAC001', 'avg'),
            ('student6', '2024CSE006', 'Meera Joshi', 'CSE', 2, 4, 'FAC002', 'top'),
            ('student7', '2024CSE007', 'Karthik Raja', 'CSE', 2, 3, 'FAC001', 'risk'),
            ('student8', '2024CSE008', 'Divya Bharathi', 'CSE', 2, 3, 'FAC002', 'good'),

            ('student9', '2024ECE001', 'Siddharth Rao', 'ECE', 2, 4, 'FAC003', 'top'),
            ('student10', '2024ECE002', 'Lakshmi Narayanan', 'ECE', 2, 4, 'FAC003', 'good'),
            ('student11', '2024ECE003', 'Nikhil Gupta', 'ECE', 2, 3, 'FAC003', 'avg'),
            ('student12', '2024ECE004', 'Pooja Deshmukh', 'ECE', 2, 3, 'FAC003', 'top'),
            ('student13', '2024ECE005', 'Harish Kumar', 'ECE', 2, 3, 'FAC003', 'risk'),

            ('student14', '2024IT001', 'Nandini Menon', 'IT', 3, 5, 'FAC004', 'top'),
            ('student15', '2024IT002', 'Aditya Singh', 'IT', 3, 5, 'FAC006', 'good'),
            ('student16', '2024IT003', 'Ishita Banerjee', 'IT', 3, 5, 'FAC004', 'top'),
            ('student17', '2024IT004', 'Pranav Kulkarni', 'IT', 2, 3, 'FAC006', 'avg'),
            ('student18', '2024IT005', 'Shreya Kapoor', 'IT', 2, 3, 'FAC004', 'good'),
            ('student19', '2024IT006', 'Varun Malhotra', 'IT', 3, 5, 'FAC006', 'risk'),

            ('student20', '2024MECH001', 'Gaurav Chatterjee', 'MECH', 2, 3, 'FAC005', 'good'),
            ('student21', '2024MECH002', 'Kavya Subramanian', 'MECH', 2, 3, 'FAC005', 'top'),
            ('student22', '2024MECH003', 'Manoj Tiwari', 'MECH', 2, 3, 'FAC005', 'avg'),
            ('student23', '2024MECH004', 'Ritu Aggarwal', 'MECH', 2, 3, 'FAC005', 'good'),
            ('student24', '2024MECH005', 'Sanjay Yadav', 'MECH', 2, 3, 'FAC005', 'risk'),
        ]

        tier_ranges = {
            'top': ((25, 30), (42, 50), (17, 20), 0.94),
            'good': ((20, 26), (34, 43), (14, 18), 0.87),
            'avg': ((15, 22), (24, 34), (11, 16), 0.78),
            'risk': ((8, 15), (12, 23), (6, 12), 0.60),
        }

        students = []
        for idx, (uname, reg, full_name, dept_code, year, sem, adv_id, tier) in enumerate(student_specs, start=1):
            parts = full_name.split(' ', 1)
            u, u_created = User.objects.get_or_create(
                username=uname,
                defaults={
                    'email': f'{uname}@edupulse.edu',
                    'first_name': parts[0],
                    'last_name': parts[1] if len(parts) > 1 else '',
                    'role': User.Role.STUDENT,
                    'phone': f'+91 98765 {10000 + idx}',
                },
            )
            if u_created:
                u.set_password('Student@123')
                u.save()
            student, _ = Student.objects.get_or_create(
                register_number=reg,
                defaults={
                    'user': u,
                    'full_name': full_name,
                    'email': f'{uname}@edupulse.edu',
                    'phone': u.phone,
                    'department': departments[dept_code],
                    'year': year,
                    'semester': sem,
                    'advisor': faculties[adv_id],
                    'gender': 'Female' if parts[0] in ('Ananya', 'Sneha', 'Meera', 'Divya', 'Lakshmi', 'Pooja', 'Nandini', 'Ishita', 'Shreya', 'Kavya', 'Ritu') else 'Male',
                    'admission_year': 2026 - year + 1,
                    'date_of_birth': datetime.date(2004 + (idx % 2), rng.randint(1, 12), rng.randint(1, 25)),
                    'guardian_name': f'Parent of {parts[0]}',
                    'guardian_phone': f'+91 94440 {20000 + idx}',
                    'address': f'{idx * 12}, Anna Nagar, Chennai, Tamil Nadu',
                },
            )
            students.append((student, tier))

        # 6. Marks & Attendance
        school_days = []
        d = today
        while len(school_days) < 16:
            if d.weekday() < 5:
                school_days.append(d)
            d -= datetime.timedelta(days=1)

        for student, tier in students:
            int_r, ext_r, asg_r, present_prob = tier_ranges[tier]
            dept_subjects = [
                subj for subj in subjects.values()
                if subj.department_id == student.department_id and subj.semester <= student.semester
            ]
            for subj in dept_subjects:
                # Attendance records (for current semester subjects)
                if subj.semester == student.semester:
                    for day in school_days:
                        roll = rng.random()
                        if roll < present_prob:
                            st = Attendance.Status.PRESENT
                        elif roll < present_prob + 0.05:
                            st = Attendance.Status.LATE
                        elif roll < present_prob + 0.08:
                            st = Attendance.Status.EXCUSED
                        else:
                            st = Attendance.Status.ABSENT
                        Attendance.objects.get_or_create(
                            student=student,
                            subject=subj,
                            date=day,
                            defaults={'status': st, 'marked_by': subj.faculty.user if subj.faculty else admin_user},
                        )

                # Marks record
                if not Marks.objects.filter(student=student, subject=subj, semester=subj.semester).exists():
                    internal = Decimal(str(round(rng.uniform(*int_r), 1)))
                    external = Decimal(str(round(rng.uniform(*ext_r), 1)))
                    assignment_m = Decimal(str(round(rng.uniform(*asg_r), 1)))
                    att_pct = Decimal(str(round(min(100, max(45, present_prob * 100 + rng.uniform(-5, 4))), 1)))
                    Marks.objects.create(
                        student=student,
                        subject=subj,
                        semester=subj.semester,
                        internal_marks=internal,
                        external_marks=external,
                        assignment_marks=assignment_m,
                        attendance_percentage=att_pct,
                        updated_by=subj.faculty.user if subj.faculty else admin_user,
                    )
                if subj.semester == student.semester:
                    sync_attendance_to_marks(student, subj)

        # 7. Assignments & Submissions
        assignment_specs = [
            ('CS501', 'Linear Regression & Evaluation Notebook', 'Implement gradient descent and compare RMSE with scikit-learn.', 7),
            ('CS502', 'Build a RESTful Django CRUD Module', 'Design models, forms, views, and templates with CSRF protection.', 10),
            ('CS301', 'Binary Search Tree Visualizer', 'Submit balanced BST insertion, deletion, and traversal report.', 5),
            ('EC301', 'FFT Spectral Analysis Lab', 'Analyze signal frequencies using discrete Fourier transform.', 6),
            ('IT501', 'RSA & AES Encryption Case Study', 'Compare symmetric vs asymmetric encryption trade-offs.', 8),
            ('ME301', 'Rankine Cycle Efficiency Analysis', 'Compute thermal efficiency for given steam turbine parameters.', 9),
        ]
        for code, title, desc, days_ahead in assignment_specs:
            subj = subjects[code]
            asg, _ = Assignment.objects.get_or_create(
                title=title,
                subject=subj,
                defaults={
                    'description': desc,
                    'faculty': subj.faculty,
                    'due_date': today + datetime.timedelta(days=days_ahead),
                    'max_marks': 20,
                },
            )
            matching_students = [
                st for st, _ in students
                if st.department_id == subj.department_id and st.semester == subj.semester
            ]
            for st in matching_students:
                sub, s_created = AssignmentSubmission.objects.get_or_create(
                    assignment=asg,
                    student=st,
                )
                if s_created:
                    choice = rng.choice(['Graded', 'Submitted', 'Pending'])
                    if choice == 'Graded':
                        sub.status = AssignmentSubmission.Status.GRADED
                        sub.marks_obtained = Decimal(str(rng.randint(13, 20)))
                        sub.submitted_at = timezone.now() - datetime.timedelta(days=2)
                        sub.graded_at = timezone.now() - datetime.timedelta(days=1)
                        sub.feedback = 'Well structured submission with clear methodology.'
                        sub.save()
                    elif choice == 'Submitted':
                        sub.status = AssignmentSubmission.Status.SUBMITTED
                        sub.submitted_at = timezone.now() - datetime.timedelta(hours=10)
                        sub.save()

        # 8. Notifications
        notif_specs = [
            ('End-Semester Exam Schedule Released', 'Final semester examinations commence next month. Check your department timetable.', 'info', 'all'),
            ('Internal Assessment Marks Published', 'Semester internal assessment marks are now live on your Student Dashboard.', 'success', 'student'),
            ('Attendance Below 75% Alert', 'Faculty advisors: please review students flagged in the Academic Support report.', 'warning', 'faculty'),
            ('Academic Analytics Report Ready', 'New department-wide CGPA and attendance benchmarks have been generated.', 'info', 'admin'),
        ]
        for title, msg, ntype, role in notif_specs:
            Notification.objects.get_or_create(
                title=title,
                defaults={
                    'message': msg,
                    'notification_type': ntype,
                    'target_role': role,
                    'created_by': admin_user,
                },
            )

        # 9. Initial Activity Logs
        if not ActivityLog.objects.exists():
            ActivityLog.objects.create(user=admin_user, action='create', description='Initialized academic departments and faculty profiles.', target_model='Department')
            ActivityLog.objects.create(user=faculties['FAC001'].user, action='grade', description='Published CSE Semester 5 internal marks.', target_model='Marks')
            ActivityLog.objects.create(user=faculties['FAC004'].user, action='attendance', description='Updated IT attendance register for current week.', target_model='Attendance')
            ActivityLog.objects.create(user=admin_user, action='export', description='Generated semester academic analytics summary.', target_model='Analytics')

        self.stdout.write(self.style.SUCCESS(
            'Sample data seeded successfully!\n'
            'Demo Accounts:\n'
            '  Admin:   admin    / Admin@123\n'
            '  Faculty: faculty1 / Faculty@123  (also faculty2..faculty6)\n'
            '  Student: student1 / Student@123  (also student2..student24)'
        ))
