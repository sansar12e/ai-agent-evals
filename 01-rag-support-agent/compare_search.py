"""Compare three ways to search, without asking the agent anything.

    GEMINI_API_KEY=... python3 compare_search.py

It repeats the searches that the version 1 agent made for the WixQA questions in the working
set, and checks how often each method finds the expert's articles. No held-out questions.
"""
import json
from pathlib import Path

from agent import ARTICLES_PER_SEARCH
from hybrid_search import HybridSearch

HERE = Path(__file__).parent


def main(search=None):
    search = search or HybridSearch(HERE / "wixqa-help-articles.jsonl")
    rows = json.loads((HERE / "wixqa-expert-questions.json").read_text(encoding="utf-8"))
    picked = json.loads((HERE / "picked-rows.json").read_text())
    held_out = set(json.loads((HERE / "held-out.json").read_text())["held_out"])
    records = [json.loads(line) for line in
               (HERE / "results" / "v1-working.jsonl").read_text(encoding="utf-8").splitlines()]
    records = [r for r in records if r["number"] <= len(picked)]
    assert not held_out & {r["number"] for r in records}
    search.prepare([s["query"] for r in records for s in r["searches"]])

    methods = {"BM25": search.bm25_ranking, "Vectors": search.vector_ranking, "Hybrid": search.hybrid_ranking}
    results = {}
    for name, ranking in methods.items():
        for r in records:
            expert = {search.number_of[i] for i in rows[picked[r["number"] - 1]]["article_ids"]}
            found = set()
            for s in r["searches"]:
                top = ranking(s["query"], ARTICLES_PER_SEARCH)
                if name == "BM25":  # must give exactly what the agent saw in version 1
                    assert [search.articles[n]["id"] for n in top] == [f["id"] for f in s["found"]]
                found.update(top)
            results[name, r["number"], r["run"]] = (bool(expert & found), expert <= found)

    print(f"{len(records)} answers, top {ARTICLES_PER_SEARCH} articles for each search")
    for name in methods:
        mine = [v for k, v in results.items() if k[0] == name]
        print(f"{name:8} at least one expert article: {sum(a for a, _ in mine)}   all of them: {sum(b for _, b in mine)}")

    print("\nRuns where at least one expert article was found (only questions where the methods differ)")
    print("Question  " + "  ".join(methods))
    for number in sorted({r["number"] for r in records}):
        counts = [sum(v[0] for k, v in results.items() if k[:2] == (name, number)) for name in methods]
        if len(set(counts)) > 1:
            print(f"{number:8}  " + "  ".join(f"{c:>{len(n)}}" for c, n in zip(counts, methods)))


if __name__ == "__main__":
    main()
