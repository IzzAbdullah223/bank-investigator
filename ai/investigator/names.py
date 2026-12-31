"""Match a customer's name with sanctions lists, in Arabic and in English. Plain code, no AI:
a legal check must give the same answer every time, and an AI must never be the one that clears somebody.

The idea: Arabic does not write short vowels, and the same name has many English spellings.
So both are reduced to the consonants you hear:  محمد, Mohammed, Muhammad and Mohamed all become "mhmd".
"""

import math
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from rapidfuzz import fuzz, process

ARABIC = {}
for sound, letters in {
    "b": "بپ", "t": "تطثټ", "g": "جغچژگ", "h": "حخهھۀ", "d": "دضډ", "z": "ذزظ", "r": "رړ", "s": "سصښ", "x": "ش",
    "f": "فڤ", "k": "قكک", "l": "ل", "m": "م", "n": "نڼں", "w": "وؤ", "y": "يىیېئۍے", "a": "اأإآٱعء", "": "ة",
}.items():
    ARABIC |= dict.fromkeys(letters, sound)

ENGLISH = [("dj", "g"), ("sh", "x"), ("ch", "x"), ("kh", "h"), ("gh", "g"), ("th", "t"), ("dh", "z"), ("ph", "f"), ("ck", "k"),
           ("ce", "se"), ("ci", "si"), ("q", "k"), ("c", "k"), ("j", "g"), ("v", "f"), ("p", "b")]
SMALL_WORDS = {"al", "el", "ul", "il", "ad", "ar", "as", "ash", "at", "az", "an", "ur", "us", "bin", "ibn", "ben", "bn", "bint", "abu", "abou", "abo",
               "ould", "ال", "آل", "بن", "ابن", "بنت", "أبو", "ابو", "أبي", "ابي", "ولد"}
ENDINGS = re.compile(r"(\w{3,}?)(?:([ua]ll?ah?)|(?:uddin|udd?ine?|edd?ine?|add?in|aldin|uldin))")  # Sanaullah, Nureddine
SAME_WORD = 75  # how alike two consonant words must be, out of 100
SHORTER_COUNTS = 0.3  # lists often have more parts of a name than the bank does
POSSIBLE_MATCH = 0.75


def words(name: str) -> list[str]:
    name = unicodedata.normalize("NFKC", name).lower()
    name = "".join(c for c in unicodedata.normalize("NFD", name) if not unicodedata.combining(c) or c in "\u0653\u0654\u0655")
    name = unicodedata.normalize("NFC", name).replace("ـ", "").replace("ٱ", "ا").replace("'", "").replace("’", "").replace("`", "").replace("‘", "")
    result = []
    for word in re.findall(r"[^\W\d_]+", name):
        if word in SMALL_WORDS:
            continue
        # Abdullah, and "Abd al-..." names that are written as one word
        if re.fullmatch(r"abd[aeiou]l+ah?|عبدالله|عبداللہ", word):
            result += ["abd", "allah"]
        elif (joined := re.fullmatch(r"abd(?:[aeiou](?:l|r(?=r)|s(?=s)|n(?=n)|z(?=z)|d(?=d))?|(?=[^aeiou]))(\w{3,})|عبدال(\w{2,})", word)):
            result += ["abd", joined[1] or joined[2]]
        elif re.fullmatch(r"abd[aeiou]?[lr]?", word):
            result.append("abd")
        elif word == "ishaq" or re.fullmatch(r"[ie]sha+[qk]", word):
            result.append("ishak")
        elif (ending := ENDINGS.fullmatch(word)):
            result += [ending[1], "allah" if ending[2] else "din"]
        else:
            attached = re.fullmatch(r"(?:al|el|e(?=ss|dd|zz|nn|rr|tt))([^aeiouly]\w{4,})|(?:ال|ابو|أبو)(\w{3,})", word)  # Alhashimi, Essaadi, الهاشمي
            result.append((attached[1] or attached[2]) if attached else word)
    return result


