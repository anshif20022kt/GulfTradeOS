from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str
    password: str


class UserCreate(BaseModel):
    email: str
    full_name: str
    password: str = Field(min_length=10)
    company_ids: list[int]
    role: str = "operator"


class PartnerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    role: str
    email: str = ""
    phone: str = ""
    city: str = ""
    vat: str = ""
    comment: str = ""


class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    sku: str = ""
    list_price: float = 0
    cost: float = 0
    description: str = ""


class OrderLine(BaseModel):
    product_id: int
    quantity: float = Field(gt=0)
    price_unit: float = Field(ge=0)


class OrderCreate(BaseModel):
    partner_id: int
    lines: list[OrderLine] = Field(min_length=1)
    reference: str = ""
    note: str = ""


class ShipmentCreate(BaseModel):
    partner_id: int
    product_id: int
    quantity: float = Field(gt=0)
    origin: str = ""
    note: str = ""


class LeadCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    partner_id: int | None = None
    expected_revenue: float = 0
    description: str = ""


class ValidateRequest(BaseModel):
    link_key: str = Field(min_length=1, max_length=80)


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=500)


class ShipmentReviewRequest(BaseModel):
    picking_id: int


class DecisionRequest(BaseModel):
    decision: str


class N8nEvent(BaseModel):
    event_type: str = Field(min_length=1, max_length=128)
    company_odoo_id: int | None = None
    payload: dict = Field(default_factory=dict)
