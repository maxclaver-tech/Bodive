"""Aggregate manually verified acquisition evidence without customer data."""

from .memory import Refused

CHANNELS = ("owned", "community", "opt_in")
COUNTS = ("visits", "checkout_starts", "paid_orders", "refunded_orders")
MIN_VISITS = 100
MIN_RETAINED_ORDERS = 3


def _review_channel(visits, retained_orders):
    if retained_orders >= MIN_RETAINED_ORDERS:
        return "verify_payouts_and_repeat"
    if visits < MIN_VISITS:
        return "collect_more_attributed_visits"
    if not retained_orders:
        return "review_listing_and_offer"
    return "continue_tracking_retained_orders"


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
        retained_orders = paid - refunded
        channels[channel] = {
            **row,
            "retained_orders": retained_orders,
            "retained_conversion": retained_orders / visits if visits else None,
            "suggested_review": _review_channel(visits, retained_orders),
        }
    return {"status": "operator_supplied", "booked": False, "channels": list(channels.values())}
