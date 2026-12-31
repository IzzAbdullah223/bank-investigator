"""Cut the UAE anti-money-laundering rules into searchable pieces and store them in Postgres.

Each piece is one article or section, so a quote can always point to its exact source and page.
Put the two PDFs in data/rules/ first. Run from the ai/ folder:  uv run python scripts/load_rules.py
"""

import re
import sys
from dataclasses import dataclass
from pathlib import Path

import psycopg
from dotenv import dotenv_values
from pypdf import PdfReader

sys.path.insert(0, ".")
from investigator.rules import embed_texts  # noqa: E402

MAX_CHARS = 1700  # the search model reads about 512 tokens at a time


@dataclass
class Source:
    key: str
    name: str
    url: str
    heading: re.Pattern  # a line that starts a new piece
    pages: range
    noise: re.Pattern  # page headers and footers


SOURCES = [
    Source("resolution-134-2025", "Cabinet Resolution No. 134 of 2025",
           "https://www.moj.gov.ae/assets/6b3e3bf7/cabinet-resolution-no-134-of-2025-regarding-the-executive-regulations-of-federal-decree-law-no-639053857268671601.aspx",
           re.compile(r"^(Article \(\d+\))()$"), range(68),
           re.compile(r"^(Cabinet Resolution of 2025 Regarding the Executive.*|Anti-Money Laundering, and Combating the Financing of Terrorism and Proliferation Financing|\d+)$")),
    Source("str-guidance", "Central Bank guidance on suspicious transaction reporting (June 2021)",
           "https://www.centralbank.ae/media/hrgcmalf/amlcft-guidance-for-licensed-financial-institutions-on-suspicious-transaction-reporting.pdf",
           re.compile(r"^((?:\d\.\d(?:\.\d)?|B\.\d+)\.?|Annex \d\.|[1-6]\.(?= (?:Introduction|Identification of|Procedures for|Timing of|Confidentiality|Handling)))\s+([A-Z].*)$"),
           range(3, 42),  # after the contents, and before a summary that repeats everything
           re.compile(r"^(CBUAE Classification: Public|Page \d+ of \d+)$")),
]


def read_lines(source: Source) -> list[tuple[int, str]]:
    pages = PdfReader(f"../data/rules/{source.key}.pdf").pages
    lines = []
    for index in source.pages:
        for line in pages[index].extract_text().splitlines():
            line = re.sub(r"\s+", " ", line).strip()
            if line and not source.noise.match(line):
                lines.append((index + 1, line))
    return lines


def split_long(lines: list[tuple[int, str]]) -> list[list[tuple[int, str]]]:
    """Split a long section before a new clause or bullet, so that sentences stay whole."""
    parts, size = [[]], 0
    for page, line in lines:
        starts_item = re.match(r"^(\d+\.|[a-z]\.|•|o |−|-|.{3,60}:)", line) or (parts[-1] and parts[-1][-1][1].endswith((".", ";")))
        if size + len(line) > MAX_CHARS or (size > MAX_CHARS * 0.6 and starts_item):
            parts.append([])
            size = 0
        parts[-1].append((page, line))
        size += len(line) + 1
    return [p for p in parts if p]


def pieces(source: Source) -> list[dict]:
    sections: list[tuple[str, str, list]] = []
    for page, line in read_lines(source):
        found = source.heading.match(line)
        if found:
            sections.append((found[1].rstrip("."), found[2], []))
        elif sections:
            sections[-1][2].append((page, line))
    result = []
    for label, title, lines in sections:
        for number, part in enumerate(split_long(lines), start=1):
            text = " ".join(line for _, line in part)
            if len(text) < 60:
                continue
            place = label if label.startswith(("Article", "Annex")) else f"Section {label}"
            result.append({
                "id": f"{source.key}/{label.replace('Article ', '').strip('()')}/{number}",
                "source": source.name, "url": f"{source.url}#page={part[0][0]}",
                "place": place, "title": title, "page": part[0][0], "body": text,
            })
    return result


def main() -> None:
    rows = [piece for source in SOURCES for piece in pieces(source)]
    assert len({r["id"] for r in rows}) == len(rows), "two pieces have the same id"
    if "--show" in sys.argv:
        for r in rows:
            print(r["id"], "p", r["page"], len(r["body"]), "|", r["title"], "|", r["body"][:110])
        return
    vectors = embed_texts([f"{r['place']} {r['title']}\n{r['body']}" for r in rows])
    with psycopg.connect(dotenv_values(".env")["DATABASE_URL"]) as conn, conn.cursor() as cur:
        cur.execute(Path("scripts/rules.sql").read_text())
        cur.executemany(
            """INSERT INTO rules (id, source, url, place, title, page, body, embedding)
               VALUES (%(id)s, %(source)s, %(url)s, %(place)s, %(title)s, %(page)s, %(body)s, %(embedding)s::vector)""",
            [r | {"embedding": str(v)} for r, v in zip(rows, vectors)])
    print("stored", len(rows), "pieces")


if __name__ == "__main__":
    main()
