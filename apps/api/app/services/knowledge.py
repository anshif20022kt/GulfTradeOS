KNOWLEDGE = [
    {
        "source_ref": "guide:companies",
        "source_title": "GulfTradeOS company switching",
        "content": (
            "GulfTradeOS keeps a separate application database from Odoo. "
            "Odoo remains the system of record for companies, contacts, products, "
            "sales orders, purchase orders, and shipments. A user only sees companies "
            "assigned on their membership. The active company is sent with every business "
            "request, and Odoo is called with that company in allowed_company_ids. "
            "A contact with no company in Odoo is shared and is labeled shared."
        ),
    },
    {
        "source_ref": "guide:incoterms",
        "source_title": "Incoterms used in trade operations",
        "content": (
            "EXW means Ex Works: the seller makes goods available at their premises. "
            "FOB means Free On Board: the seller delivers goods on board the vessel at the named port. "
            "CIF means Cost, Insurance and Freight: the seller pays cost, insurance, and freight to the destination port. "
            "These are short operational definitions of the public Incoterms rules, not a legal opinion."
        ),
    },
    {
        "source_ref": "guide:engines",
        "source_title": "How GulfTradeOS labels analysis",
        "content": (
            "Shipment analysis uses a local rules engine unless OPENAI_API_KEY is configured. "
            "The rules engine flags missing documents, a missing consignee, and a past scheduled date. "
            "The knowledge assistant quotes retrieved passages and cites the source title. "
            "It uses an external language model only when an API key is configured. "
            "Agents may draft a note on a shipment, but Odoo is not changed until a person approves the proposal."
        ),
    },
    {
        "source_ref": "guide:documents",
        "source_title": "Document checks",
        "content": (
            "Upload a PDF, text file, or image and group files with the same link key, "
            "such as a sale order name. PDF text is extracted with pypdf. "
            "Images are read with Tesseract OCR when the API image includes it. "
            "Cross-document validation reports contradictions in amounts, invoice references, and container numbers. "
            "When the link key matches a sale order name, the extracted amount is compared with the Odoo total."
        ),
    },
]
