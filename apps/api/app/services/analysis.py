from app.services.llm import complete, llm_configured


def analyze_shipment(shipment: dict, document_count: int) -> dict:
    findings = []
    state = shipment.get("state") or "unknown"
    if state not in {"done", "cancel"} and document_count == 0:
        findings.append({"code": "missing_documents", "detail": "No documents are linked to this shipment."})
    if not shipment.get("partner_name"):
        findings.append({"code": "missing_consignee", "detail": "No consignee is set on this shipment."})
    if shipment.get("late"):
        findings.append({"code": "late", "detail": "The scheduled date is in the past and the shipment is not done."})
    if not findings:
        findings.append({"code": "clear", "detail": "The local rules did not find a shipment exception."})
    facts = (
        f"Shipment {shipment.get('name')} state {state}. "
        f"Consignee: {shipment.get('partner_name') or 'none'}. "
        f"Scheduled: {shipment.get('scheduled_date') or 'none'}. "
        f"Linked documents: {document_count}. "
        f"Findings: {'; '.join(item['detail'] for item in findings)}"
    )
    narrative = complete(
        "You write a short trade-operations note from the supplied facts only. Do not invent documents, amounts, or locations.",
        facts,
    )
    return {
        "engine": "openai" if narrative and llm_configured() else "local_rules",
        "llm_configured": llm_configured(),
        "findings": findings,
        "narrative": narrative or " ".join(item["detail"] for item in findings),
        "shipment": {
            "id": shipment.get("id"),
            "name": shipment.get("name"),
            "state": state,
            "synthetic": shipment.get("synthetic", False),
        },
    }
