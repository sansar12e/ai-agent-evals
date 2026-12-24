"""Put the agent's answers in a spreadsheet, next to the scoring rules, for marking by hand.

    python3 make_marking_sheet.py results/v1-working.jsonl
"""
import json
import sys
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

HERE = Path(__file__).parent
source = Path(sys.argv[1])
output = source.with_name(source.stem + "-marking.xlsx")
if output.exists():
    sys.exit(f"{output} already exists. It may contain marks, so it was not replaced.")

test = {row[0]: row for row in load_workbook(HERE / "test-sheet.xlsx")["Test"].iter_rows(min_row=2, values_only=True)}
runs = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines()]
runs.sort(key=lambda r: (r["run"], r["number"]))  # all of run 1 first
rows_by_article = json.loads((HERE / "wixqa-expert-questions.json").read_text(encoding="utf-8"))
picked = json.loads((HERE / "picked-rows.json").read_text())


def rule(text):
    return (text or "").replace("[AI draft] ", "")


def style(sheet, widths):
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1D6B52")
    for column, width in zip("ABCDEFGHIJ", widths):
        sheet.column_dimensions[column].width = width
    for row in sheet.iter_rows():
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            if isinstance(cell.value, str) and cell.value[:1] in "=+-@":
                cell.data_type = "s"


book = Workbook()
marking = book.active
marking.title = "Marking"
marking.append(["No.", "Run", "Customer question", "Agent's answer", "A correct answer must say",
                "A correct answer must NOT say", "Pass or fail", "Why? (one sentence)"])
details = book.create_sheet("Search details")
details.append(["No.", "Run", "Searches", "Articles found", "Expert's articles found?", "Requests", "Stopped because"])
for r in runs:
    n = r["number"]
    marking.append([n, r["run"], r["question"], r["answer"], rule(test[n][3]), rule(test[n][4]), "", ""])
    found = [a for s in r["searches"] for a in s["found"]]
    if n <= 40:
        expert = rows_by_article[picked[n - 1]]["article_ids"]
        hits = f"{len(set(expert) & {a['id'] for a in found})} of {len(expert)}"
    else:
        hits = "no article has the answer"
    details.append([n, r["run"], "\n".join(s["query"] for s in r["searches"]),
                    "\n".join(dict.fromkeys(a["title"] for a in found)), hits, r["requests"], r["stopped_because"]])

choice = DataValidation(type="list", formula1='"Pass,Fail,Unsure"', allow_blank=True)
marking.add_data_validation(choice)
choice.add(f"G2:G{len(runs) + 1}")
style(marking, (6, 6, 34, 70, 42, 38, 12, 40))
style(details, (6, 6, 40, 60, 24, 10, 18))
for row in range(3, len(runs) + 2, 2):  # light band on every second row
    for cell in marking[row]:
        cell.fill = PatternFill("solid", fgColor="FFF6DF")
marking.freeze_panes = "D2"
details.freeze_panes = "C2"
book.save(output)
print(f"{len(runs)} answers saved in {output}")
