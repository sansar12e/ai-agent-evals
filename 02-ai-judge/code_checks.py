"""Run two code checks on the marked answers from post 1 and compare them with the human marks.

    python3 code_checks.py path/to/wixqa-help-articles.jsonl

Too short:     the answer has fewer than 40 characters.
Invented link: the answer has a web address that isn't in the articles the agent found.

No AI model is used and nothing is sent anywhere. Saves results/code-checks.csv.
Get the articles file with 01-rag-support-agent/download_data.py.
"""
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

from load_answers import read_answers

MIN_CHARS = 40
MAX_ARTICLE_CHARS = 15000  # the agent saw only this much of each article (see agent.py in post 1)
RESULTS = Path(__file__).parent / "results" / "code-checks.csv"

# Anything after http:// or www., and bare addresses with a common ending, such as whatsmydns.net
LINK = re.compile(r"(?:https?://|www\.)[^\s()<>\[\]`\"'*]+"
                  r"|(?<![@\w.-])(?:[a-z0-9-]+\.)+(?:com|org|net|io|co)\b(?:/[^\s()<>\[\]`\"'*]*)?", re.I)


def find_links(text):
    """Return the web addresses in a text, without https://, www. or punctuation at the end."""
    links = (re.sub(r"^(https?://)?(www\.)?", "", link.lower()).rstrip(".,;:!?/") for link in LINK.findall(text))
    return sorted(set(links) - {""})


def too_short(answer):
    return len(answer.strip()) < MIN_CHARS


def invented_links(answer, articles):
    seen = " ".join(text[:MAX_ARTICLE_CHARS] for text in articles).lower()
    return [link for link in find_links(answer) if link not in seen]


def main(articles_path):
    with open(articles_path, encoding="utf-8") as f:
        contents = {a["id"]: a["contents"] for a in map(json.loads, f)}

    rows = []
    for a in read_answers():
        found = [contents[article["id"]] for search in a["searches"] for article in search["found"]]
        short, links = too_short(a["answer"]), invented_links(a["answer"], found)
        rows.append({"name": a["name"], "set": a["set"], "human_mark": a["mark"], "reason": a["reason"],
                     "characters": len(a["answer"].strip()), "links": " ".join(find_links(a["answer"])),
                     "too_short": "Fail" if short else "Pass", "invented_link": "Fail" if links else "Pass",
                     "code_checks": "Fail" if short or links else "Pass"})

    RESULTS.parent.mkdir(exist_ok=True)
    with open(RESULTS, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)

    for check in ("too_short", "invented_link", "code_checks"):
        print(f"\n{check}")
        for name in ("first-36", "set-aside-14"):
            group = [r for r in rows if r["set"] == name]
            total = Counter(r["human_mark"] for r in group)
            failed = Counter(r["human_mark"] for r in group if r[check] == "Fail")
            print(f"  {name}: caught {failed['Fail']} of {total['Fail']} failures, "
                  f"wrongly failed {failed['Pass']} of {total['Pass']} good answers, "
                  f"failed {failed['Unsure']} of {total['Unsure']} unsure")

    print("\nFailed by code:")
    for r in rows:
        if r["code_checks"] == "Fail":
            print(f"  {r['name']}: marked {r['human_mark']} ({r['reason']})")
    print("\nFailures that code missed:")
    missed = Counter(r["reason"].split(":")[0] for r in rows if r["human_mark"] == "Fail" and r["code_checks"] == "Pass")
    for reason, count in missed.most_common():
        print(f"  {count} {reason}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python3 code_checks.py path/to/wixqa-help-articles.jsonl")
    main(sys.argv[1])
