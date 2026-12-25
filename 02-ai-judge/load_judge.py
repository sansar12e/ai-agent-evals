"""Add the judge's marks and reasons to the answers already in Langfuse, next to the human marks.

    python3 load_judge.py --check              read the files, send nothing
    python3 load_judge.py --only v3-21-1       the judge's marks for one answer (version-question-run)
    python3 load_judge.py                      all 576 marks

Needs LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY and LANGFUSE_BASE_URL, except with --check.
Run load_answers.py first. Each mark always gets the same ID and time, so a second run adds no copies.
"""
import argparse
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from load_answers import make_id, read_answers

RESULTS = Path(__file__).parent / "results"
RUNS = {"run-1": "first-36", "final-1": "set-aside-14", "final-2": "set-aside-14", "final-3": "set-aside-14"}


def read_marks():
    """Return every judge mark with its score name. Stop if a run doesn't cover its whole question set."""
    names = {}
    for a in read_answers():
        names.setdefault(a["set"], set()).add(a["name"])
    marks = []
    for run, question_set in RUNS.items():
        rows = [json.loads(line) for line in (RESULTS / f"judge-v1-{run}.jsonl").open(encoding="utf-8")]
        if len(rows) != len(names[question_set]) or {r["name"] for r in rows} != names[question_set]:
            sys.exit(f"judge-v1-{run}.jsonl doesn't match the answers in {question_set}")
        marks += [{**r, "score": "judge_v1_" + run.replace("-", "_")} for r in rows]
    return marks


def send(marks):
    from langfuse import get_client

    langfuse = get_client()
    for m in marks:
        langfuse.create_score(
            trace_id=make_id(m["name"], 32), observation_id=make_id(m["name"], 16),
            score_id=make_id(f"{m['name']}/{m['score']}", 32), name=m["score"], value=m["judge_mark"],
            data_type="CATEGORICAL", comment=m["judge_reason"], timestamp=datetime.fromisoformat(m["time"]).astimezone())
    langfuse.flush()
    print(f"Sent {len(marks)} judge marks.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--only", metavar="NAME")
    args = parser.parse_args()
    found = read_marks()
    if args.only:
        found = [m for m in found if m["name"] == args.only] or sys.exit("That answer doesn't exist.")
    print(f"{len(found)} judge marks: {dict(Counter(m['score'] for m in found))}")
    if not args.check:
        send(found)
