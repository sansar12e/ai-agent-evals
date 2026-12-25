"""Load the marked answers from post 1 into Langfuse: question, searches, answer and human mark.

    python3 load_answers.py --check               read and match the files, send nothing
    python3 load_answers.py --only v3-44-2        send one answer (version-question-run)
    python3 load_answers.py                       send all 408

Needs LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY and LANGFUSE_BASE_URL, except with --check.
IDs are made from the version, question and run, so each answer always gets the same ID.
"""
import argparse
import hashlib
import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from openpyxl import load_workbook

POST_1 = Path(__file__).parent.parent / "01-rag-support-agent" / "results"
# Langfuse updates a score only if both its ID and time match. With a fixed time, a second run adds no copies.
LOADED = datetime(2026, 12, 24, 13, 0, tzinfo=timezone.utc)


def make_id(text, length):
    return hashlib.sha256(f"post-2/{text}".encode()).hexdigest()[:length]


def sheet_rows(name):
    sheet = load_workbook(POST_1 / name, read_only=True)["Marking"]
    return [row for row in sheet.iter_rows(min_row=2, values_only=True) if row[0] is not None]


def read_answers():
    """Return every answer with its mark. Stop if a mark doesn't match its answer."""
    marks = {}
    for version in ("v1", "v2", "v3"):
        for row in sheet_rows(f"{version}-working-marking.xlsx"):
            marks[version, int(row[0]), int(row[1])] = row
    key = json.loads((POST_1 / "final-check-key.json").read_text())
    for row in sheet_rows("final-check-marking.xlsx"):
        for version, run in key[row[0]]:  # identical answers were marked once
            marks[version, int(row[1]), int(run)] = row

    answers = []
    for name, question_set in (("v1-working", "first-36"), ("v2-working", "first-36"), ("v3-working", "first-36"),
                               ("v1-held_out", "set-aside-14"), ("v3-held_out", "set-aside-14")):
        for line in (POST_1 / f"{name}.jsonl").read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            row = marks.pop((record["version"], record["number"], record["run"]))
            if " ".join(str(row[3]).split()) != " ".join(record["answer"].split()):
                sys.exit(f"The sheet and the log differ: {name}, question {record['number']}, run {record['run']}")
            answers.append({**record, "name": f"{record['version']}-{record['number']}-{record['run']}",
                            "set": question_set, "must_say": row[4] or "", "must_not_say": row[5] or "",
                            "mark": row[6], "reason": row[7] or ""})
    if marks:
        sys.exit(f"{len(marks)} marks have no answer: {list(marks)[:5]}")
    return answers


def send(answers):
    from langfuse import get_client
    from opentelemetry import trace
    from opentelemetry.context import Context
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SpanExportResult
    from opentelemetry.sdk.trace.id_generator import RandomIdGenerator

    class FixedIds(RandomIdGenerator):
        trace_id = span_id = None

        def generate_trace_id(self):
            return int(self.trace_id, 16)

        def generate_span_id(self):
            return int(self.span_id, 16)

    ids = FixedIds()
    tracer = TracerProvider(id_generator=ids).get_tracer("load-answers")
    exporter = OTLPSpanExporter(
        endpoint=os.environ["LANGFUSE_BASE_URL"] + "/api/public/otel/v1/traces",
        headers={"Authorization": "Bearer " + os.environ["LANGFUSE_SECRET_KEY"],
                 "langfuse-project-id": os.environ["LANGFUSE_PUBLIC_KEY"],
                 "x-langfuse-ingestion-version": "4"})

    spans = []
    for a in answers:
        # Post 1 saved only the time when each answer was finished, so durations are not known.
        when = int(datetime.fromisoformat(a["time"]).astimezone().timestamp() * 1_000_000_000)
        common = {"langfuse.trace.name": f"question {a['number']}", "langfuse.version": a["version"],
                  "langfuse.trace.tags": [a["version"], a["set"]]}
        ids.trace_id, ids.span_id = make_id(a["name"], 32), make_id(a["name"], 16)
        root = tracer.start_span("support-agent", context=Context(), start_time=when, attributes={
            **common, "langfuse.internal.is_app_root": True, "langfuse.observation.type": "agent",
            "langfuse.observation.input": a["question"], "langfuse.observation.output": a["answer"],
            **{f"langfuse.observation.metadata.{k}": a[k] for k in (
                "number", "run", "set", "model", "input_tokens", "output_tokens", "must_say", "must_not_say")}})
        inside = trace.set_span_in_context(root, Context())
        for i, search in enumerate(a["searches"], 1):
            ids.span_id = make_id(f"{a['name']}/search-{i}", 16)
            child = tracer.start_span("search_articles", context=inside, start_time=when, attributes={
                **common, "langfuse.observation.type": "retriever",
                "langfuse.observation.input": search["query"],
                "langfuse.observation.output": json.dumps(search["found"], ensure_ascii=False)})
            child.end(end_time=when)
            spans.append(child)
        root.end(end_time=when)
        spans.append(root)
    for i in range(0, len(spans), 100):
        if exporter.export(spans[i:i + 100]) != SpanExportResult.SUCCESS:
            sys.exit(f"Langfuse did not accept the answers from item {i}. Nothing after that was sent.")

    langfuse = get_client()
    for a in answers:
        target = {"trace_id": make_id(a["name"], 32), "observation_id": make_id(a["name"], 16)}
        langfuse.create_score(**target, score_id=make_id(a["name"] + "/mark", 32), name="human_mark",
                              value=a["mark"], data_type="CATEGORICAL", comment=a["reason"], timestamp=LOADED)
        if a["mark"] == "Fail":
            langfuse.create_score(**target, score_id=make_id(a["name"] + "/type", 32), name="failure_type",
                                  value=a["reason"].split(":")[0], data_type="CATEGORICAL",
                                  timestamp=LOADED)
    langfuse.flush()
    print(f"Sent {len(answers)} answers, {len(spans) - len(answers)} searches and their marks.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--only", nargs="+", metavar="NAME")
    args = parser.parse_args()
    found = read_answers()
    print(f"{len(found)} answers match their marks: {dict(Counter(a['mark'] for a in found))}")
    if args.only:
        found = [a for a in found if a["name"] in args.only]
        if len(found) != len(args.only):
            sys.exit("Some of those answers don't exist.")
    if not args.check:
        send(found)
