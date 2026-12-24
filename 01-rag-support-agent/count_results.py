"""Count the results from the marks in the spreadsheets. Needs no API key.

    python3 count_results.py
"""
import json
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook

RESULTS = Path(__file__).parent / "results"


def marks(name):
    """Yield (first column, mark) for every answer. The mark is in column G."""
    sheet = load_workbook(RESULTS / name, read_only=True)["Marking"]
    for row in sheet.iter_rows(min_row=2, values_only=True):
        if row[0] is not None:
            yield row[0], row[6]


def show(title, counts):
    total = sum(counts.values())
    print(f"{title}: {counts['Pass']} of {total} correct ({counts['Pass'] / total:.0%})   {dict(counts)}")
    return counts


first = {v: show(f"First 36 questions, {v}", Counter(mark for _, mark in marks(f"{v}-working-marking.xlsx")))
         for v in ("v1", "v2", "v3")}

key = json.loads((RESULTS / "final-check-key.json").read_text())
final = {"v1": Counter(), "v3": Counter()}
for name, mark in marks("final-check-marking.xlsx"):
    for version, _ in key[name]:  # identical answers were marked once
        final[version][mark] += 1
for v in final:
    show(f"14 more questions, {v}", final[v])
for v in final:
    show(f"All 50 questions, {v}", first[v] + final[v])
