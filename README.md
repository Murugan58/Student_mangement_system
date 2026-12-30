# EduPulse — Advanced Student Management System (Django)

A complete, modern, responsive **Student Management System** built with **Python Django**, **Bootstrap 5**, **Chart.js**, **Font Awesome**, and **MySQL** (with automatic SQLite fallback for quick local testing).

## Key Features

- **Role-Based Authentication**: Admin, Faculty, and Student portals with Show/Hide password, Remember Me, Forgot/Reset Password, CSRF protection, and strict access isolation.
- **Admin Dashboard**: Total Students, Faculty, Departments, Average Performance, Attendance Statistics, Semester & Department Charts, Recent Activities, Notifications, and quick PDF/Excel exports.
- **Student Management (CRUD)**: Add, edit, delete, view profiles with photo uploads, search, and filter by department, year, and status.
- **Performance & Marks Module**: Internal, External, and Assignment marks with automatic Total, Percentage, Grade (`O/A+/A/B+/B/C/F`), Grade Point, and Credit-weighted CGPA calculations.
- **Attendance Tracking**: Daily class attendance marking with bulk *All Present / All Absent* buttons and automatic sync to `Marks.attendance_percentage`.
- **Assignments & Grading**: Create assignments, pre-generate submission rosters, grade students with feedback, and display progress inside Student Dashboards.
- **Advanced Analytics Hub**: Interactive Chart.js graphs for semester comparison, subject-wise mastery, grade distribution, attendance breakdown, Top 10 performers, and students requiring academic support.
- **PDF & Excel Exports**: Individual Student Transcript PDFs (ReportLab), institution-wide Analytics PDFs, and formatted Excel workbooks (OpenPyXL).
- **Modern UI/UX**: Responsive SaaS layout, dark/light mode toggle persisted per user, collapsible sidebar, live debounced global search, smooth animations, and mobile support.

## Project Folder Structure

```text
student management/
├── manage.py
├── requirements.txt
├── .env.example
├── .env
├── README.md
├── sms_project/
│   ├── __init__.py          # PyMySQL MySQLdb shim
│   ├── settings.py          # MySQL/SQLite config, Auth, Security, Media/Static
│   ├── urls.py              # Root URL routing & error handlers
│   ├── wsgi.py
│   └── asgi.py
├── accounts/
│   ├── models.py            # Custom User, UserProfile, ActivityLog
│   ├── forms.py             # Login, Profile, Password forms
│   ├── views.py             # Login/Logout, Remember Me, Profile, Theme API, Reset
│   ├── decorators.py        # role_required, admin_required, etc.
│   ├── signals.py           # Auto-create UserProfile
│   ├── admin.py
│   └── urls.py
├── academics/
│   ├── models.py            # Department, Faculty, Student, Subject, Marks, Attendance, Assignment, Notification
│   ├── services.py          # CGPA/SGPA, attendance sync, rankings, Chart.js analytics
│   ├── exports.py           # ReportLab PDF & OpenPyXL Excel generators
│   ├── forms.py
│   ├── views.py             # Dashboards, CRUD, Analytics, Search, Notifications, Exports
│   ├── context_processors.py
│   ├── admin.py
│   ├── urls.py
│   └── management/commands/seed_data.py
├── templates/
│   ├── base.html
│   ├── accounts/            # Login, Profile, Password Reset templates
│   ├── dashboards/          # Admin, Faculty, Student dashboards
│   ├── students/            # Student list, form, detail, confirm delete
│   ├── academics/           # Departments, Faculty, Subjects, Marks, Attendance, Assignments, Analytics, Notifications, Search
│   └── errors/              # 403, 404, 500 pages
├── static/
│   ├── css/style.css        # Blue/White/Dark SaaS theme
│   └── js/app.js            # Sidebar, Theme toggle, Live search, Chart.js helper
└── media/                   # Uploaded student/faculty/user profile photos
```

## Demo Login Credentials

After running `python manage.py seed_data`:

| Role | Username | Password |
| :--- | :--- | :--- |
| **Administrator** | `admin` | `Admin@123` |
| **Faculty** | `faculty1` (also `faculty2`–`faculty6`) | `Faculty@123` |
| **Student** | `student1` (also `student2`–`student24`) | `Student@123` |

## Step-by-Step Windows 11 Setup Instructions

### 1. Open PowerShell in the project folder
```powershell
cd "c:\Users\CSE-LAB4-SYS14\Desktop\student management"
```

### 2. Create & activate a virtual environment
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. Install dependencies
```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Configure MySQL Database
In MySQL Workbench or the MySQL Command Line Client, run:
```sql
CREATE DATABASE student_management_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

Then copy `.env.example` to `.env` (or edit `.env`) and set your MySQL credentials:
```env
DB_ENGINE=mysql
DB_NAME=student_management_db
DB_USER=root
DB_PASSWORD=your_actual_mysql_password
DB_HOST=127.0.0.1
DB_PORT=3306
```

*(Note: Setting `DB_ENGINE=sqlite` runs immediately on a local SQLite file without needing MySQL credentials.)*

### 5. Run Migrations & Seed Sample Data
```powershell
python manage.py makemigrations accounts academics
python manage.py migrate
python manage.py seed_data
```

### 6. Start the Development Server
```powershell
python manage.py runserver
```

Open your browser to: **http://127.0.0.1:8000/**

Django Admin Panel: **http://127.0.0.1:8000/admin/**
