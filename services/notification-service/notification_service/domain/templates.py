"""Maps events to notification messages (business-rules.md templates). Pure Python (AR-02)."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Any

FRAUD_TEAM = "fraud-team"


class Channel(StrEnum):
    IN_APP = "IN_APP"
    EMAIL = "EMAIL"
    STAFF_ALERT = "STAFF_ALERT"


ACRONYMS = {"FIR", "RC", "DL"}


def inr(value: object) -> str:
    """₹ with Indian digit grouping (₹1,85,000 / ₹1,85,000.50) — BR-NOT-009."""
    amount = Decimal(str(value)).quantize(Decimal("0.01"))
    rupees, paise = divmod(abs(amount), 1)
    digits = str(int(rupees))
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    grouped = ",".join(([head] if head else []) + groups + [tail]) if head or groups else tail
    cents = f".{int(paise * 100):02d}" if paise else ""
    return f"{'-' if amount < 0 else ''}₹{grouped}{cents}"


def human(code: object) -> str:
    """IN_REVIEW → 'In review', FIR → 'FIR', REPAIR_ESTIMATE → 'Repair estimate'."""
    words = str(code).replace("_", " ").lower().split()
    return " ".join(w.upper() if w.upper() in ACRONYMS else (w.capitalize() if i == 0 else w)
                    for i, w in enumerate(words))


def day(value: object) -> str:
    parsed = date.fromisoformat(str(value)[:10])
    return f"{parsed.day} {parsed:%b %Y}"


@dataclass(frozen=True)
class Message:
    recipient_id: str
    channel: Channel
    subject: str
    body: str


def _customer(payload: dict[str, Any], subject: str, body: str, email: bool = True) -> list[Message]:
    # BR-NOT-001
    recipient = payload["customer_id"]
    messages = [Message(recipient, Channel.IN_APP, subject, body)]
    if email:
        messages.append(Message(recipient, Channel.EMAIL, subject, body))
    return messages


def _registered(p: dict[str, Any]) -> list[Message]:
    return _customer(p, f"Welcome to SecureDrive Insurance, {p['full_name']}",
                     "Your account is ready. You can now buy a motor policy and file claims online.")


def _purchased(p: dict[str, Any]) -> list[Message]:
    return _customer(p, f"Policy {p['policy_number']} is now active",
                     f"Cover runs from {day(p['start_date'])} to {day(p['end_date'])}. "
                     f"Premium paid: {inr(p['premium'])}.")


def _cancelled(p: dict[str, Any]) -> list[Message]:
    return _customer(p, f"Policy {p['policy_number']} has been cancelled", f"Reason: {p.get('reason') or 'n/a'}.")


def _renewed(p: dict[str, Any]) -> list[Message]:
    return _customer(p, f"Policy {p['policy_number']} renewed until {day(p['end_date'])}",
                     f"Renewal premium: {inr(p['premium'])}.")


def _claim_submitted(p: dict[str, Any]) -> list[Message]:
    return _customer(p, f"Claim {p['claim_number']} received",
                     f"We have registered your claim for {inr(p['claimed_amount'])}. Track its progress in the app.")


def _status_changed(p: dict[str, Any]) -> list[Message]:
    reason = f" Reason: {p['reason']}." if p.get("reason") else ""
    to_status = human(p["to_status"]).lower()
    return _customer(p, f"Claim {p['claim_number']} is now {to_status}",
                     f"Your claim moved from {human(p['from_status']).lower()} to {to_status}.{reason}")


def _document_uploaded(p: dict[str, Any]) -> list[Message]:
    # BR-NOT-004
    if p.get("validation_status") == "INVALID":
        return _customer(p, f"Action needed: please re-upload your {human(p['doc_type'])}",
                         "The document could not be accepted. Please upload a clear, complete copy.", email=False)
    return _customer(p, "Document received for your claim", f"We received your {human(p['doc_type'])} document.",
                     email=False)


def _fraud_assessed(p: dict[str, Any]) -> list[Message]:
    # BR-NOT-003: never customer-facing; only HIGH risk alerts the fraud team.
    if p.get("risk_level") != "HIGH":
        return []
    return [Message(FRAUD_TEAM, Channel.STAFF_ALERT, f"[Fraud alert] Claim {p['claim_id']} scored {p['score']}",
                    f"Signals: {', '.join(p.get('signals', [])) or 'none'}.")]


TEMPLATES: dict[str, Callable[[dict[str, Any]], list[Message]]] = {
    "customer.registered": _registered,
    "policy.purchased": _purchased,
    "policy.cancelled": _cancelled,
    "policy.renewed": _renewed,
    "claim.submitted": _claim_submitted,
    "claim.status_changed": _status_changed,
    "document.uploaded": _document_uploaded,
    "fraud.assessed": _fraud_assessed,
}


def render(event_type: str, payload: dict[str, Any]) -> list[Message]:
    template = TEMPLATES.get(event_type)
    return template(payload) if template else []
