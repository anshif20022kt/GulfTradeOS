"""Company scope rules shared by the API and the Odoo read path."""


def visible_to_company(company_field, odoo_company_id: int) -> bool:
    """True for shared records and records owned by the active Odoo company."""
    if company_field in (False, None, "", 0):
        return True
    if isinstance(company_field, (list, tuple)):
        return bool(company_field) and company_field[0] == odoo_company_id
    return company_field == odoo_company_id


def filter_records(records: list[dict], odoo_company_id: int, field: str = "company_id") -> list[dict]:
    return [record for record in records if visible_to_company(record.get(field), odoo_company_id)]


def partner_domain(odoo_company_id: int, role: str | None = None) -> list:
    domain = [
        "&",
        "|",
        ("company_id", "=", odoo_company_id),
        ("company_id", "=", False),
    ]
    if role == "customer":
        domain.append(("customer_rank", ">", 0))
    elif role == "supplier":
        domain.append(("supplier_rank", ">", 0))
    else:
        domain.append(("id", ">", 0))
    return domain


def company_context(odoo_company_id: int) -> dict:
    return {
        "allowed_company_ids": [odoo_company_id],
        "company_id": odoo_company_id,
    }


def visible_chunk(chunk_company_id: int | None, active_company_id: int) -> bool:
    return chunk_company_id is None or chunk_company_id == active_company_id


def many2one_name(value) -> str:
    if isinstance(value, (list, tuple)) and len(value) > 1:
        return str(value[1])
    return ""


def many2one_id(value) -> int | None:
    if isinstance(value, (list, tuple)) and value:
        return int(value[0])
    if isinstance(value, int):
        return value
    return None


def is_synthetic(*values: object) -> bool:
    marker = "synthetic demo record"
    for value in values:
        if isinstance(value, str) and marker in value.lower():
            return True
    return False
