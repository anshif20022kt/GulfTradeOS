from datetime import datetime, timezone


class ProposalError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def build_shipment_proposal(shipment: dict, document_count: int) -> dict | None:
    reasons = []
    state = shipment.get("state") or ""
    if state not in {"done", "cancel"} and document_count == 0:
        reasons.append("No documents are linked to this shipment.")
    scheduled = shipment.get("scheduled_date") or ""
    if scheduled and state not in {"done", "cancel"}:
        try:
            when = datetime.fromisoformat(scheduled.replace(" ", "T").split(".")[0])
            if when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
            if when < datetime.now(timezone.utc):
                reasons.append("The scheduled date is in the past and the shipment is not done.")
        except ValueError:
            reasons.append("The scheduled date could not be read.")
    if not shipment.get("partner_name"):
        reasons.append("The shipment has no consignee.")
    if not reasons:
        return None
    note = "GulfTradeOS shipment agent: " + " ".join(reasons) + " A person must confirm before this note is written to Odoo."
    return {
        "agent_name": "shipment_analyst",
        "action_type": "post_picking_note",
        "rationale": " ".join(reasons),
        "payload": {"picking_id": shipment["id"], "note": note},
    }


def apply_decision(proposal, decision: str, executor):
    if proposal.status != "pending":
        raise ProposalError("This proposal has already been decided")
    if decision == "reject":
        proposal.status = "rejected"
        proposal.result = {"executed": False}
        return proposal
    if decision != "approve":
        raise ProposalError("Decision must be approve or reject")
    proposal.result = executor(proposal)
    proposal.status = "approved"
    return proposal
