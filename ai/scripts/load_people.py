"""Load the sanctions lists, and give every alert a made-up customer.

Run from the ai/ folder, after prepare_data.py:  uv run python scripts/load_people.py
"""

import json
import random
import sys
from pathlib import Path

import psycopg
from dotenv import dotenv_values

sys.path.insert(0, ".")
from investigator.names import Listed, NameIndex, compare_details  # noqa: E402
from sanctions import read_ofac, read_un  # noqa: E402

GIVEN = [("Omar", "عمر"), ("Khalid", "خالد"), ("Yousef", "يوسف"), ("Hamad", "حمد"), ("Saeed", "سعيد"), ("Rashid", "راشد"), ("Majid", "ماجد"),
         ("Tariq", "طارق"), ("Noura", "نورة"), ("Mariam", "مريم"), ("Layla", "ليلى"), ("Huda", "هدى"), ("Reem", "ريم"), ("Salma", "سلمى"),
         ("Karim", "كريم"), ("Sami", "سامي"), ("Ziad", "زياد"), ("Dana", "دانة"), ("Faris", "فارس"), ("Hind", "هند")]
FATHER = [("Abdulrahman", "عبدالرحمن"), ("Ibrahim", "إبراهيم"), ("Jamal", "جمال"), ("Nabil", "نبيل"), ("Mustafa", "مصطفى"), ("Adel", "عادل"),
          ("Suhail", "سهيل"), ("Ghanim", "غانم"), ("Walid", "وليد"), ("Anwar", "أنور")]
# Family names that we invented or that are plain words, so that nobody real is meant.
FAMILY = [("Al-Marjan", "المرجان"), ("Al-Sidrah", "السدرة"), ("Al-Fanar", "الفنار"), ("Al-Barjeel", "البرجيل"), ("Al-Nakhla", "النخلة"),
          ("Al-Wadi", "الوادي"), ("Al-Zumurrud", "الزمرد"), ("Al-Sahel", "الساحل"), ("Al-Ghadeer", "الغدير"), ("Al-Mishkat", "المشكاة")]
NATIONALITIES = ["United Arab Emirates", "United Arab Emirates", "Jordan", "Egypt", "Lebanon", "Oman", "Bahrain", "Morocco"]
BUSINESSES = ["General trading", "Building materials", "Restaurant group", "Freight and logistics", "Car parts", "Interior design",
              "Medical supplies", "Travel agency", "Software services", "Textiles", "Real estate services", "Event management"]

# Invented listed people, to show what a match looks like without connecting anybody real to this demo.
DEMO_LISTED = [
    Listed("DEMO-001", "Demo list (made up)", ["KHALEEL MURTADA AL-QANDEEL", "Khalil Mortada Qandil"], [1971], ["Unknown"]),
    Listed("DEMO-002", "Demo list (made up)", ["SHAHEEN IDREES AL-YAQOUT"], [1949], ["Unknown"]),
]
DEMO_CUSTOMERS = {  # alert -> customer
    57: ("Khalil Murtadha Al-Qandil", "خليل مرتضى القنديل", 1971, "Jordan"),  # same name, same birth year
    44: ("Shahin Idris Al-Yaqoot", "شاهين إدريس الياقوت", 1984, "Oman"),  # same name, but 35 years younger
}


def main() -> None:
    listed = [person for person, _ in read_un()] + read_ofac() + DEMO_LISTED
    index = NameIndex(listed)
    alerts = sorted(json.loads(Path("evals/answers.json").read_text()), key=lambda a: a["account"])  # the answers are not used
    rng = random.Random(11)
    customers, used = [], set()
    for alert in alerts:
        while True:
            parts = rng.choice(GIVEN), rng.choice(FATHER), rng.choice(FAMILY)
            name_en, name_ar = (" ".join(p[i] for p in parts) for i in (0, 1))
            year, nationality = rng.randint(1955, 1998), rng.choice(NATIONALITIES)
            if alert["alert_id"] in DEMO_CUSTOMERS:
                name_en, name_ar, year, nationality = DEMO_CUSTOMERS[alert["alert_id"]]
                break
            # A made-up customer must never look like a real listed person of the same age.
            clash = any(compare_details(p, year, nationality) != "different birth year" for _, p, _ in index.search(name_ar, limit=50) + index.search(name_en, limit=50))
            if name_en not in used and not clash:
                break
        used.add(name_en)
        customers.append((alert["account"], name_en, name_ar, year, nationality, rng.choice(BUSINESSES), rng.randint(max(2004, year + 21), 2021)))
    with psycopg.connect(dotenv_values(".env")["DATABASE_URL"]) as conn, conn.cursor() as cur:
        cur.execute(Path("scripts/people.sql").read_text())
        with cur.copy("COPY listed_people (id, list, names, birth_years, nationalities) FROM STDIN") as copy:
            for p in listed:
                copy.write_row((p.id, p.list, p.names, p.birth_years, p.nationalities))
        cur.executemany("INSERT INTO customers VALUES (%s, %s, %s, %s, %s, %s, %s)", customers)
    print(f"loaded {len(listed):,} listed people and {len(customers)} made-up customers")


if __name__ == "__main__":
    main()
