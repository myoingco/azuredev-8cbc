# guided-ui/prompts_schema.py
GUIDED_INPUTS = {
    "title": "Compliance Check – Guided Selections",
    "steps": [
        {
            "id": "sector",
            "type": "choice",
            "label": "Select sector",
            "options": ["NHS", "Non-Healthcare"],
            "helperText": "Pick the sector for compliance validation.",
            "required": True
        },
        {
            "id": "reportType",
            "type": "choice",
            "label": "Select report type",
            "optionsBySector": {
                "NHS": ["Anti Bribery", "Anti Fraud", "AML", "Code of Conduct", "Commercial Sponsorhsip", "CHC", "Constitution", "Financial Redress", "Disciplinary", "DOI", "Expenses", "Gifts and Hospitality", "IT", "Managing Sickness Absence", "Recruitment", "Risk Management", "PHB", "Procurement", "Salary Overpayment", "SFIs SOs", "Supplier Bank Account", "Overseas", "WB", "Toil"],
                "Non-Healthcare": ["Anti Bribery", "Anti Fraud", "AML", "Code of Conduct", "Disciplinary", "DOI", "Expenses", "Financial Regulations", "Fraud Response Plan", "Gifts and Hospitality", "Recruitment", "Procurement", "WB"]
            },
            "helperText": "Please select the relevant report.",
            "required": True
        },
        {
            "id": "file",
            "type": "file",
            "label": "Upload the document to assess",
            "accept": [".pdf", ".docx", ".txt"],
            "maxSizeMB": 25,
            "required": True
        }
        
    ]
}