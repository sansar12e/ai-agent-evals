"""Mix the answers of several versions in one marking sheet, without showing which version wrote them.

    python3 make_blind_sheet.py results/v1-held_out.jsonl results/v3-held_out.jsonl

Answers to the same question are together, in random order. Identical answers appear once.
The key (which version and run wrote each answer) is saved in a separate file.
"""
import json
import random
import re
import sys
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

HERE = Path(__file__).parent


def main(sources, folder):
    sheet_path, key_path = folder / "final-check-marking.xlsx", folder / "final-check-key.json"
    for path in (sheet_path, key_path):
        if path.exists():
            sys.exit(f"{path} already exists. It may be in use, so it was not replaced.")
    test = {row[0]: row for row in
            load_workbook(HERE / "test-sheet.xlsx")["Test"].iter_rows(min_row=2, values_only=True)}
    articles = (HERE / "wixqa-help-articles.jsonl").read_text(encoding="utf-8")

    groups = {}  # (question number, answer without extra spaces) -> records
    for source in sources:
        for line in Path(source).read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            groups.setdefault((r["number"], re.sub(r"\s+", " ", r["answer"]).strip()), []).append(r)
    items = list(groups.items())
    random.Random(2026).shuffle(items)
    items.sort(key=lambda item: item[0][0])  # keeps the random order inside each question

    book = Workbook()
    sheet = book.active
    sheet.title = "Marking"
    sheet.append(["Answer", "No.", "Customer question", "Agent's answer", "A correct answer must say",
                  "A correct answer must NOT say", "Pass or fail", "Why? (one sentence)", "Links not in the articles"])
    key = {}
    for i, ((number, _), records) in enumerate(items, start=1):
        name = f"A{i:02}"
        key[name] = [[r["version"], r["run"]] for r in records]
        must, must_not = ((test[number][c] or "").replace("[AI draft] ", "") for c in (3, 4))
        answer = records[0]["answer"]
        links = [u.rstrip(".,") for u in re.findall(r"https?://[^\s)\]`*]+", answer)]
        sheet.append([name, number, records[0]["question"], answer, must, must_not, "", "",
                      "\n".join(dict.fromkeys(u for u in links if u not in articles))])

    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1D6B52")
    for column, width in zip("ABCDEFGHI", (8, 6, 34, 70, 42, 38, 12, 40, 24)):
        sheet.column_dimensions[column].width = width
    band, last = False, None
    for row in sheet.iter_rows(min_row=2):
        band, last = (not band if row[1].value != last else band), row[1].value
        for cell in row:
            if isinstance(cell.value, str) and cell.value[:1] in "=+-@":
                cell.data_type = "s"
            if band:  # one color for each question
                cell.fill = PatternFill("solid", fgColor="FFF6DF")
    for row in sheet.iter_rows():
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    choice = DataValidation(type="list", formula1='"Pass,Fail,Unsure"', allow_blank=True)
    sheet.add_data_validation(choice)
    choice.add(f"G2:G{len(items) + 1}")
    sheet.freeze_panes = "D2"
    book.save(sheet_path)
    key_path.write_text(json.dumps(key, indent=1))
    print(f"{sum(map(len, key.values()))} answers, {len(items)} different ones to mark, saved in {sheet_path}")


if __name__ == "__main__":
    main(sys.argv[1:], HERE / "results")
