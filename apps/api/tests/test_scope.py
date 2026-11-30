from app.odoo_ops import OdooOps
from app.scope import filter_records, partner_domain, visible_chunk, visible_to_company


def test_shared_and_foreign_company_visibility():
    assert visible_to_company(False, 7) is True
    assert visible_to_company(None, 7) is True
    assert visible_to_company([7, "Gulf Cedar Trading LLC"], 7) is True
    assert visible_to_company([8, "Desert Route Logistics LLC"], 7) is False


def test_partner_domain_keeps_shared_records_and_role():
    domain = partner_domain(7, "customer")
    assert domain[0] == "&"
    assert domain[1] == "|"
    assert ("company_id", "=", 7) in domain
    assert ("company_id", "=", False) in domain
    assert ("customer_rank", ">", 0) in domain


def test_filter_records_drops_other_company():
    records = [
        {"id": 1, "company_id": [7, "Cedar"]},
        {"id": 2, "company_id": False},
        {"id": 3, "company_id": [8, "Route"]},
    ]
    kept = [row["id"] for row in filter_records(records, 7)]
    assert kept == [1, 2]


def test_list_partners_applies_company_context_and_labels_shared():
    class FakeClient:
        def __init__(self):
            self.kwargs = None

        def execute(self, model, method, args, kwargs=None):
            self.kwargs = kwargs
            return [
                _partner(1, "Cedar Customer", [7, "Gulf Cedar Trading LLC"]),
                _partner(2, "GCC Lane Broker", False),
                _partner(3, "Route Customer", [8, "Desert Route Logistics LLC"]),
            ]

    client = FakeClient()
    rows = OdooOps(client).list_partners(7, "customer")
    assert [row["name"] for row in rows] == ["Cedar Customer", "GCC Lane Broker"]
    assert rows[1]["shared"] is True
    assert rows[0]["shared"] is False
    assert client.kwargs["context"]["allowed_company_ids"] == [7]


def test_knowledge_chunks_from_another_company_are_hidden():
    assert visible_chunk(None, 4) is True
    assert visible_chunk(4, 4) is True
    assert visible_chunk(9, 4) is False


def _partner(record_id, name, company):
    return {
        "id": record_id,
        "name": name,
        "email": False,
        "phone": False,
        "company_id": company,
        "customer_rank": 1,
        "supplier_rank": 0,
        "city": False,
        "country_id": False,
        "vat": False,
        "comment": "Synthetic demo record created by the GulfTradeOS seed script.",
    }
