"""Does the search find the right rule?  uv run python -m evals.rules_search   (free, no AI calls)

Everyday questions, each with the articles or sections that answer it. A question counts as found
when one of them is in the first 5 results.
"""

from investigator.db import query
from investigator.rules import search_by_meaning

R, G = "resolution-134-2025/", "str-guidance/"
QUESTIONS = {
    "How fast must a bank report a suspicious payment to the authorities?": [R + "18", G + "4.2", G + "4.6"],
    "Can we tell the customer that we reported them?": [R + "19", G + "5"],
    "How many days do we have to decide whether an alert is suspicious?": [G + "4.1", G + "4.6"],
    "How long do we have to keep records?": [R + "25", G + "6.4"],
    "Someone splits a large amount into many small transfers to avoid being noticed": [G + "B.13"],
    "Other people make payments on behalf of the real sender": [G + "B.14", G + "B.6"],
    "Money moves between several accounts for no economic reason": [G + "B.9"],
    "Switching money between currencies without a business reason": [G + "B.21"],
    "Is there a minimum amount before we must report?": [R + "18", G + "1.3.3"],
    "The customer does not answer our questions about a payment": [G + "4.1"],
    "Extra checks for politicians and their relatives": [R + "16"],
    "Should we report every alert just to be safe?": [G + "3.3.1"],
    "The payments do not fit what the customer said the account is for": [G + "B.16"],
    "Who in the bank decides whether to file a report?": [G + "2.2.1", R + "22", G + "4.1"],
    "What should the written story in a report contain?": [G + "3.2", G + "3.3"],
    "What happens to someone who fails to report?": [G + "1.3.1"],
    "Is an employee protected when they report in good faith?": [G + "1.3.2"],
    "How do we keep watching a customer after a report was filed?": [G + "4.3", G + "6.2"],
    "Which cases need attention within 24 hours?": [G + "4.4", G + "4.7", G + "4.2", G + "4.6"],
    "Should the bank close the account after reporting the customer?": [G + "6.2"],
    "When do we have to check who the customer really is?": [R + "6", R + "7", R + "9"],
    "Finding the real person who owns a company": [R + "10", R + "9"],
    "What proof do we need before we report?": [G + "1.3.3", R + "18"],
    "Can bank secrecy be a reason not to share information?": [R + "42", R + "18"],
}


# Two alternatives we tried. Both found fewer rules than search by meaning, so the app does not use them.


def search_by_words(question: str, limit: int) -> list[str]:
    # Any of the words may match; pieces with more of them, and rarer combinations, come first.
    rows = query(
        """SELECT id FROM rules, to_tsquery('english', (
             SELECT coalesce(string_agg(quote_literal(word), ' | '), '') FROM unnest(tsvector_to_array(to_tsvector('english', %s))) AS word)) AS wanted
           WHERE words @@ wanted ORDER BY ts_rank_cd(words, wanted, 1) DESC, id LIMIT %s""", (question, limit))
    return [r["id"] for r in rows]


def combine(*rankings: list[str]) -> list[str]:
    """Reciprocal rank fusion: a piece scores higher the nearer it is to the top of each list."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for place, id in enumerate(ranking):
            scores[id] = scores.get(id, 0) + 1 / (60 + place)
    return sorted(scores, key=lambda id: -scores[id])


def found(results: list[str], right: list[str], limit: int) -> bool:
    return any(id.rsplit("/", 1)[0] in right for id in results[:limit])


def main() -> None:
    scores = {name: {1: 0, 3: 0, 5: 0} for name in ("meaning", "words", "both")}
    for question, right in QUESTIONS.items():
        meaning, words = search_by_meaning(question, 20), search_by_words(question, 20)
        for name, results in (("meaning", meaning), ("words", words), ("both", combine(meaning, words))):
            for limit in scores[name]:
                scores[name][limit] += found(results, right, limit)
            if name == "meaning" and not found(results, right, 5):
                print("MISSED:", question, "| wanted", right, "| got", results[:5])
    for name, hits in scores.items():
        print(f"{name:8}", "  ".join(f"top {limit}: {n}/{len(QUESTIONS)}" for limit, n in hits.items()))


if __name__ == "__main__":
    main()
