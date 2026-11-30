from datetime import datetime, timezone

from app.odoo_client import OdooClient, OdooError
from app.scope import (
    company_context,
    filter_records,
    is_synthetic,
    many2one_id,
    many2one_name,
    partner_domain,
    visible_to_company,
)

SYNTHETIC_NOTE = (
    "Synthetic demo record created by the GulfTradeOS seed script. "
    "Not a real customer, supplier, product, or shipment."
)


class OdooOps:
    def __init__(self, client: OdooClient):
        self.client = client

    def execute(self, model: str, method: str, args: list, company_id: int | None = None, **kwargs):
        if company_id is not None:
            context = company_context(company_id)
            context.update(kwargs.pop("context", {}) or {})
            kwargs["context"] = context
        return self.client.execute(model, method, args, kwargs)

    def list_companies(self) -> list[dict]:
        rows = self.client.execute(
            "res.company",
            "search_read",
            [[]],
            {"fields": ["name", "currency_id", "country_id"], "order": "name"},
        )
        return [
            {
                "odoo_company_id": row["id"],
                "name": row["name"],
                "currency": many2one_name(row.get("currency_id")),
                "country": many2one_name(row.get("country_id")),
            }
            for row in rows
        ]

    def list_partners(self, company_id: int, role: str | None = None) -> list[dict]:
        rows = self.execute(
            "res.partner",
            "search_read",
            [partner_domain(company_id, role)],
            company_id,
            fields=["name", "email", "phone", "company_id", "customer_rank", "supplier_rank", "city", "country_id", "vat", "comment"],
            order="name",
            limit=200,
        )
        return [self._partner(row) for row in filter_records(rows, company_id)]

    def create_partner(self, company_id: int, payload: dict) -> dict:
        values = {
            "name": payload["name"],
            "email": payload.get("email") or False,
            "phone": payload.get("phone") or False,
            "city": payload.get("city") or False,
            "vat": payload.get("vat") or False,
            "company_id": company_id,
            "customer_rank": 1 if payload["role"] == "customer" else 0,
            "supplier_rank": 1 if payload["role"] == "supplier" else 0,
            "comment": payload.get("comment") or False,
        }
        record_id = self.execute("res.partner", "create", [values], company_id)
        return self._read_partner(company_id, record_id)

    def list_products(self, company_id: int) -> list[dict]:
        domain = ["|", ("company_id", "=", company_id), ("company_id", "=", False)]
        rows = self.execute(
            "product.product",
            "search_read",
            [domain],
            company_id,
            fields=["name", "default_code", "list_price", "standard_price", "type", "company_id", "description_sale", "uom_id"],
            order="name",
            limit=200,
        )
        return [self._product(row) for row in filter_records(rows, company_id)]

    def create_product(self, company_id: int, payload: dict) -> dict:
        values = {
            "name": payload["name"],
            "default_code": payload.get("sku") or False,
            "list_price": payload.get("list_price", 0),
            "standard_price": payload.get("cost", 0),
            "type": "consu",
            "company_id": company_id,
            "description_sale": payload.get("description") or False,
        }
        record_id = self.execute("product.product", "create", [values], company_id)
        return self._read_one(company_id, "product.product", record_id, self._product, ["name", "default_code", "list_price", "standard_price", "type", "company_id", "description_sale", "uom_id"])

    def list_sales(self, company_id: int) -> list[dict]:
        return self._list_orders("sale.order", company_id, "date_order")

    def create_sale(self, company_id: int, payload: dict) -> dict:
        values = {
            "partner_id": payload["partner_id"],
            "company_id": company_id,
            "client_order_ref": payload.get("reference") or False,
            "note": payload.get("note") or False,
            "order_line": [
                (0, 0, {
                    "product_id": line["product_id"],
                    "product_uom_qty": line["quantity"],
                    "price_unit": line["price_unit"],
                })
                for line in payload["lines"]
            ],
        }
        record_id = self.execute("sale.order", "create", [values], company_id)
        return self._read_order("sale.order", company_id, record_id)

    def list_purchases(self, company_id: int) -> list[dict]:
        return self._list_orders("purchase.order", company_id, "date_order")

    def create_purchase(self, company_id: int, payload: dict) -> dict:
        values = {
            "partner_id": payload["partner_id"],
            "company_id": company_id,
            "partner_ref": payload.get("reference") or False,
            "notes": payload.get("note") or False,
            "order_line": [
                (0, 0, {
                    "product_id": line["product_id"],
                    "product_qty": line["quantity"],
                    "price_unit": line["price_unit"],
                })
                for line in payload["lines"]
            ],
        }
        record_id = self.execute("purchase.order", "create", [values], company_id)
        return self._read_order("purchase.order", company_id, record_id)

    def list_shipments(self, company_id: int) -> list[dict]:
        rows = self.execute(
            "stock.picking",
            "search_read",
            [[("company_id", "=", company_id)]],
            company_id,
            fields=["name", "partner_id", "state", "scheduled_date", "origin", "company_id", "note", "picking_type_id"],
            order="scheduled_date desc",
            limit=200,
        )
        return [self._shipment(row) for row in filter_records(rows, company_id)]

    def get_shipment(self, company_id: int, picking_id: int) -> dict:
        return self._read_one(
            company_id,
            "stock.picking",
            picking_id,
            self._shipment,
            ["name", "partner_id", "state", "scheduled_date", "origin", "company_id", "note", "picking_type_id"],
        )

    def create_shipment(self, company_id: int, payload: dict) -> dict:
        picking_types = self.execute(
            "stock.picking.type",
            "search_read",
            [[("code", "=", "outgoing"), ("company_id", "=", company_id)]],
            company_id,
            fields=["default_location_src_id", "default_location_dest_id"],
            limit=1,
        )
        if not picking_types:
            from app.odoo_client import OdooError

            raise OdooError("This company has no outgoing shipment type in Odoo", status_code=422)
        picking_type = picking_types[0]
        source = many2one_id(picking_type.get("default_location_src_id"))
        destination = many2one_id(picking_type.get("default_location_dest_id"))
        product = self._read_one(
            company_id,
            "product.product",
            payload["product_id"],
            lambda row: row,
            ["name", "company_id", "uom_id"],
        )
        values = {
            "partner_id": payload["partner_id"],
            "picking_type_id": picking_type["id"],
            "location_id": source,
            "location_dest_id": destination,
            "company_id": company_id,
            "origin": payload.get("origin") or "GulfTradeOS",
            "note": payload.get("note") or False,
            "move_ids": [
                (0, 0, {
                    "name": product["name"],
                    "product_id": payload["product_id"],
                    "product_uom": many2one_id(product.get("uom_id")),
                    "product_uom_qty": payload["quantity"],
                    "location_id": source,
                    "location_dest_id": destination,
                    "company_id": company_id,
                })
            ],
        }
        record_id = self.execute("stock.picking", "create", [values], company_id)
        return self.get_shipment(company_id, record_id)

    def list_leads(self, company_id: int) -> list[dict]:
        rows = self.execute(
            "crm.lead",
            "search_read",
            [[("company_id", "=", company_id)]],
            company_id,
            fields=["name", "partner_id", "expected_revenue", "company_id", "stage_id", "description"],
            order="id desc",
            limit=100,
        )
        return [self._lead(row) for row in filter_records(rows, company_id)]

    def create_lead(self, company_id: int, payload: dict) -> dict:
        values = {
            "name": payload["name"],
            "partner_id": payload.get("partner_id") or False,
            "expected_revenue": payload.get("expected_revenue") or 0,
            "company_id": company_id,
            "type": "opportunity",
            "description": payload.get("description") or False,
        }
        record_id = self.execute("crm.lead", "create", [values], company_id)
        return self._read_one(
            company_id,
            "crm.lead",
            record_id,
            self._lead,
            ["name", "partner_id", "expected_revenue", "company_id", "stage_id", "description"],
        )

    def find_sale_by_name(self, company_id: int, name: str) -> dict | None:
        rows = self.execute(
            "sale.order",
            "search_read",
            [[("name", "=", name), ("company_id", "=", company_id)]],
            company_id,
            fields=["name", "partner_id", "state", "amount_total", "date_order", "company_id", "note", "client_order_ref"],
            limit=1,
        )
        rows = filter_records(rows, company_id)
        return self._order(rows[0]) if rows else None

    def post_picking_note(self, company_id: int, picking_id: int, note: str) -> dict:
        self.get_shipment(company_id, picking_id)
        self.execute(
            "stock.picking",
            "message_post",
            [[picking_id]],
            company_id,
            body=note,
            message_type="comment",
            subtype_xmlid="mail.mt_note",
        )
        return {"executed": True, "picking_id": picking_id}

    def dashboard(self, company_id: int) -> dict:
        sale_domain = [("company_id", "=", company_id)]
        purchase_domain = [("company_id", "=", company_id)]
        shipment_domain = [("company_id", "=", company_id)]
        return {
            "sales_by_state": self._state_counts("sale.order", company_id, sale_domain),
            "purchases_by_state": self._state_counts("purchase.order", company_id, purchase_domain),
            "shipments_by_state": self._state_counts("stock.picking", company_id, shipment_domain),
            "recent_sales": self.list_sales(company_id)[:5],
            "recent_shipments": self.list_shipments(company_id)[:5],
        }

    def _state_counts(self, model: str, company_id: int, domain: list) -> dict:
        try:
            groups = self.execute(model, "read_group", [domain, ["state"], ["state"]], company_id)
        except OdooError:
            groups = []
            for state in ("draft", "sent", "sale", "purchase", "done", "cancel", "assigned", "confirmed", "waiting"):
                count = self.execute(model, "search_count", [domain + [("state", "=", state)]], company_id)
                if count:
                    groups.append({"state": state, "__count": count})
        counts = {}
        for group in groups:
            state = group.get("state") or "unknown"
            counts[state] = group.get("state_count") or group.get("__count") or 0
        return counts

    def _list_orders(self, model: str, company_id: int, order_field: str) -> list[dict]:
        fields = ["name", "partner_id", "state", "amount_total", order_field, "company_id", "note", "client_order_ref"]
        if model == "purchase.order":
            fields = ["name", "partner_id", "state", "amount_total", order_field, "company_id", "notes", "partner_ref"]
        rows = self.execute(
            model,
            "search_read",
            [[("company_id", "=", company_id)]],
            company_id,
            fields=fields,
            order=f"{order_field} desc",
            limit=100,
        )
        return [self._order(row) for row in filter_records(rows, company_id)]

    def _read_order(self, model: str, company_id: int, record_id: int) -> dict:
        fields = ["name", "partner_id", "state", "amount_total", "date_order", "company_id", "note", "client_order_ref"]
        if model == "purchase.order":
            fields = ["name", "partner_id", "state", "amount_total", "date_order", "company_id", "notes", "partner_ref"]
        return self._read_one(company_id, model, record_id, self._order, fields)

    def _read_partner(self, company_id: int, record_id: int) -> dict:
        return self._read_one(
            company_id,
            "res.partner",
            record_id,
            self._partner,
            ["name", "email", "phone", "company_id", "customer_rank", "supplier_rank", "city", "country_id", "vat", "comment"],
        )

    def _read_one(self, company_id: int, model: str, record_id: int, serializer, fields: list[str]) -> dict:
        from app.odoo_client import OdooError

        rows = self.execute(model, "read", [[record_id]], company_id, fields=fields)
        if not rows or not visible_to_company(rows[0].get("company_id"), company_id):
            raise OdooError("Record is not visible for the active company", status_code=404)
        return serializer(rows[0])

    def _partner(self, row: dict) -> dict:
        company = row.get("company_id")
        return {
            "id": row["id"],
            "name": row.get("name"),
            "email": row.get("email") or "",
            "phone": row.get("phone") or "",
            "city": row.get("city") or "",
            "country": many2one_name(row.get("country_id")),
            "vat": row.get("vat") or "",
            "customer_rank": row.get("customer_rank") or 0,
            "supplier_rank": row.get("supplier_rank") or 0,
            "shared": not company,
            "company_name": many2one_name(company) if company else "Shared",
            "synthetic": is_synthetic(row.get("comment")),
        }

    def _product(self, row: dict) -> dict:
        company = row.get("company_id")
        return {
            "id": row["id"],
            "name": row.get("name"),
            "sku": row.get("default_code") or "",
            "list_price": row.get("list_price") or 0,
            "cost": row.get("standard_price") or 0,
            "type": row.get("type") or "",
            "unit": many2one_name(row.get("uom_id")),
            "shared": not company,
            "company_name": many2one_name(company) if company else "Shared",
            "synthetic": is_synthetic(row.get("description_sale")),
        }

    def _order(self, row: dict) -> dict:
        return {
            "id": row["id"],
            "name": row.get("name"),
            "partner_id": many2one_id(row.get("partner_id")),
            "partner_name": many2one_name(row.get("partner_id")),
            "state": row.get("state"),
            "amount_total": row.get("amount_total") or 0,
            "date": row.get("date_order") or "",
            "reference": row.get("client_order_ref") or row.get("partner_ref") or "",
            "synthetic": is_synthetic(row.get("note"), row.get("notes"), row.get("client_order_ref"), row.get("partner_ref")),
        }

    def _shipment(self, row: dict) -> dict:
        scheduled = row.get("scheduled_date") or ""
        late = False
        if scheduled and row.get("state") not in {"done", "cancel"}:
            try:
                when = datetime.fromisoformat(str(scheduled).replace(" ", "T").split(".")[0])
                if when.tzinfo is None:
                    when = when.replace(tzinfo=timezone.utc)
                late = when < datetime.now(timezone.utc)
            except ValueError:
                late = False
        return {
            "id": row["id"],
            "name": row.get("name"),
            "partner_name": many2one_name(row.get("partner_id")),
            "state": row.get("state"),
            "scheduled_date": scheduled,
            "origin": row.get("origin") or "",
            "operation": many2one_name(row.get("picking_type_id")),
            "late": late,
            "synthetic": is_synthetic(row.get("note"), row.get("origin")),
        }

    def _lead(self, row: dict) -> dict:
        return {
            "id": row["id"],
            "name": row.get("name"),
            "partner_name": many2one_name(row.get("partner_id")),
            "expected_revenue": row.get("expected_revenue") or 0,
            "stage": many2one_name(row.get("stage_id")),
            "synthetic": is_synthetic(row.get("description")),
        }
