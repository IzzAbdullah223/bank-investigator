import pytest

from investigator import screening
from investigator.names import Listed, NameIndex, compare_details, sounds

FILLER = [Listed(f"X{i}", "test", [n]) for i, n in enumerate(["Mohammed Ali Hassan", "Ahmed Omar Saleh", "Carlos Rivera Lopez", "Ivan Petrov"])]


@pytest.mark.parametrize("spellings", [
    ["محمد", "Mohammed", "Muhammad", "Mohamed"],
    ["عبد الرحمن", "عبدالرحمن", "Abdul Rahman", "Abdurrahman", "Abd al-Rahman", "Abdelrahman"],
    ["عبدالله", "عبد الله", "Abdullah", "Abdallah"],
    ["نور الدين", "Nureddin", "Nour al-Din", "Noureddine"],
    ["خالد الهاشمي", "Khaled Al-Hashimi", "Khalid Alhashimi", "خَالِد ٱلْهَاشِمِيّ"],
    ["جمال", "Jamal", "Gamal", "Djamel"],
])
def test_one_name_many_spellings(spellings):
    assert len({tuple(sounds(s)) for s in spellings}) == 1


def test_finds_a_person_across_alphabets():
    index = NameIndex([*FILLER, Listed("T1", "test", ["YUSUF SHAREEF AL-QANDEEL"])])
    assert index.search("يوسف شريف القنديل")[0][1].id == "T1"


def test_one_shared_common_name_is_not_a_match():
    index = NameIndex([*FILLER, Listed("T1", "test", ["Mohammed Zubairi"])])
    assert index.search("Mohammed Al-Marjan") == []


def test_birth_year_and_nationality():
    person = Listed("T1", "test", ["A B"], [1970, 1972], ["Oman"])
    assert compare_details(person, 1990, "Oman") == "different birth year"
    assert compare_details(person, 1973, "Egypt") == "same birth year"
    assert compare_details(Listed("T2", "test", ["A B"]), 1973, "Egypt") == "nothing rules it out"


def test_only_a_match_that_is_not_ruled_out_needs_a_person(monkeypatch):
    index = NameIndex([*FILLER, Listed("T1", "test", ["YUSUF SHAREEF AL-QANDEEL"], [1950])])
    monkeypatch.setattr(screening, "index", lambda: index)
    customer = {"name_en": "Yousef Sharif Al-Qandil", "name_ar": "يوسف شريف القنديل", "nationality": "Oman"}
    same, younger = screening.screen(customer | {"birth_year": 1950}), screening.screen(customer | {"birth_year": 1990})
    assert [m["id"] for m in same["matches"]] == [m["id"] for m in younger["matches"]] == ["T1"]
    assert same["needs_a_person"] and not younger["needs_a_person"]
