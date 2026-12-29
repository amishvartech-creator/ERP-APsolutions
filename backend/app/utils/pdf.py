from io import BytesIO
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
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
