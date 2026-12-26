"""What a law is about: fixed tags that a person gives through the API.

They have nothing to do with the political axes (`axes.py`), and never enter an analysis or a
visitor's results. A new value also needs a migration, for the rule in the database.
"""

import enum


class Domain(str, enum.Enum):
    description: str

    def __new__(cls, value: str, description: str):
        member = str.__new__(cls, value)
        member._value_ = value
        member.description = description
        return member

    finance = "finance", "budget, taxes, banks"
    commerce = "commerce", "business, consumers, trade"
    social = "social", "welfare, benefits, work"
    health = "health", "health"
    education = "education", "schools, universities, culture"
    justice = "justice", "courts, criminal and civil law"
    security = "security", "army, police, emergencies"
    interior = "interior", "local government, planning, citizenship"


MOST_DOMAINS = 3


def domains_payload() -> list[dict]:
    return [{"key": domain.value, "description": domain.description} for domain in Domain]
