"""Check a customer against the sanctions lists. Plain code: it only says "possible match", and a person decides."""

from functools import lru_cache

from .db import query
from .names import Listed, NameIndex, compare_details


@lru_cache(maxsize=1)
def index() -> NameIndex:
    return NameIndex([Listed(**row) for row in query("SELECT id, list, names, birth_years, nationalities FROM listed_people")])


def screen(customer: dict) -> dict:
    """Search with both spellings of the name and keep the better score for each listed person."""
    best: dict[str, dict] = {}
    for name in (customer["name_ar"], customer["name_en"]):
        for score, person, listed_name in index().search(name, limit=50):
            if score > best.get(person.id, {"score": 0})["score"]:
                best[person.id] = {
                    "score": score, "id": person.id, "list": person.list, "listed_name": listed_name, "birth_years": person.birth_years,
                    "nationalities": person.nationalities, "details": compare_details(person, customer["birth_year"], customer["nationality"]),
                }
    matches = sorted(best.values(), key=lambda m: -m["score"])
    return {"entries_checked": sum(not p.id.startswith("DEMO") for p in index().people), "matches": matches, "needs_a_person": any(m["details"] != "different birth year" for m in matches)}
