"""Bookkeeping triggered by events from other services."""
from .bus import subscribe
from .ledger import record_credit_note


@subscribe("payments.refund.completed")
def on_refund_completed(event: dict) -> None:
    record_credit_note(event["refund_id"], event["amount_cents"])