def sound(word: str) -> str:
    """The consonants of one word. A first vowel is kept as "a", and a first w or y stays."""
    if re.search("[\u0600-\u06ff]", word):
        word = re.sub("(?<=..)[هہ]$", "", word)
        heard = "".join(ARABIC.get(c, "") for c in word)
    else:
        if word == "ishak":
            return "ashk"  # here "sh" is two sounds: s and h
        for spelling, letter in ENGLISH:
            word = word.replace(spelling, letter)
        heard = re.sub(r"[eiou]", "a", re.sub(r"(?<=..)h$", "", word))
    heard = re.sub(r"(.)\1+", r"\1", heard)
    return heard[:1] + re.sub("[awy]", "", heard[1:])


def sounds(name: str) -> list[str]:
    return [s for s in dict.fromkeys(sound(w) for w in words(name)) if s]


@dataclass
class Listed:
    id: str
    list: str
    names: list[str]
    birth_years: list[int] = field(default_factory=list)
    nationalities: list[str] = field(default_factory=list)


class NameIndex:
    """All listed names, prepared once so that a search takes a moment."""

    def __init__(self, people: list[Listed]) -> None:
        self.people = people
        self.names = [(person, name, parts) for person in people for name in dict.fromkeys(person.names) if len(parts := sounds(name)) >= 2]
        counts = Counter(s for _, _, parts in self.names for s in parts)
        # Rare words say more: sharing "Mohammed" means little, sharing an unusual family name means a lot.
        self.weight = {s: math.log(len(self.names) / n) + 1 for s, n in counts.items()}
        self.typical = sum(self.weight[s] for _, _, parts in self.names for s in parts) / max(1, sum(len(parts) for _, _, parts in self.names))
        self.vocabulary = list(counts)
        self.where = defaultdict(list)
        for number, (_, _, parts) in enumerate(self.names):
            for s in parts:
                self.where[s].append(number)

    def search(self, name: str, at_least: float = POSSIBLE_MATCH, limit: int = 5) -> list[tuple[float, Listed, str]]:
        asked = sounds(name)
        alike: dict[int, list[tuple[float, str, str]]] = defaultdict(list)  # listed name -> pairs of similar words
        unknown = self.typical  # a word no list has says something, but not everything: it may just be another spelling
        for mine in asked:
            for theirs, score, _ in process.extract(mine, self.vocabulary, scorer=fuzz.ratio, score_cutoff=SAME_WORD, limit=None):
                if min(len(mine), len(theirs)) <= 2 and mine != theirs:
                    continue
                for number in self.where[theirs]:
                    alike[number].append((score / 100, mine, theirs))
        weight = {s: self.weight.get(s, unknown) for s in asked}
        best: dict[str, tuple[float, Listed, str]] = {}
        for number, pairs in alike.items():
            person, listed_name, parts = self.names[number]
            matched, used_mine, used_theirs = 0.0, set(), set()
            for score, mine, theirs in sorted(pairs, reverse=True):
                if mine not in used_mine and theirs not in used_theirs:
                    used_mine.add(mine)
                    used_theirs.add(theirs)
                    matched += score * min(weight[mine], self.weight[theirs])
            if len(used_mine) < 2:
                continue
            totals = sorted((sum(weight.values()), sum(self.weight[s] for s in parts)))
            total = min(1.0, SHORTER_COUNTS * matched / totals[0] + (1 - SHORTER_COUNTS) * matched / totals[1])
            if total >= at_least and total > best.get(person.id, (0,))[0]:
                best[person.id] = (round(total, 3), person, listed_name)
        return sorted(best.values(), key=lambda found: (-found[0], found[1].id))[:limit]


def compare_details(person: Listed, birth_year: int, nationality: str) -> str:
    """What the other facts say. Even "different" is only advice: a person confirms it."""
    if person.birth_years and all(abs(year - birth_year) > 1 for year in person.birth_years):
        return "different birth year"
    if person.birth_years:
        return "same birth year"
    if person.nationalities and nationality.lower() not in [n.lower() for n in person.nationalities]:
        return "different nationality"
    return "nothing rules it out"
