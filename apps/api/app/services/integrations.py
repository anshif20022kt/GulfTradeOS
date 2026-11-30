import logging

import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Company, IntegrationEvent

logger = logging.getLogger("gulftradeos.n8n")


def record_event(db: Session, company_id: int | None, direction: str, event_type: str, payload: dict, ok: bool, detail: str) -> IntegrationEvent:
    event = IntegrationEvent(
        company_id=company_id,
        direction=direction,
        event_type=event_type,
        payload=payload,
        ok=ok,
        detail=detail[:500],
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def notify_sale_created(db: Session, company: Company, order: dict) -> bool:
    settings = get_settings()
    payload = {
        "event_type": "sale.order.created",
        "company_odoo_id": company.odoo_company_id,
        "company_name": company.name,
        "order": {
            "id": order["id"],
            "name": order["name"],
            "amount_total": order["amount_total"],
            "state": order["state"],
            "synthetic": order["synthetic"],
        },
    }
    if not settings.n8n_webhook_url:
        record_event(db, company.id, "outbound", "sale.order.created", payload, False, "N8N_WEBHOOK_URL is not set")
        return False
    try:
        response = httpx.post(settings.n8n_webhook_url, json=payload, timeout=10)
        response.raise_for_status()
        record_event(db, company.id, "outbound", "sale.order.created", payload, True, f"HTTP {response.status_code}")
        return True
    except httpx.HTTPError as exc:
        logger.info("n8n webhook was not accepted: %s", exc.__class__.__name__)
        record_event(db, company.id, "outbound", "sale.order.created", payload, False, exc.__class__.__name__)
        return False
