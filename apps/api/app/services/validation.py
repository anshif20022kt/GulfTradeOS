import re

AMOUNT_RE = re.compile(
    r"\b(?:AED|USD|EUR|GBP)\s*([0-9]{1,3}(?:,[0-9]{3})*(?:\.[0-9]{2})?|[0-9]+(?:\.[0-9]{2})?)\b",
    re.IGNORECASE,
)
REF_RE = re.compile(r"\b(?:INV|SO|PO|BL)[-/ ]?[A-Z0-9]+\b", re.IGNORECASE)
CONTAINER_RE = re.compile(r"\b[A-Z]{4}\d{7}\b")


def _money(raw: str) -> str:
    return f"{float(raw.replace(',', '')):.2f}"


def extract_facts(text: str) -> dict:
    amounts = sorted({_money(match) for match in AMOUNT_RE.findall(text or "")})
    references = sorted({match.upper().replace(" ", "").replace("/", "-") for match in REF_RE.findall(text or "")})
    containers = sorted(set(CONTAINER_RE.findall((text or "").upper())))
    return {"amounts": amounts, "references": references, "containers": containers}


def validate_documents(documents: list[dict]) -> dict:
    """documents items need id, name, and text. Conflicts are contradictions, not missing fields."""
    facts = []
    for document in documents:
        extracted = extract_facts(document.get("text") or "")
        facts.append({"id": document.get("id"), "name": document.get("name"), **extracted})

    mismatches = []
    mismatches.extend(_contradictions(facts, "amounts", "amount"))
    mismatches.extend(_contradictions(facts, "containers", "container"))
    invoice_facts = []
    for fact in facts:
        invoices = [ref for ref in fact["references"] if ref.startswith("INV")]
        invoice_facts.append({**fact, "invoices": invoices})
    mismatches.extend(_contradictions(invoice_facts, "invoices", "invoice_reference"))
    return {
        "status": "conflict" if mismatches else "consistent",
        "documents": facts,
        "mismatches": mismatches,
        "engine": "rules",
    }


def _contradictions(facts: list[dict], key: str, label: str) -> list[dict]:
    present = [fact for fact in facts if fact.get(key)]
    if len(present) < 2:
        return []
    unique = {tuple(fact[key]) for fact in present}
    if len(unique) <= 1:
        return []
    return [
        {
            "type": label,
            "detail": f"Documents disagree on {label.replace('_', ' ')}.",
            "values": [
                {"document_id": fact["id"], "name": fact["name"], "values": fact[key]}
                for fact in present
            ],
        }
    ]


def amount_matches(extracted_amounts: list[str], total: float) -> bool:
    if not extracted_amounts:
        return False
    target = f"{float(total):.2f}"
    return target in extracted_amounts
