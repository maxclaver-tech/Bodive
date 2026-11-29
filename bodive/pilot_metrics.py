"""Aggregate manually verified acquisition evidence without customer data."""

from .memory import Refused

CHANNELS = ("owned", "community", "opt_in")
COUNTS = ("visits", "checkout_starts", "paid_orders", "refunded_orders")


def summarize(rows):
    if not isinstance(rows, list) or len(rows) > len(CHANNELS):
        raise Refused("Provide one aggregate row per channel for the selected period")
    channels = {}
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"channel", *COUNTS}:
            raise Refused("Use channel, visits, checkout_starts, paid_orders, refunded_orders")
        channel = row["channel"]
        if channel not in CHANNELS or channel in channels:
            raise Refused("Use each supported channel at most once")
        visits, starts, paid, refunded = (row[key] for key in COUNTS)
        known_counts = (visits, paid, refunded) if starts is None else (visits, starts, paid, refunded)
        if any(type(value) is not int or not 0 <= value <= 1_000_000 for value in known_counts):
            raise Refused("Use non-negative integer counts up to one million")
        if not refunded <= paid <= visits or (starts is not None and not paid <= starts <= visits):
            raise Refused("Counts must describe the same attributed visitor cohort")
        channels[channel] = {
            **row,
            "retained_orders": paid - refunded,
            "retained_conversion": (paid - refunded) / visits if visits else None,
        }
    return {"status": "operator_supplied", "booked": False, "channels": list(channels.values())}
