"""Schema — field definitions and display names for the report. (No bugs here.)"""

FIELDS = {
    "revenue": "Revenue",
    "cost": "Cost",
    "units": "Units Sold",
}


def display_name(field: str) -> str:
    return FIELDS.get(field, field.replace("_", " ").title())
