"""Client profitability · offline batch calculator. Run with Python 3.10+ and a CSV."""
import csv
import sys
from decimal import Decimal, InvalidOperation

FIELDS = ["value", "costs", "billable_hours", "admin_hours", "revision_hours", "target_rate"]


def calculate(values):
    if len(values) != len(FIELDS):
        raise ValueError("Expected six numbers")
    try:
        numbers = [Decimal(str(v)) for v in values]
    except InvalidOperation:
        raise ValueError("Enter decimal numbers") from None
    if not all(n.is_finite() and 0 <= n <= 1_000_000 and n == round(n, 2) for n in numbers):
        raise ValueError("Use 0 to 1000000, at most two decimal places")
    value, costs, billed, admin, revisions, target = numbers
    base = billed + admin
    total = base + revisions
    if total == 0 or target == 0:
        raise ValueError("Total hours and target rate must be positive")
    net = value - costs
    return (net, net / base if base else None, net / total,
            revisions * target, max(0, target * total - net))


def display(n):
    if n is None:
        return ""
    text = f"{n:.2f}"
    return "0.00" if text == "-0.00" else text


def run(stream, output):
    rows = csv.reader(stream)
    if next(rows, []) != FIELDS:
        raise ValueError("Use the header from sample.csv")
    writer = csv.writer(output)
    writer.writerow(["row", "contribution", "rate_before_revisions", "effective_rate",
                     "revision_time_at_target", "gap_to_target"])
    for line, values in enumerate(rows, 2):
        try:
            result = calculate(values)
        except ValueError as exc:
            raise ValueError(f"Row {line} · {exc}") from None
        writer.writerow([line, *(display(n) for n in result)])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python client_rates.py sample.csv")
    try:
        with open(sys.argv[1], newline="", encoding="utf-8-sig") as source:
            run(source, sys.stdout)
    except (OSError, ValueError, csv.Error) as error:
        sys.exit(str(error))
