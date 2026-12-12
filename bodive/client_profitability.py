"""Offline Excel pilot for a freelancer's monthly client review."""

from io import BytesIO

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from .memory import Refused

LAST_ROW = 101
HEADERS = (
    "Client", "Billable hours", "Other hours", "Value of work", "Invoiced",
    "Collected", "Direct costs", "Left to invoice", "Left to collect",
    "Contribution", "Contribution / hour",
)
EXAMPLE = ("Sample Studio", 10, 5, 600, 500, 300, 60)


def client_sheet(sheet, example=None):
    sheet.append(HEADERS)
    if example:
        sheet.append(example)
    for column, header in enumerate(HEADERS, 1):
        cell = sheet.cell(1, column)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="17354D")
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        sheet.column_dimensions[get_column_letter(column)].width = max(17, len(header) + 3)
    sheet.row_dimensions[1].height = 30
    sheet.freeze_panes = "B2"
    sheet.auto_filter.ref = f"A1:K{LAST_ROW}"

    validation = DataValidation(
        type="decimal", operator="greaterThanOrEqual", formula1="0",
        allow_blank=True, showErrorMessage=True, errorTitle="Invalid input",
        error="Enter a non-negative number.",
    )
    sheet.add_data_validation(validation)
    validation.add(f"B2:G{LAST_ROW}")
    for row in range(2, LAST_ROW + 1):
        calculation = (
            f"D{row}-E{row}", f"E{row}-F{row}", f"D{row}-G{row}",
            f'IF(SUM(B{row}:C{row})=0,"",J{row}/SUM(B{row}:C{row}))',
        )
        for column, formula in enumerate(calculation, 8):
            sheet.cell(row, column, f'=IF(COUNT(D{row}:G{row})=0,"",{formula})')
        for column in range(4, 12):
            sheet.cell(row, column).number_format = '#,##0.00;[Red](#,##0.00);0.00'
        for column in range(1, 8):
            sheet.cell(row, column).fill = PatternFill("solid", fgColor="EDF6FC")

    total = LAST_ROW + 2
    sheet.cell(total, 1, "Portfolio total").font = Font(bold=True)
    for column in range(2, 11):
        letter = get_column_letter(column)
        sheet.cell(total, column, f"=SUM({letter}2:{letter}{LAST_ROW})")
    sheet.cell(total, 11, f'=IF(SUM(B{total}:C{total})=0,"",J{total}/SUM(B{total}:C{total}))')
    for column in range(4, 12):
        sheet.cell(total, column).number_format = '#,##0.00;[Red](#,##0.00);0.00'


def generate(*, studio=False):
    workbook = Workbook()
    guide = workbook.active
    guide.title = "Start Here"
    guide.column_dimensions["A"].width = 115
    lines = (
        "Monthly Client Profitability Tracker",
        ("Monthly review. " if studio else "Private pilot copy. ") + "Keep a separate file for each month and currency.",
        "Enter one row per client in Clients. The blue cells are inputs.",
        "Use amounts excluding sales tax. Enter amounts for the same work, including related payments.",
        "Update the file for that work when payments arrive. Use a separate ledger for cash by payment date.",
        "Include admin, calls and revisions in Other hours when they aren't billable.",
        "Contribution = value of work minus direct costs, before overhead and tax.",
        "Contribution per hour uses both types of hours. It stays blank when no hours are recorded.",
        "Negative balances can reflect deposits or advance billing. Review them against your records.",
        "In Example, Sample Studio has 100 left to invoice, 200 left to collect, and 36 contribution per hour.",
    )
    for line in lines:
        guide.append([line])
    guide["A1"].font = Font(size=18, bold=True, color="17354D")
    client_sheet(workbook.create_sheet("Clients"))
    client_sheet(workbook.create_sheet("Example"), EXAMPLE)
    output = BytesIO()
    workbook.save(output)
    data = output.getvalue()
    with BytesIO(data) as source:
        check = load_workbook(source)
        if check._external_links or tuple(cell.value for cell in check["Clients"][1]) != HEADERS:
            raise Refused("Client profitability quality check failed")
        check.close()
    return data
