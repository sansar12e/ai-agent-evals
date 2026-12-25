"""Ask an AI judge to mark the answers from post 1.

    python3 run_judge.py v1 trial --only v1-24-1 v1-49-1          a few answers from the first 36 questions
    python3 run_judge.py v1 run-1                                 the first 36 questions
    python3 run_judge.py v1 final-1 --set set-aside-14            final check only
    python3 run_judge.py v1 trial --only v1-24-1 --show           print what would be sent, send nothing

The judge gets judge-instructions-<version>.txt, the question, the rule and the answer. It never gets the
human mark, the reason or the agent's version. Needs GEMINI_API_KEY. Requests cost money.
Marks go to results/judge-<version>-<label>.jsonl. Run the same command again to continue after a stop.
"""
import argparse
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import httpx
from google import genai
from google.genai import errors, types

from load_answers import read_answers

HERE = Path(__file__).parent
MODEL = "gemini-3.8-flash"
WORKERS = 12
# Dollars per million tokens, input and output (thinking counts as output). The price doubles on 1 January 2027.
PRICE = (0.75, 3.75) if datetime.now(timezone.utc).year < 2027 else (1.50, 7.50)
FORMAT = types.Schema(type="OBJECT", required=["reason", "mark"], property_ordering=["reason", "mark"], properties={
    "reason": types.Schema(type="STRING", description="One sentence"),
    "mark": types.Schema(type="STRING", enum=["Pass", "Fail", "Unsure"])})


def judge_input(a):
    must, must_not = (a[k].replace("[AI draft] ", "") for k in ("must_say", "must_not_say"))
    return (f"Question:\n{a['question']}\n\nRule: a correct answer must say:\n{must}\n\n"
            f"Rule: a correct answer must NOT say:\n{must_not}\n\nAnswer to check:\n{a['answer']}")


def ask(client, instructions, a):
    config = types.GenerateContentConfig(system_instruction=instructions, response_mime_type="application/json",
                                         response_schema=FORMAT)
    for attempt in range(4):
        try:
            response = client.models.generate_content(model=MODEL, contents=judge_input(a), config=config)
            break
        except (errors.APIError, httpx.TransportError) as error:
            if attempt == 3 or getattr(error, "code", 503) not in (429, 500, 502, 503, 504):
                raise
            time.sleep(10 * (attempt + 1))
    usage = response.usage_metadata
    tokens = {"input_tokens": usage.prompt_token_count or 0, "output_tokens": usage.candidates_token_count or 0,
              "thinking_tokens": usage.thoughts_token_count or 0}
    cost = (tokens["input_tokens"] * PRICE[0]
            + (tokens["output_tokens"] + tokens["thinking_tokens"]) * PRICE[1]) / 1_000_000
    result = json.loads(response.text)
    return {"name": a["name"], "judge_mark": result["mark"], "judge_reason": result["reason"], "model": MODEL,
            **tokens, "cost": round(cost, 6), "time": datetime.now().isoformat(timespec="seconds")}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("version", help="which instructions, for example v1")
    parser.add_argument("label", help="a name for this run, for example trial or run-1")
    parser.add_argument("--set", default="first-36", choices=["first-36", "set-aside-14"])
    parser.add_argument("--only", nargs="+", metavar="NAME")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()

    instructions = (HERE / f"judge-instructions-{args.version}.txt").read_text(encoding="utf-8").strip()
    answers = [a for a in read_answers() if a["set"] == args.set and (not args.only or a["name"] in args.only)]
    if args.only and len(answers) != len(args.only):
        sys.exit(f"Some of those answers aren't in {args.set}.")
    if args.show:
        for a in answers:
            print(f"===== {a['name']} (the name isn't sent)\n{judge_input(a)}\n")
        return

    output = HERE / "results" / f"judge-{args.version}-{args.label}.jsonl"
    output.parent.mkdir(exist_ok=True)
    saved = [json.loads(line) for line in output.open(encoding="utf-8")] if output.exists() else []
    done = {r["name"] for r in saved}
    client, lock = genai.Client(http_options=types.HttpOptions(timeout=120_000)), threading.Lock()

    def mark(a):
        row = ask(client, instructions, a)
        with lock, output.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row

    problems = []
    with ThreadPoolExecutor(WORKERS) as pool:
        jobs = {a["name"]: pool.submit(mark, a) for a in answers if a["name"] not in done}
        for name, job in jobs.items():
            try:
                saved.append(job.result())
            except Exception as error:  # keep the other marks and report this one
                problems.append(f"{name}: {str(error)[:200]}")
    print(f"{len(saved)} marks saved in {output.name}. Total cost ${sum(r['cost'] for r in saved):.4f}")
    if problems:
        sys.exit("Not marked:\n" + "\n".join(problems))


if __name__ == "__main__":
    main()
