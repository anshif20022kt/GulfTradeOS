from app.services.validation import amount_matches, extract_facts, validate_documents


def test_extracts_amounts_references_and_containers():
    facts = extract_facts("Invoice INV-100 for AED 1,250.50 container MSCU1234567 and SO-9")
    assert facts["amounts"] == ["1250.50"]
    assert "INV-100" in facts["references"]
    assert "SO-9" in facts["references"]
    assert facts["containers"] == ["MSCU1234567"]


def test_matching_documents_are_consistent():
    report = validate_documents(
        [
            {"id": 1, "name": "a.txt", "text": "INV-100 AED 80.00"},
            {"id": 2, "name": "b.txt", "text": "Confirmed INV-100 total AED 80.00"},
        ]
    )
    assert report["status"] == "consistent"
    assert report["mismatches"] == []


def test_conflicting_amounts_and_invoices_are_reported():
    report = validate_documents(
        [
            {"id": 1, "name": "a.txt", "text": "INV-100 AED 80.00"},
            {"id": 2, "name": "b.txt", "text": "INV-200 AED 90.00"},
        ]
    )
    assert report["status"] == "conflict"
    kinds = {item["type"] for item in report["mismatches"]}
    assert "amount" in kinds
    assert "invoice_reference" in kinds


def test_odoo_total_match():
    assert amount_matches(["80.00", "5.00"], 80) is True
    assert amount_matches(["80.00"], 90) is False
    assert amount_matches([], 80) is False
