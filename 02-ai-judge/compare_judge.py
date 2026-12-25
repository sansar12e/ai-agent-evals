"""Compare one judge run with the human marks and list every disagreement in a spreadsheet. Sends nothing.

    python3 compare_judge.py v1 run-1

Unsure from the judge counts as neither a caught failure nor a wrongly failed answer. It is reported separately.
"""
import json
import sys
from collections import Counter
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from load_answers import read_answers

RESULTS = Path(__file__).parent / "results"
DECISIONS = ("Judge is right", "My mark is right", "Rule is unclear")


def main(version, label):
    answers = {a["name"]: a for a in read_answers()}
    marks = [json.loads(line) for line in (RESULTS / f"judge-{version}-{label}.jsonl").open(encoding="utf-8")]
    table = Counter((answers[m["name"]]["mark"], m["judge_mark"]) for m in marks)
    human = Counter(answers[m["name"]]["mark"] for m in marks)
    print(f"{len(marks)} answers, cost ${sum(m['cost'] for m in marks):.2f}")
    print(f"Same mark: {sum(n for (a, b), n in table.items() if a == b)} of {len(marks)}")
    print(f"Failures caught: {table['Fail', 'Fail']} of {human['Fail']}")
    print(f"Good answers wrongly failed: {table['Pass', 'Fail']} of {human['Pass']}")
    print(f"Judge unsure: {table['Fail', 'Unsure']} failures, {table['Pass', 'Unsure']} good answers")
    kinds = Counter(answers[m["name"]]["reason"].split(":")[0] for m in marks if answers[m["name"]]["mark"] == "Fail")
    caught = Counter(answers[m["name"]]["reason"].split(":")[0] for m in marks
                     if answers[m["name"]]["mark"] == m["judge_mark"] == "Fail")
    for kind, total in kinds.most_common():
        print(f"  {kind}: caught {caught[kind]} of {total}")

    differ = sorted((m for m in marks if m["judge_mark"] != answers[m["name"]]["mark"]),
                    key=lambda m: (answers[m["name"]]["number"], m["name"]))
    print(f"Disagreements: {len(differ)}, in questions "
          f"{dict(Counter(answers[m['name']]['number'] for m in differ))}")
    output = RESULTS / f"judge-{version}-{label}-disagreements.xlsx"
    if output.exists():
        sys.exit(f"{output.name} already exists and may contain decisions, so it was not replaced.")
    book = Workbook()
    sheet = book.active
    sheet.title = "Disagreements"
    sheet.append(["Answer", "Customer question", "Agent's answer", "Must say", "Must NOT say", "My mark", "My reason",
                  "Judge's mark", "Judge's reason", "Who was right?", "Why? (one sentence)"])
    for m in differ:
        a = answers[m["name"]]
        sheet.append([m["name"], a["question"], a["answer"], a["must_say"], a["must_not_say"], a["mark"], a["reason"],
                      m["judge_mark"], m["judge_reason"], "", ""])
    for column, width in zip("ABCDEFGHIJK", (10, 30, 60, 38, 32, 10, 34, 10, 40, 18, 36)):
        sheet.column_dimensions[column].width = width
    for row in sheet.iter_rows():
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            if isinstance(cell.value, str) and cell.value[:1] in "=+-@":
                cell.data_type = "s"
    for cell in sheet[1]:
        cell.font, cell.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1D6B52")
    choice = DataValidation(type="list", formula1=f'"{",".join(DECISIONS)}"', allow_blank=True)
    sheet.add_data_validation(choice)
    choice.add(f"J2:J{len(differ) + 1}")
    sheet.freeze_panes = "B2"
    book.save(output)
    print(f"Saved {output.name}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: python3 compare_judge.py v1 run-1")
    main(*sys.argv[1:])
