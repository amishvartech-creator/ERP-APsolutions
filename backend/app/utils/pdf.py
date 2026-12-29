from io import BytesIO
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def generate_sales_invoice_pdf(
    *,
    company_name: str,
    company_gst: str | None,
    company_address: str | None,
    customer_name: str,
    customer_gst: str | None,
    customer_address: str | None,
    invoice_number: str,
    invoice_date: str,
    due_date: str | None,
    supply_type: str,
    currency_symbol: str,
    items: list[dict],
    subtotal: str,
    discount_amount: str,
    cgst_amount: str,
    sgst_amount: str,
    igst_amount: str,
    grand_total: str,
    paid_amount: str,
    balance_due: str,
    notes: str | None,
) -> bytes:
    """Render an enterprise GST Tax Invoice PDF in memory using ReportLab."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=36,
        leftMargin=36,
        topMargin=36,
        bottomMargin=36,
    )
    styles = getSampleStyleSheet()
    elements = []

    sym = "Rs. " if currency_symbol == "₹" else f"{currency_symbol} "

    elements.append(Paragraph(f"<b>{company_name}</b>", styles["Title"]))
    meta_parts = []
    if company_address:
        meta_parts.append(company_address)
    if company_gst:
        meta_parts.append(f"GSTIN: {company_gst}")
    if meta_parts:
        elements.append(Paragraph(" | ".join(meta_parts), styles["Normal"]))
    elements.append(Spacer(1, 14))

    header_data = [
        ["TAX INVOICE", "", "Invoice Details", ""],
        ["Bill To:", customer_name, "Invoice #:", invoice_number],
        ["Customer GSTIN:", customer_gst or "Unregistered", "Invoice Date:", invoice_date],
        ["Address:", customer_address or "-", "Due Date:", due_date or "-"],
        ["Supply Type:", supply_type, "Status:", "PAID" if float(balance_due) <= 0 else "OPEN"],
    ]
    header_table = Table(header_data, colWidths=[95, 175, 90, 160])
    header_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("SPAN", (0, 0), (1, 0)),
                ("SPAN", (2, 0), (3, 0)),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(header_table)
    elements.append(Spacer(1, 14))

    table_rows = [["#", "Item / HSN", "Qty", "Rate", "Taxable", "GST %", "Total"]]
    for idx, item in enumerate(items, start=1):
        hsn = f" (HSN {item['hsn']})" if item.get("hsn") else ""
        table_rows.append(
            [
                str(idx),
                f"{item['name']}{hsn}",
                str(item["quantity"]),
                f"{sym}{item['unit_price']}",
                f"{sym}{item['taxable_amount']}",
                f"{item['gst_rate']}%",
                f"{sym}{item['line_total']}",
            ]
        )

    line_table = Table(table_rows, colWidths=[25, 185, 50, 65, 75, 45, 75])
    line_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a8a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("ALIGN", (2, 1), (-1, -1), "RIGHT"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(line_table)
    elements.append(Spacer(1, 12))

    totals_rows = [
        ["Subtotal", f"{sym}{subtotal}"],
        ["Discount", f"{sym}{discount_amount}"],
        ["CGST", f"{sym}{cgst_amount}"],
        ["SGST", f"{sym}{sgst_amount}"],
        ["IGST", f"{sym}{igst_amount}"],
        ["Grand Total", f"{sym}{grand_total}"],
        ["Paid Amount", f"{sym}{paid_amount}"],
        ["Balance Due", f"{sym}{balance_due}"],
    ]
    totals_table = Table(totals_rows, colWidths=[140, 110], hAlign="RIGHT")
    totals_table.setStyle(
        TableStyle(
            [
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("FONTNAME", (0, 5), (-1, 5), "Helvetica-Bold"),
                ("BACKGROUND", (0, 5), (-1, 5), colors.HexColor("#eff6ff")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(totals_table)

    if notes:
        elements.append(Spacer(1, 12))
        elements.append(Paragraph(f"<b>Notes:</b> {notes}", styles["Normal"]))

    doc.build(elements)
    return buffer.getvalue()


def generate_report_pdf(
    *,
    company_name: str,
    report_title: str,
    period_label: str,
    kpis: list[dict],
    headers: list[str],
    rows: list[list],
) -> bytes:
    """Render a landscape A4 BI/Analytics summary + table report PDF."""
    buffer = BytesIO()
    page_size = landscape(A4)
    doc = SimpleDocTemplate(
        buffer,
        pagesize=page_size,
        rightMargin=28,
        leftMargin=28,
        topMargin=28,
        bottomMargin=28,
    )
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph(f"<b>{company_name}</b> — {report_title}", styles["Title"]))
    elements.append(Paragraph(f"Period: {period_label}", styles["Normal"]))
    elements.append(Spacer(1, 10))

    if kpis:
        kpi_headers = [str(k["label"]) for k in kpis[:6]]
        kpi_vals = [str(k["value"]) for k in kpis[:6]]
        col_w = 780 / max(1, len(kpi_headers))
        kpi_table = Table([kpi_headers, kpi_vals], colWidths=[col_w] * len(kpi_headers))
        kpi_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("PADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        elements.append(kpi_table)
        elements.append(Spacer(1, 12))

    table_data = [headers] + [[str(c) if c is not None else "" for c in r] for r in rows[:200]]
    col_w = 780 / max(1, len(headers))
    data_table = Table(table_data, colWidths=[col_w] * len(headers), repeatRows=1)
    data_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a8a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.append(data_table)

    doc.build(elements)
    return buffer.getvalue()


def generate_payslip_pdf(
    *,
    company_name: str,
    company_gst: str | None,
    company_address: str | None,
    payroll_number: str,
    pay_period_label: str,
    employee_code: str,
    employee_name: str,
    department_name: str | None,
    designation_title: str | None,
    bank_account_no: str | None,
    pan_number: str | None,
    currency_symbol: str,
    working_days: str,
    present_days: str,
    leave_days: str,
    lop_days: str,
    overtime_hours: str,
    basic_earned: str,
    allowances_total: str,
    bonus_amount: str,
    overtime_amount: str,
    gross_salary: str,
    deductions_total: str,
    net_salary: str,
    status: str,
    payment_date: str | None,
    payment_method: str | None,
) -> bytes:
    """Render an employee monthly Salary Payslip PDF in memory using ReportLab."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=36,
        leftMargin=36,
        topMargin=36,
        bottomMargin=36,
    )
    styles = getSampleStyleSheet()
    elements = []
    sym = "Rs. " if currency_symbol == "₹" else f"{currency_symbol} "

    elements.append(Paragraph(f"<b>{company_name}</b>", styles["Title"]))
    meta = [m for m in [company_address, f"GSTIN: {company_gst}" if company_gst else None] if m]
    if meta:
        elements.append(Paragraph(" | ".join(meta), styles["Normal"]))
    elements.append(Paragraph(f"<b>SALARY PAYSLIP - {pay_period_label}</b>", styles["Heading2"]))
    elements.append(Spacer(1, 10))

    emp_table = Table(
        [
            ["Employee Details", "", "Payroll Summary", ""],
            ["Employee Code:", employee_code, "Payslip #:", payroll_number],
            ["Employee Name:", employee_name, "Status:", status],
            ["Department:", department_name or "-", "Payment Date:", payment_date or "-"],
            ["Designation:", designation_title or "-", "Payment Method:", payment_method or "-"],
            ["Bank Account:", bank_account_no or "-", "PAN Number:", pan_number or "-"],
        ],
        colWidths=[95, 165, 95, 165],
    )
    emp_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("SPAN", (0, 0), (1, 0)),
                ("SPAN", (2, 0), (3, 0)),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(emp_table)
    elements.append(Spacer(1, 12))

    att_table = Table(
        [
            ["Working Days", "Present Days", "Paid Leave Days", "LOP Days", "Overtime (Hrs)"],
            [working_days, present_days, leave_days, lop_days, overtime_hours],
        ],
        colWidths=[104, 104, 104, 104, 104],
    )
    att_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(att_table)
    elements.append(Spacer(1, 12))

    pay_table = Table(
        [
            ["Earnings Component", "Amount", "Deductions Component", "Amount"],
            ["Basic Salary (Earned)", f"{sym}{basic_earned}", "Statutory & Tax Deductions", f"{sym}{deductions_total}"],
            ["Allowances (HRA/Conv/Special)", f"{sym}{allowances_total}", "", ""],
            ["Overtime Pay", f"{sym}{overtime_amount}", "", ""],
            ["Bonus / Incentive", f"{sym}{bonus_amount}", "", ""],
            ["Gross Earnings", f"{sym}{gross_salary}", "Total Deductions", f"{sym}{deductions_total}"],
            ["Net Salary Payable", f"{sym}{net_salary}", "", ""],
        ],
        colWidths=[165, 95, 165, 95],
    )
    pay_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a8a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("ALIGN", (1, 1), (1, -1), "RIGHT"),
                ("ALIGN", (3, 1), (3, -1), "RIGHT"),
                ("FONTNAME", (0, 5), (-1, 6), "Helvetica-Bold"),
                ("BACKGROUND", (0, 6), (-1, 6), colors.HexColor("#eff6ff")),
                ("SPAN", (1, 6), (3, 6)),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(pay_table)
    elements.append(Spacer(1, 14))
    elements.append(
        Paragraph("This is a system-generated payslip from ERP.APsolutions.", styles["Normal"])
    )

    doc.build(elements)
    return buffer.getvalue()


