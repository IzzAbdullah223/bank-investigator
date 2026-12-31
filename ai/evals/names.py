"""Does the name check find people across alphabets?  uv run python -m evals.names   (free)

The UN list gives official Arabic spellings for hundreds of people. We search with the Arabic name, while the
index only knows the English ones. Half of them were used to build the matching ("dev"), the other half only to test it.
Innocent names are made-up combinations of common names, to see how many false alarms there are.
"""

import random
import re
import sys

from rapidfuzz import fuzz

sys.path.insert(0, "scripts")
from investigator.names import ARABIC, NameIndex, compare_details  # noqa: E402
from sanctions import read_ofac, read_un  # noqa: E402

FIRST = "Mohammed Ahmed Ali Omar Khalid Hassan Yousef Ibrahim Saeed Hamad Rashid Sultan Faisal Majid Tariq Nasser Fatima Aisha Mariam Noura Layla Huda Salma Reem Rajesh Priya Imran Bilal Maria John".split()
FAMILY = ("Al-Mansoori Al-Hashimi Al-Marzooqi Al-Suwaidi Al-Ketbi Al-Shamsi Al-Nuaimi Haddad Khoury Nasrallah Sharma Patel Khan Malik Qureshi "
          "Santos Reyes Smith Al-Zaabi Al-Mazrouei Darwish Mansour Saleh Fernandes Nair Iqbal Al-Dhaheri Barakat Shaheen Najjar").split()


def letter_by_letter(name: str) -> str:
    return "".join(ARABIC.get(c, " " if c.isspace() else "") for c in name)


def main() -> None:
    un = read_un()
    index = NameIndex([person for person, _ in un] + read_ofac())
    pairs = [(person, original) for person, original in un if original and re.search("[\u0600-\u06ff]", original)]
    random.Random(1).shuffle(pairs)
    half = len(pairs) // 2
    print(f"{len(index.people):,} listed people, {len(index.names):,} names, {len(pairs)} with an official Arabic spelling")
    for label, group in (("dev", pairs[:half]), ("test", pairs[half:])):
        found = simple = 0
        for person, original in group:
            hit = any(p.id == person.id for _, p, _ in index.search(original, limit=20))
            found += hit
            simple += any(fuzz.token_sort_ratio(letter_by_letter(original), n.lower()) >= 80 for n in person.names)
            if label == "dev" and not hit and "--misses" in sys.argv:
                print("   missed", original, "|", person.names[:3])
        print(f"{label}: found {found}/{len(group)} ({found / len(group):.0%})   letter-by-letter spelling: {simple}/{len(group)}")
    rng = random.Random(2)
    innocent = sorted({f"{' '.join(rng.sample(FIRST, 2))} {rng.choice(FAMILY)}" for _ in range(1000)})
    alarms = [(n, index.search(n, limit=20)) for n in innocent]
    after_birth_year = sum(any(compare_details(p, rng.randint(1950, 2004), "") != "different birth year" for _, p, _ in hits) for _, hits in alarms)
    print(f"made-up innocent names: {sum(bool(a) for _, a in alarms)}/{len(innocent)} look like a listed name, {after_birth_year} also after comparing birth years")
    if "--misses" in sys.argv:
        for name, hits in [a for a in alarms if a[1]][:12]:
            print("   alarm", name, "->", hits[0][0], hits[0][2])


if __name__ == "__main__":
    main()
