import time

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.bootstrap import sync_companies
from app.config import get_settings
from app.db import SessionLocal, database_ready, get_db
from app.deps import get_current_user
from app.models import Company, Membership, User
from app.odoo_client import OdooClient, OdooError
from app.schemas import LoginRequest, N8nEvent, UserCreate
from app.security import create_token, hash_password, secret_matches, verify_password
from app.services.integrations import record_event

router = APIRouter()
_login_attempts: dict[str, list[float]] = {}


def _limited(ip: str) -> bool:
    now = time.time()
    recent = [stamp for stamp in _login_attempts.get(ip, []) if now - stamp < 60]
    if len(recent) >= 10:
        _login_attempts[ip] = recent
        return True
    recent.append(now)
    _login_attempts[ip] = recent
    return False


def company_dict(company: Company) -> dict:
    return {
        "id": company.id,
        "odoo_company_id": company.odoo_company_id,
        "name": company.name,
        "currency": company.currency,
        "country": company.country,
    }


@router.get("/live")
def live():
    return {"status": "live"}


@router.get("/health")
def health():
    db_ok = False
    odoo_ok = False
    odoo_error = None
    odoo_version = None
    try:
        with SessionLocal() as session:
            database_ready(session)
        db_ok = True
    except Exception:
        db_ok = False
    client = None
    try:
        # A short timeout keeps /health from hanging when Odoo is still starting.
        settings = get_settings()
        client = OdooClient(
            settings.odoo_url,
            settings.odoo_db,
            settings.odoo_username,
            settings.odoo_password,
            timeout=5,
        )
        version = client.ping()
        client.uid()
        odoo_ok = True
        odoo_version = version.get("server_version")
    except OdooError as exc:
        odoo_error = exc.message
    finally:
        if client is not None:
            client.close()
    body = {
        "status": "ok" if db_ok and odoo_ok else "degraded",
        "app_database": db_ok,
        "odoo": odoo_ok,
        "odoo_error": odoo_error,
        "odoo_version": odoo_version,
    }
    return JSONResponse(status_code=200 if db_ok and odoo_ok else 503, content=body)


@router.post("/api/auth/login")
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)):
    if _limited(request.client.host if request.client else "unknown"):
        raise HTTPException(status_code=429, detail="Too many login attempts. Wait a minute and try again.")
    user = db.query(User).filter_by(email=body.email.strip().lower()).one_or_none()
    if user is None or not user.is_active or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Email or password is incorrect")
    return {
        "token": create_token(user.id, user.email),
        "user": {"id": user.id, "email": user.email, "full_name": user.full_name, "is_owner": user.is_owner},
    }


@router.get("/api/auth/me")
def me(user: User = Depends(get_current_user)):
    return {"id": user.id, "email": user.email, "full_name": user.full_name, "is_owner": user.is_owner}


@router.get("/api/companies")
def list_companies(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    warning = None
    if user.is_owner:
        try:
            sync_companies(db, user)
        except OdooError as exc:
            warning = exc.message
    rows = (
        db.query(Company)
        .join(Membership, Membership.company_id == Company.id)
        .filter(Membership.user_id == user.id)
        .order_by(Company.name)
        .all()
    )
    return {"companies": [company_dict(row) for row in rows], "sync_warning": warning}


@router.post("/api/companies/sync")
def sync(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not user.is_owner:
        raise HTTPException(status_code=403, detail="Only the owner can synchronize companies")
    try:
        rows = sync_companies(db, user)
    except OdooError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return {"companies": [company_dict(row) for row in rows]}


@router.get("/api/users")
def list_users(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not user.is_owner:
        raise HTTPException(status_code=403, detail="Only the owner can list users")
    users = db.query(User).order_by(User.email).all()
    memberships = db.query(Membership).all()
    by_user: dict[int, list[int]] = {}
    for membership in memberships:
        by_user.setdefault(membership.user_id, []).append(membership.company_id)
    return {
        "users": [
            {
                "id": row.id,
                "email": row.email,
                "full_name": row.full_name,
                "is_owner": row.is_owner,
                "is_active": row.is_active,
                "company_ids": by_user.get(row.id, []),
            }
            for row in users
        ]
    }


@router.post("/api/users")
def create_user(body: UserCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not user.is_owner:
        raise HTTPException(status_code=403, detail="Only the owner can create users")
    if body.role != "operator":
        raise HTTPException(status_code=422, detail="New users are created as operators")
    email = body.email.strip().lower()
    if db.query(User).filter_by(email=email).one_or_none():
        raise HTTPException(status_code=409, detail="A user with this email already exists")
    companies = db.query(Company).filter(Company.id.in_(body.company_ids)).all()
    if len(companies) != len(set(body.company_ids)) or not companies:
        raise HTTPException(status_code=422, detail="Choose at least one synchronized company")
    created = User(
        email=email,
        full_name=body.full_name.strip(),
        password_hash=hash_password(body.password),
        is_owner=False,
        is_active=True,
    )
    db.add(created)
    db.flush()
    for company in companies:
        db.add(Membership(user_id=created.id, company_id=company.id, role="operator"))
    db.commit()
    return {"id": created.id, "email": created.email, "company_ids": [company.id for company in companies]}


@router.post("/api/integrations/n8n/events")
def n8n_inbound(body: N8nEvent, x_n8n_secret: str = Header(default=""), db: Session = Depends(get_db)):
    settings = get_settings()
    if not secret_matches(x_n8n_secret, settings.n8n_inbound_secret):
        raise HTTPException(status_code=401, detail="Invalid n8n secret")
    if body.company_odoo_id is None:
        raise HTTPException(status_code=422, detail="company_odoo_id is required")
    company = db.query(Company).filter_by(odoo_company_id=body.company_odoo_id).one_or_none()
    if company is None:
        raise HTTPException(status_code=404, detail="Company is not synchronized")
    event = record_event(db, company.id, "inbound", body.event_type, body.payload, True, "accepted")
    return {"id": event.id, "ok": True}
