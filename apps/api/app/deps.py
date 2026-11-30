from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Company, Membership, User
from app.security import decode_token


def get_current_user(authorization: str = Header(""), db: Session = Depends(get_db)) -> User:
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token")
    payload = decode_token(authorization.split(" ", 1)[1].strip())
    user = db.get(User, int(payload["sub"]))
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="User is not active")
    return user


def get_company(
    company_id: int,
    x_company_id: int = Header(alias="X-Company-Id"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Company:
    if x_company_id != company_id:
        raise HTTPException(status_code=403, detail="Active company does not match the request")
    membership = db.query(Membership).filter_by(user_id=user.id, company_id=company_id).one_or_none()
    if membership is None:
        raise HTTPException(status_code=403, detail="You do not have access to this company")
    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(status_code=404, detail="Company not found")
    return company
