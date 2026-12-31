"""Read the official UN and US (OFAC) sanctions lists from data/sanctions/. Only people, not companies.

  UN:   https://scsanctions.un.org/resources/xml/en/consolidated.xml     -> un.xml
  OFAC: https://www.treasury.gov/ofac/downloads/sdn.csv and alt.csv
"""

import csv
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from investigator.names import Listed

FOLDER = Path("../data/sanctions")


def texts(person: ET.Element, *paths: str) -> list[str]:
    return [" ".join(e.text.split()) for path in paths for e in person.findall(path) if e.text and e.text.strip()]


def read_un() -> list[tuple[Listed, str | None]]:
    """Every person, with the official Arabic (or other original) spelling kept apart, because our test needs it."""
    result = []
    for person in ET.parse(FOLDER / "un.xml").getroot().iter("INDIVIDUAL"):
        name = " ".join(texts(person, "FIRST_NAME", "SECOND_NAME", "THIRD_NAME", "FOURTH_NAME"))
        years = texts(person, "INDIVIDUAL_DATE_OF_BIRTH/YEAR") + [d[:4] for d in texts(person, "INDIVIDUAL_DATE_OF_BIRTH/DATE")]
        original = texts(person, "NAME_ORIGINAL_SCRIPT")
        result.append((Listed(
            id=texts(person, "REFERENCE_NUMBER")[0], list="UN", names=[name, *texts(person, "INDIVIDUAL_ALIAS/ALIAS_NAME")],
            birth_years=sorted({int(y) for y in years if y.isdigit()}), nationalities=texts(person, "NATIONALITY/VALUE"),
        ), original[0] if original else None))
    return result


def read_ofac() -> list[Listed]:
    def rows(file: str) -> list[list[str]]:
        with open(FOLDER / file, encoding="utf-8", errors="replace", newline="") as f:
            return [[cell.strip() for cell in row] for row in csv.reader(f)]

    people = {}
    for row in rows("sdn.csv"):
        if len(row) > 11 and row[2] == "individual":
            people[row[0]] = Listed(
                id=f"OFAC-{row[0]}", list="US (OFAC)", names=[row[1]],
                birth_years=sorted({int(y) for y in re.findall(r"DOB [^;]*?(\d{4})", row[11])}),
                nationalities=re.findall(r"nationality ([^;.]+)", row[11]))
    for row in rows("alt.csv"):
        if len(row) > 3 and row[0] in people:
            people[row[0]].names.append(row[3])
    return list(people.values())
