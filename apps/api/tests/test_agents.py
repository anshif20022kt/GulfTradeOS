from types import SimpleNamespace

import pytest

from app.services.agents import ProposalError, apply_decision, build_shipment_proposal


def test_review_does_not_propose_a_clear_shipment():
    shipment = {"id": 5, "state": "done", "scheduled_date": "", "partner_name": "Cedar Customer"}
    assert build_shipment_proposal(shipment, document_count=1) is None


def test_review_proposes_a_note_without_executing_it():
    shipment = {"id": 5, "state": "assigned", "scheduled_date": "", "partner_name": ""}
    draft = build_shipment_proposal(shipment, document_count=0)
    assert draft["action_type"] == "post_picking_note"
    assert draft["payload"]["picking_id"] == 5
    assert "Odoo" in draft["payload"]["note"]


def test_reject_does_not_call_executor():
    proposal = SimpleNamespace(status="pending", result=None)
    called = {"value": False}

    def executor(_proposal):
        called["value"] = True
        return {"executed": True}

    apply_decision(proposal, "reject", executor)
    assert called["value"] is False
    assert proposal.status == "rejected"


def test_approve_calls_executor_once():
    proposal = SimpleNamespace(status="pending", result=None)

    def executor(_proposal):
        return {"executed": True, "picking_id": 5}

    apply_decision(proposal, "approve", executor)
    assert proposal.status == "approved"
    assert proposal.result["executed"] is True


def test_failed_executor_leaves_proposal_pending():
    proposal = SimpleNamespace(status="pending", result=None)

    def executor(_proposal):
        raise RuntimeError("odoo down")

    with pytest.raises(RuntimeError):
        apply_decision(proposal, "approve", executor)
    assert proposal.status == "pending"


def test_second_decision_is_rejected():
    proposal = SimpleNamespace(status="approved", result={"executed": True})
    with pytest.raises(ProposalError):
        apply_decision(proposal, "approve", lambda _proposal: {"executed": True})
