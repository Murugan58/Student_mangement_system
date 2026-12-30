"""PDF (ReportLab) and Excel (OpenPyXL) export generators."""
from io import BytesIO

from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .services import (
    build_analytics_payload,
    calculate_semester_gpa,
    calculate_student_attendance_pct,
    calculate_student_avg_percentage,
    calculate_student_cgpa,
)


def _brand_colors():
    return {
        'primary': colors.HexColor('#1D4ED8'),
        'dark': colors.HexColor('#0F172A'),
        'light_bg': colors.HexColor('#EFF6FF'),
        'zebra': colors.HexColor('#F8FAFC'),
        'border': colors.HexColor('#CBD5E1'),
        'muted': colors.HexColor('#64748B'),
        'success': colors.HexColor('#15803D'),
        'danger': colors.HexColor('#B91C1C'),
    }


def generate_student_pdf(student):
    """Generate a polished PDF Academic Performance Report for a single student."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=36,
        leftMargin=36,
        topMargin=40,
        bottomMargin=36,
        title=f"Academic Report - {student.register_number}",
    )
    palette = _brand_colors()
    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        'BrandTitle', parent=styles['Heading1'],
        fontSize=20, textColor=colors.white, leading=24, fontName='Helvetica-Bold',
    )
    sub_style = ParagraphStyle(
        'BrandSub', parent=styles['Normal'],
        fontSize=10, textColor=colors.HexColor('#BFDBFE'), leading=13,
    )
    section_style = ParagraphStyle(
        'SectionHead', parent=styles['Heading2'],
        fontSize=12, textColor=palette['primary'], spaceBefore=14, spaceAfter=6,
        fontName='Helvetica-Bold',
    )
    small_style = ParagraphStyle(
        'SmallMuted', parent=styles['Normal'],
        fontSize=8.5, textColor=palette['muted'],
    )

    elements = []

    # Header banner
    banner_data = [[
        Paragraph('EduPulse Student Management System', title_style),
        Paragraph(
            f'ACADEMIC TRANSCRIPT<br/>Generated: {timezone.localdate().strftime("%d %b %Y")}',
            sub_style,
        ),
    ]]
    banner = Table(banner_data, colWidths=[4.5 * inch, 2.75 * inch])
    banner.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), palette['dark']),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 16),
        ('RIGHTPADDING', (0, 0), (-1, -1), 16),
        ('TOPPADDING', (0, 0), (-1, -1), 14),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 14),
        ('ALIGN', (1, 0), (1, 0), 'RIGHT'),
    ]))
    elements.append(banner)
    elements.append(Spacer(1, 14))

    # Student info table
    cgpa = calculate_student_cgpa(student)
    avg_pct = calculate_student_avg_percentage(student)
    att_pct = calculate_student_attendance_pct(student)

    info_data = [
        ['Student Name', student.full_name, 'Register No.', student.register_number],
        ['Department', f'{student.department.code} - {student.department.name}', 'Year / Semester', f'Year {student.year} / Sem {student.semester}'],
        ['Email', student.email, 'Phone', student.phone or '—'],
        ['Advisor', student.advisor.full_name if student.advisor else 'Unassigned', 'Status', 'Active' if student.is_active else 'Inactive'],
    ]
    info_table = Table(info_data, colWidths=[1.25 * inch, 2.55 * inch, 1.25 * inch, 2.2 * inch])
    info_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), palette['light_bg']),
        ('BACKGROUND', (2, 0), (2, -1), palette['light_bg']),
        ('TEXTCOLOR', (0, 0), (0, -1), palette['dark']),
        ('TEXTCOLOR', (2, 0), (2, -1), palette['dark']),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME', (2, 0), (2, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('GRID', (0, 0), (-1, -1), 0.5, palette['border']),
        ('PADDING', (0, 0), (-1, -1), 6),
    ]))
    elements.append(info_table)
    elements.append(Spacer(1, 12))

    # KPI summary strip
    kpi_data = [
        ['OVERALL CGPA', 'AVERAGE SCORE', 'ATTENDANCE', 'SUBJECTS RECORDED'],
        [f'{cgpa:.2f} / 10.0', f'{avg_pct:.1f}%', f'{att_pct:.1f}%', str(student.marks.count())],
    ]
    kpi_table = Table(kpi_data, colWidths=[1.81 * inch] * 4)
    kpi_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), palette['primary']),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 8),
        ('BACKGROUND', (0, 1), (-1, 1), palette['light_bg']),
        ('TEXTCOLOR', (0, 1), (-1, 1), palette['dark']),
        ('FONTNAME', (0, 1), (-1, 1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 1), (-1, 1), 13),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('GRID', (0, 0), (-1, -1), 0.5, palette['border']),
        ('TOPPADDING', (0, 0), (-1, -1), 7),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
    ]))
    elements.append(kpi_table)

    # Marks table grouped by semester
    marks_qs = student.marks.select_related('subject').order_by('semester', 'subject__code')
    semesters = sorted({m.semester for m in marks_qs})

    if not semesters:
        elements.append(Spacer(1, 18))
        elements.append(Paragraph('No academic marks have been recorded for this student yet.', styles['Normal']))
    else:
        for sem in semesters:
            sem_marks = [m for m in marks_qs if m.semester == sem]
            sgpa = calculate_semester_gpa(student, sem)
            elements.append(Paragraph(f'Semester {sem} — SGPA: {sgpa:.2f}', section_style))

            rows = [['Code', 'Subject Name', 'Cr', 'Int', 'Ext', 'Asg', 'Total', 'Att %', 'Grade', 'Result']]
            for m in sem_marks:
                rows.append([
                    m.subject.code,
                    m.subject.name[:34],
                    str(m.subject.credits),
                    f'{float(m.internal_marks):.1f}',
                    f'{float(m.external_marks):.1f}',
                    f'{float(m.assignment_marks):.1f}',
                    f'{float(m.total_marks):.1f}',
                    f'{float(m.attendance_percentage):.1f}%',
                    m.grade,
                    'Pass' if m.is_pass else 'Fail',
                ])
            tbl = Table(
                rows,
                colWidths=[0.7 * inch, 2.15 * inch, 0.35 * inch, 0.5 * inch, 0.5 * inch, 0.5 * inch, 0.6 * inch, 0.65 * inch, 0.55 * inch, 0.75 * inch],
            )
            style_cmds = [
                ('BACKGROUND', (0, 0), (-1, 0), palette['dark']),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 8.2),
                ('ALIGN', (2, 0), (-1, -1), 'CENTER'),
                ('GRID', (0, 0), (-1, -1), 0.4, palette['border']),
                ('PADDING', (0, 0), (-1, -1), 5),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, palette['zebra']]),
            ]
            for idx, m in enumerate(sem_marks, start=1):
                col = palette['success'] if m.is_pass else palette['danger']
                style_cmds.append(('TEXTCOLOR', (9, idx), (9, idx), col))
                style_cmds.append(('FONTNAME', (9, idx), (9, idx), 'Helvetica-Bold'))
            tbl.setStyle(TableStyle(style_cmds))
            elements.append(tbl)

    elements.append(Spacer(1, 20))
    elements.append(Paragraph(
        'This is a computer-generated official academic summary from EduPulse SMS. '
        'Grade Scale: O (≥90%), A+ (80–89%), A (70–79%), B+ (60–69%), B (50–59%), C (40–49%), F (<40%).',
        small_style,
    ))

    doc.build(elements)
    buffer.seek(0)
    response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="academic_report_{student.register_number}.pdf"'
    return response


def generate_analytics_pdf(department_id=None, semester=None):
    """Generate an institution-wide Academic Analytics PDF report."""
    payload = build_analytics_payload(department_id=department_id, semester=semester)
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        rightMargin=36,
        leftMargin=36,
        topMargin=36,
        bottomMargin=32,
        title='Academic Analytics Summary',
    )
    palette = _brand_colors()
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle('T', parent=styles['Heading1'], fontSize=18, textColor=colors.white, fontName='Helvetica-Bold')
    sub_style = ParagraphStyle('S', parent=styles['Normal'], fontSize=9.5, textColor=colors.HexColor('#BFDBFE'))
    section_style = ParagraphStyle('Sec', parent=styles['Heading2'], fontSize=12, textColor=palette['primary'], spaceBefore=12, spaceAfter=6)

    elements = []
    banner = Table([[
        Paragraph('EduPulse SMS — Academic Analytics Report', title_style),
        Paragraph(f'Generated: {timezone.localdate().strftime("%d %b %Y")}', sub_style),
    ]], colWidths=[7.5 * inch, 2.7 * inch])
    banner.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), palette['dark']),
        ('PADDING', (0, 0), (-1, -1), 14),
        ('ALIGN', (1, 0), (1, 0), 'RIGHT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    elements.append(banner)
    elements.append(Spacer(1, 12))

    kpi = Table([
        ['AVERAGE SCORE', 'OVERALL ATTENDANCE', 'PASS RATE', 'TOP PERFORMERS', 'NEEDS SUPPORT'],
        [
            f"{payload['overall_avg']:.1f}%",
            f"{payload['overall_att']:.1f}%",
            f"{payload['overall_pass_rate']:.1f}%",
            str(len(payload['top_students'])),
            str(len(payload['support_students'])),
        ],
    ], colWidths=[2.04 * inch] * 5)
    kpi.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), palette['primary']),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('BACKGROUND', (0, 1), (-1, 1), palette['light_bg']),
        ('FONTNAME', (0, 1), (-1, 1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 1), (-1, 1), 13),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('GRID', (0, 0), (-1, -1), 0.5, palette['border']),
        ('PADDING', (0, 0), (-1, -1), 8),
    ]))
    elements.append(kpi)

    elements.append(Paragraph('Top 10 Performing Students', section_style))
    top_rows = [['Rank', 'Register No.', 'Student Name', 'Department', 'Year / Sem', 'CGPA', 'Avg %', 'Attendance %']]
    for i, r in enumerate(payload['top_students'], start=1):
        s = r['student']
        top_rows.append([
            str(i), s.register_number, s.full_name, s.department.code,
            f'Y{s.year} / S{s.semester}', f"{r['cgpa']:.2f}",
            f"{r['avg_percentage']:.1f}%", f"{r['attendance_pct']:.1f}%",
        ])
    top_tbl = Table(top_rows, colWidths=[0.6 * inch, 1.4 * inch, 2.5 * inch, 1.2 * inch, 1.1 * inch, 1.0 * inch, 1.1 * inch, 1.3 * inch])
    top_tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), palette['dark']),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8.5),
        ('ALIGN', (0, 0), (0, -1), 'CENTER'),
        ('ALIGN', (3, 0), (-1, -1), 'CENTER'),
        ('GRID', (0, 0), (-1, -1), 0.4, palette['border']),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, palette['zebra']]),
        ('PADDING', (0, 0), (-1, -1), 5),
    ]))
    elements.append(top_tbl)

    if payload['support_students']:
        elements.append(Paragraph('Students Requiring Academic Support (Avg < 55% or Attendance < 75% or Failed Subject)', section_style))
        sup_rows = [['Register No.', 'Student Name', 'Department', 'CGPA', 'Avg %', 'Attendance %', 'Failed']]
        for r in payload['support_students'][:15]:
            s = r['student']
            sup_rows.append([
                s.register_number, s.full_name, s.department.code,
                f"{r['cgpa']:.2f}", f"{r['avg_percentage']:.1f}%",
                f"{r['attendance_pct']:.1f}%", str(r['failed_count']),
            ])
        sup_tbl = Table(sup_rows, colWidths=[1.5 * inch, 2.7 * inch, 1.2 * inch, 1.0 * inch, 1.2 * inch, 1.4 * inch, 1.2 * inch])
        sup_tbl.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), palette['danger']),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8.5),
            ('ALIGN', (2, 0), (-1, -1), 'CENTER'),
            ('GRID', (0, 0), (-1, -1), 0.4, palette['border']),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#FEF2F2')]),
            ('PADDING', (0, 0), (-1, -1), 5),
        ]))
        elements.append(sup_tbl)

    doc.build(elements)
    buffer.seek(0)
    response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="academic_analytics_report.pdf"'
    return response


def _style_excel_sheet(ws, title, headers):
    header_fill = PatternFill(start_color='1D4ED8', end_color='1D4ED8', fill_type='solid')
    title_fill = PatternFill(start_color='0F172A', end_color='0F172A', fill_type='solid')
    zebra_fill = PatternFill(start_color='F8FAFC', end_color='F8FAFC', fill_type='solid')

    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
    tcell = ws.cell(row=1, column=1, value=title)
    tcell.fill = title_fill
    tcell.font = Font(bold=True, size=14, color='FFFFFF')
    tcell.alignment = Alignment(horizontal='left', vertical='center')
    ws.row_dimensions[1].height = 30

    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=len(headers))
    scell = ws.cell(row=2, column=1, value=f'Generated by EduPulse SMS on {timezone.localdate().strftime("%d %b %Y")}')
    scell.font = Font(italic=True, size=9, color='64748B')

    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=3, column=col_idx, value=header)
        cell.fill = header_fill
        cell.font = Font(bold=True, size=10, color='FFFFFF')
        cell.alignment = Alignment(horizontal='center', vertical='center')
    ws.row_dimensions[3].height = 24
    ws.freeze_panes = 'A4'
    return zebra_fill


def _autosize_excel_columns(ws):
    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            if cell.row <= 2:
                continue
            val = '' if cell.value is None else str(cell.value)
            max_len = max(max_len, len(val))
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 12), 42)


def generate_students_excel(students_qs):
    wb = Workbook()
    ws = wb.active
    ws.title = 'Students'
    headers = [
        'Register Number', 'Full Name', 'Email', 'Phone', 'Department',
        'Year', 'Semester', 'CGPA', 'Avg %', 'Attendance %', 'Advisor', 'Status',
    ]
    zebra = _style_excel_sheet(ws, 'EduPulse SMS — Student Directory & Performance', headers)

    for row_idx, s in enumerate(students_qs, start=4):
        values = [
            s.register_number,
            s.full_name,
            s.email,
            s.phone,
            s.department.code,
            s.year,
            s.semester,
            calculate_student_cgpa(s),
            calculate_student_avg_percentage(s),
            calculate_student_attendance_pct(s),
            s.advisor.full_name if s.advisor else 'Unassigned',
            'Active' if s.is_active else 'Inactive',
        ]
        for col_idx, v in enumerate(values, start=1):
            c = ws.cell(row=row_idx, column=col_idx, value=v)
            if row_idx % 2 == 1:
                c.fill = zebra
            if col_idx in (6, 7, 8, 9, 10, 12):
                c.alignment = Alignment(horizontal='center')

    _autosize_excel_columns(ws)
    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    response = HttpResponse(
        buffer.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = 'attachment; filename="students_report.xlsx"'
    return response


def generate_marks_excel(marks_qs):
    wb = Workbook()
    ws = wb.active
    ws.title = 'Academic Marks'
    headers = [
        'Register No.', 'Student Name', 'Department', 'Semester', 'Subject Code',
        'Subject Name', 'Internal', 'External', 'Assignment', 'Total', 'Percentage',
        'Attendance %', 'Grade', 'Grade Point', 'Result',
    ]
    zebra = _style_excel_sheet(ws, 'EduPulse SMS — Academic Marks Report', headers)

    for row_idx, m in enumerate(marks_qs, start=4):
        values = [
            m.student.register_number,
            m.student.full_name,
            m.student.department.code,
            m.semester,
            m.subject.code,
            m.subject.name,
            float(m.internal_marks),
            float(m.external_marks),
            float(m.assignment_marks),
            float(m.total_marks),
            float(m.percentage),
            float(m.attendance_percentage),
            m.grade,
            float(m.grade_point),
            'Pass' if m.is_pass else 'Fail',
        ]
        for col_idx, v in enumerate(values, start=1):
            c = ws.cell(row=row_idx, column=col_idx, value=v)
            if row_idx % 2 == 1:
                c.fill = zebra
            if col_idx >= 3 and col_idx not in (6,):
                c.alignment = Alignment(horizontal='center')

    _autosize_excel_columns(ws)
    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    response = HttpResponse(
        buffer.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = 'attachment; filename="academic_marks_report.xlsx"'
    return response
