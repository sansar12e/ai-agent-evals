"""Ask the agent a set of questions several times and save every run.

    GEMINI_API_KEY=... python3 run_test.py trial --runs 1
    GEMINI_API_KEY=... python3 run_test.py working --version v1
    GEMINI_API_KEY=... python3 run_test.py held_out --version v2      (final check only)

Each run is one line in results/<version>-<set>.jsonl. If the program stops, for example
at a rate limit, run the same command again: it skips the runs that are already saved.
"""
import argparse
import json
import random
import sys
from datetime import datetime
from pathlib import Path

import httpx
from google.genai import errors
from openpyxl import load_workbook

from agent import ACCOUNT_INSTRUCTION, INSTRUCTIONS, Agent
from hybrid_search import VectorSearch

HERE = Path(__file__).parent


def load_questions(name):
    """Return {question number: question}. The scoring rules are never given to the agent."""
    if name == "trial":  # 3 WixQA questions that are not in the test
        rows = json.loads((HERE / "wixqa-expert-questions.json").read_text(encoding="utf-8"))
        used = set(json.loads((HERE / "picked-rows.json").read_text()))
        free = [i for i in range(len(rows)) if i not in used]
        return {f"trial-{i}": rows[i]["question"] for i in sorted(random.Random(2026).sample(free, 3))}
    numbers = json.loads((HERE / "held-out.json").read_text())[
        "held_out" if name == "held_out" else "working_set"]
    sheet = load_workbook(HERE / "test-sheet.xlsx", read_only=True)["Test"]
    questions = {row[0]: row[1] for row in sheet.iter_rows(min_row=2, max_col=2, values_only=True)}
    return {n: questions[n] for n in numbers}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("set", choices=["trial", "working", "held_out"])
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--version", default="v1", choices=["v1", "v2", "v3"],
                        help="v1: BM25. v2: vectors. v3: vectors and the account instruction")
    args = parser.parse_args()

    output = HERE / "results" / f"{args.version}-{args.set}.jsonl"
    output.parent.mkdir(exist_ok=True)
    done = set()
    if output.exists():
        for line in output.read_text(encoding="utf-8").splitlines():
            saved = json.loads(line)
            done.add((saved["number"], saved["run"]))

    questions = load_questions(args.set)
    articles = HERE / "wixqa-help-articles.jsonl"
    agent = Agent(articles, search=None if args.version == "v1" else VectorSearch(articles),
                  instructions=INSTRUCTIONS + (ACCOUNT_INSTRUCTION if args.version == "v3" else ""))
    for run in range(1, args.runs + 1):
        for number, question in questions.items():
            if (number, run) in done:
                continue
            try:
                record = agent.answer(question)
            except (errors.APIError, httpx.TransportError) as error:
                sys.exit(f"Stopped at question {number}, run {run}: {error}\n"
                         "Finished runs are saved. Run the same command again to continue.")
            record = {"number": number, "run": run, "version": args.version,
                      "time": datetime.now().isoformat(timespec="seconds"), **record}
            with output.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
            print(f"run {run}, question {number}: {len(record['searches'])} searches, "
                  f"{record['requests']} requests, {record['stopped_because']}", flush=True)
    print(f"Saved in {output}")


if __name__ == "__main__":
    main()
