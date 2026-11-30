"""Runtime helpers that talk to the GulfTradeOS database and to Odoo."""

import logging
import time

from app.config import get_settings
from app.db import SessionLocal
from app.models import Company, KnowledgeChunk, Membership, User
from app.odoo_client import OdooClient, OdooError
from app.odoo_ops import OdooOps
from app.security import hash_password
from app.services.knowledge import KNOWLEDGE

logger = logging.getLogger("gulftradeos.bootstrap")
_client: OdooClient | None = None
_ops: OdooOps | None = None


def get_odoo() -> OdooClient:
    global _client
    if _client is None:
        settings = get_settings()
        _client = OdooClient(
            settings.odoo_url,
            settings.odoo_db,
            settings.odoo_username,
            settings.odoo_password,
            timeout=20,
        )
    return _client


def get_ops() -> OdooOps:
    global _ops
    if _ops is None:
        _ops = OdooOps(get_odoo())
    return _ops


def ensure_admin(db) -> User:
    settings = get_settings()
    email = settings.admin_email.strip().lower()
    user = db.query(User).filter_by(email=email).one_or_none()
    if user is None:
        user = User(
            email=email,
            full_name="GulfTradeOS owner",
            password_hash=hash_password(settings.admin_password),
            is_owner=True,
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        logger.info("Created owner user %s", email)
    return user


def ensure_knowledge(db) -> None:
    for item in KNOWLEDGE:
        exists = db.query(KnowledgeChunk).filter_by(source_ref=item["source_ref"]).one_or_none()
        if exists is None:
            db.add(
                KnowledgeChunk(
                    company_id=None,
                    source_title=item["source_title"],
                    source_ref=item["source_ref"],
                    content=item["content"],
                )
            )
    db.commit()


def sync_companies(db, owner: User) -> list[Company]:
    rows = get_ops().list_companies()
    companies = []
    for row in rows:
        company = db.query(Company).filter_by(odoo_company_id=row["odoo_company_id"]).one_or_none()
        if company is None:
            company = Company(
                odoo_company_id=row["odoo_company_id"],
                name=row["name"],
                currency=row["currency"],
                country=row["country"],
            )
            db.add(company)
            db.flush()
        else:
            company.name = row["name"]
            company.currency = row["currency"]
            company.country = row["country"]
        membership = db.query(Membership).filter_by(user_id=owner.id, company_id=company.id).one_or_none()
        if membership is None:
            db.add(Membership(user_id=owner.id, company_id=company.id, role="owner"))
        companies.append(company)
    db.commit()
    return companies


def sync_owner_companies() -> bool:
    with SessionLocal() as db:
        owner = db.query(User).filter_by(is_owner=True).order_by(User.id).first()
        if owner is None:
            return False
        sync_companies(db, owner)
        return True


def sync_until_ready() -> None:
    for attempt in range(1, 61):
        try:
            if sync_owner_companies():
                logger.info("Synchronized companies from Odoo")
                return
        except OdooError as exc:
            logger.info("Odoo is not ready for company sync (attempt %s): %s", attempt, exc.message)
        except Exception:
            logger.exception("Company sync failed")
        time.sleep(10)
    logger.warning("Stopped automatic company sync. Use Sync in the app after Odoo is ready.")