def generate_report_pdf(
    *,
    company_name: str,
    report_title: str,
    period_label: str,
    kpis: list[dict],
    headers: list[str],
    rows: list[list],
) -> bytes:
    """Render a landscape A4 BI/Analytics summary + table report PDF."""
    buffer = BytesIO()
    page_size = landscape(A4)
    doc = SimpleDocTemplate(
        buffer,
        pagesize=page_size,
        rightMargin=28,
        leftMargin=28,
        topMargin=28,
        bottomMargin=28,
    )
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph(f"<b>{company_name}</b> — {report_title}", styles["Title"]))
    elements.append(Paragraph(f"Period: {period_label}", styles["Normal"]))
    elements.append(Spacer(1, 10))

    if kpis:
        kpi_headers = [str(k["label"]) for k in kpis[:6]]
        kpi_vals = [str(k["value"]) for k in kpis[:6]]
        col_w = 780 / max(1, len(kpi_headers))
        kpi_table = Table([kpi_headers, kpi_vals], colWidths=[col_w] * len(kpi_headers))
        kpi_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("PADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        elements.append(kpi_table)
        elements.append(Spacer(1, 12))

    table_data = [headers] + [[str(c) if c is not None else "" for c in r] for r in rows[:200]]
    col_w = 780 / max(1, len(headers))
    data_table = Table(table_data, colWidths=[col_w] * len(headers), repeatRows=1)
    data_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a8a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.append(data_table)

    doc.build(elements)
    return buffer.getvalue()
