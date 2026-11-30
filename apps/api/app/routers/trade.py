from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.bootstrap import get_ops
from app.db import get_db
from app.deps import get_company, get_current_user
from app.models import AgentProposal, AuditLog, Company, Document, IntegrationEvent, KnowledgeChunk, User
from app.schemas import (
    AskRequest,
    DecisionRequest,
    LeadCreate,
    OrderCreate,
    PartnerCreate,
    ProductCreate,
    ShipmentCreate,
    ShipmentReviewRequest,
    ValidateRequest,
)
from app.services.agents import ProposalError, apply_decision, build_shipment_proposal
from app.services.analysis import analyze_shipment
from app.services.integrations import notify_sale_created
from app.services.rag import answer_question, search_chunks
from app.services.storage import clean_link_key, extraction_for, save_upload
from app.services.validation import amount_matches, validate_documents

router = APIRouter(prefix="/api/companies/{company_id}")


def _role(role: str) -> str:
    if role not in {"customer", "supplier"}:
        raise HTTPException(status_code=422, detail="Role must be customer or supplier")
    return role


def _audit(db: Session, company: Company, user: User, action: str, detail: dict) -> None:
    db.add(AuditLog(company_id=company.id, user_id=user.id, action=action, detail=detail))


def _document_dict(row: Document) -> dict:
    return {
        "id": row.id,
        "original_name": row.original_name,
        "content_type": row.content_type,
        "link_key": row.link_key,
        "extracted_text": row.extracted_text,
        "extraction_engine": row.extraction_engine,
        "extraction_notes": row.extraction_notes,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def _proposal_dict(row: AgentProposal) -> dict:
    return {
        "id": row.id,
        "agent_name": row.agent_name,
        "action_type": row.action_type,
        "rationale": row.rationale,
        "payload": row.payload,
        "status": row.status,
        "result": row.result,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "decided_at": row.decided_at.isoformat() if row.decided_at else None,
    }


@router.get("/partners")
def partners(role: str | None = None, company: Company = Depends(get_company)):
    if role is not None:
        _role(role)
    return {"records": get_ops().list_partners(company.odoo_company_id, role)}


@router.post("/partners")
def create_partner(
    body: PartnerCreate,
    company: Company = Depends(get_company),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _role(body.role)
    record = get_ops().create_partner(company.odoo_company_id, body.model_dump())
    _audit(db, company, user, "partner.create", {"odoo_id": record["id"], "role": body.role})
    db.commit()
    return record


@router.get("/products")
def products(company: Company = Depends(get_company)):
    return {"records": get_ops().list_products(company.odoo_company_id)}


@router.post("/products")
def create_product(
    body: ProductCreate,
    company: Company = Depends(get_company),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = get_ops().create_product(company.odoo_company_id, body.model_dump())
    _audit(db, company, user, "product.create", {"odoo_id": record["id"]})
    db.commit()
    return record


@router.get("/sales")
def sales(company: Company = Depends(get_company)):
    return {"records": get_ops().list_sales(company.odoo_company_id)}


@router.post("/sales")
def create_sale(
    body: OrderCreate,
    company: Company = Depends(get_company),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = get_ops().create_sale(company.odoo_company_id, body.model_dump())
    notified = notify_sale_created(db, company, record)
    _audit(db, company, user, "sale.create", {"odoo_id": record["id"], "name": record["name"]})
    db.commit()
    return {**record, "n8n_notified": notified}


@router.get("/purchases")
def purchases(company: Company = Depends(get_company)):
    return {"records": get_ops().list_purchases(company.odoo_company_id)}


@router.post("/purchases")
def create_purchase(
    body: OrderCreate,
    company: Company = Depends(get_company),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = get_ops().create_purchase(company.odoo_company_id, body.model_dump())
    _audit(db, company, user, "purchase.create", {"odoo_id": record["id"], "name": record["name"]})
    db.commit()
    return record


@router.get("/shipments")
def shipments(company: Company = Depends(get_company)):
    return {"records": get_ops().list_shipments(company.odoo_company_id)}


@router.post("/shipments")
def create_shipment(
    body: ShipmentCreate,
    company: Company = Depends(get_company),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = get_ops().create_shipment(company.odoo_company_id, body.model_dump())
    _audit(db, company, user, "shipment.create", {"odoo_id": record["id"], "name": record["name"]})
    db.commit()
    return record


@router.get("/shipments/{picking_id}/analysis")
def shipment_analysis(picking_id: int, company: Company = Depends(get_company), db: Session = Depends(get_db)):
    shipment = get_ops().get_shipment(company.odoo_company_id, picking_id)
    document_count = (
        db.query(Document)
        .filter(Document.company_id == company.id, Document.link_key.in_(_link_keys(shipment)))
        .count()
    )
    return analyze_shipment(shipment, document_count)


@router.get("/leads")
def leads(company: Company = Depends(get_company)):
    return {"records": get_ops().list_leads(company.odoo_company_id)}


@router.post("/leads")
def create_lead(
    body: LeadCreate,
    company: Company = Depends(get_company),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = get_ops().create_lead(company.odoo_company_id, body.model_dump())
    _audit(db, company, user, "lead.create", {"odoo_id": record["id"]})
    db.commit()
    return record


@router.get("/dashboard")
def dashboard(company: Company = Depends(get_company), db: Session = Depends(get_db)):
    snapshot = get_ops().dashboard(company.odoo_company_id)
    pending = db.query(AgentProposal).filter_by(company_id=company.id, status="pending").count()
    documents = db.query(Document).filter_by(company_id=company.id).count()
    return {
        "company": {"id": company.id, "name": company.name, "currency": company.currency, "country": company.country},
        "pending_approvals": pending,
        "documents": documents,
        "conflicts": _conflict_count(db, company),
        **snapshot,
    }


@router.get("/documents")
def list_documents(company: Company = Depends(get_company), db: Session = Depends(get_db)):
    rows = db.query(Document).filter_by(company_id=company.id).order_by(Document.id.desc()).limit(100).all()
    return {"records": [_document_dict(row) for row in rows]}


@router.post("/documents")
def upload_document(
    file: UploadFile = File(...),
    link_key: str = Form(""),
    company: Company = Depends(get_company),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    key = clean_link_key(link_key)
    _path, content_type, data = save_upload(company.id, file)
    extraction = extraction_for(file.filename or "upload", data, content_type)
    row = Document(
        company_id=company.id,
        original_name=(file.filename or "upload")[:255],
        stored_name=Path(_path).name,
        content_type=content_type,
        link_key=key,
        extracted_text=extraction.text,
        extraction_engine=extraction.engine,
        extraction_notes=extraction.notes,
        created_by=user.id,
    )
    db.add(row)
    db.flush()
    if extraction.text.strip():
        db.add(
            KnowledgeChunk(
                company_id=company.id,
                source_title=row.original_name,
                source_ref=f"document:{row.id}",
                content=extraction.text[:8000],
            )
        )
    _audit(db, company, user, "document.upload", {"document_id": row.id, "engine": extraction.engine})
    db.commit()
    db.refresh(row)
    return _document_dict(row)


@router.post("/documents/validate")
def validate(body: ValidateRequest, company: Company = Depends(get_company), db: Session = Depends(get_db)):
    key = clean_link_key(body.link_key)
    rows = db.query(Document).filter_by(company_id=company.id, link_key=key).order_by(Document.id).all()
    if len(rows) < 2:
        raise HTTPException(status_code=422, detail="Link at least two documents to this key before validation")
    report = validate_documents([{"id": row.id, "name": row.original_name, "text": row.extracted_text} for row in rows])
    amounts = sorted({amount for item in report["documents"] for amount in item["amounts"]})
    comparison = None
    try:
        order = get_ops().find_sale_by_name(company.odoo_company_id, key)
        if order:
            matched = amount_matches(amounts, order["amount_total"])
            comparison = {
                "sale_order": order["name"],
                "amount_total": order["amount_total"],
                "matches_extracted_amount": matched,
                "synthetic": order["synthetic"],
            }
            if amounts and not matched:
                report["mismatches"].append(
                    {
                        "type": "odoo_amount",
                        "detail": (
                            f"Extracted amounts {amounts} do not include the Odoo sale order total "
                            f"{float(order['amount_total']):.2f}."
                        ),
                    }
                )
                report["status"] = "conflict"
    except Exception as exc:
        from app.odoo_client import OdooError

        if isinstance(exc, OdooError):
            comparison = {"warning": exc.message}
        else:
            raise
    report["odoo_sale_order"] = comparison
    report["link_key"] = key
    return report


@router.post("/assistant/ask")
def ask(body: AskRequest, company: Company = Depends(get_company), db: Session = Depends(get_db)):
    chunks = search_chunks(db, company.id, body.question)
    return answer_question(chunks, body.question)


@router.post("/agents/shipment-review")
def review_shipment(
    body: ShipmentReviewRequest,
    company: Company = Depends(get_company),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    shipment = get_ops().get_shipment(company.odoo_company_id, body.picking_id)
    document_count = (
        db.query(Document)
        .filter(Document.company_id == company.id, Document.link_key.in_(_link_keys(shipment)))
        .count()
    )
    draft = build_shipment_proposal(shipment, document_count)
    analysis = analyze_shipment(shipment, document_count)
    if draft is None:
        return {"proposal": None, "analysis": analysis}
    proposal = AgentProposal(
        company_id=company.id,
        created_by=user.id,
        agent_name=draft["agent_name"],
        action_type=draft["action_type"],
        rationale=draft["rationale"],
        payload=draft["payload"],
        status="pending",
    )
    db.add(proposal)
    _audit(db, company, user, "agent.propose", {"picking_id": body.picking_id})
    db.commit()
    db.refresh(proposal)
    return {"proposal": _proposal_dict(proposal), "analysis": analysis}


@router.get("/agents/proposals")
def proposals(company: Company = Depends(get_company), db: Session = Depends(get_db)):
    rows = db.query(AgentProposal).filter_by(company_id=company.id).order_by(AgentProposal.id.desc()).limit(50).all()
    return {"records": [_proposal_dict(row) for row in rows]}


@router.post("/agents/proposals/{proposal_id}/decision")
def decide_proposal(
    proposal_id: int,
    body: DecisionRequest,
    company: Company = Depends(get_company),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    proposal = db.get(AgentProposal, proposal_id)
    if proposal is None or proposal.company_id != company.id:
        raise HTTPException(status_code=404, detail="Proposal not found")

    def executor(row: AgentProposal):
        if row.action_type != "post_picking_note":
            raise ProposalError("This action is not executable")
        return get_ops().post_picking_note(
            company.odoo_company_id,
            int(row.payload["picking_id"]),
            row.payload["note"],
        )

    try:
        apply_decision(proposal, body.decision, executor)
    except ProposalError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=exc.message) from exc
    proposal.decided_by = user.id
    proposal.decided_at = datetime.now(timezone.utc)
    _audit(db, company, user, f"agent.{body.decision}", {"proposal_id": proposal.id})
    db.commit()
    db.refresh(proposal)
    return _proposal_dict(proposal)


@router.get("/integrations/events")
def events(company: Company = Depends(get_company), db: Session = Depends(get_db)):
    rows = (
        db.query(IntegrationEvent)
        .filter_by(company_id=company.id)
        .order_by(IntegrationEvent.id.desc())
        .limit(50)
        .all()
    )
    return {
        "records": [
            {
                "id": row.id,
                "direction": row.direction,
                "event_type": row.event_type,
                "ok": row.ok,
                "detail": row.detail,
                "payload": row.payload,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in rows
        ]
    }


def _link_keys(shipment: dict) -> list[str]:
    keys = [shipment.get("name") or "", shipment.get("origin") or ""]
    return [key for key in keys if key]


def _conflict_count(db: Session, company: Company) -> int:
    rows = db.query(Document).filter(Document.company_id == company.id, Document.link_key != "").all()
    grouped: dict[str, list[Document]] = {}
    for row in rows:
        grouped.setdefault(row.link_key, []).append(row)
    conflicts = 0
    for group in grouped.values():
        if len(group) < 2:
            continue
        report = validate_documents([{"id": row.id, "name": row.original_name, "text": row.extracted_text} for row in group])
        if report["status"] == "conflict":
            conflicts += 1
    return conflicts
