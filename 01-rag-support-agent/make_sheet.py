"""Pick 40 random customer questions from WixQA (MIT license) and make the test sheet. The fixed number 2026 makes the choice repeatable."""
import json, random, re, sys
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
rows = json.load(open(sys.argv[1])); pick = sorted(random.Random(2026).sample(range(len(rows)), 40))
clean = lambda t: re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", re.sub(r"\[([^\]]*)\]\s?\([^)]*\)", r"\1", t)).replace("**", "").strip()
wb = Workbook(); s = wb.active; s.title = "Test"
s.append(["No.", "Customer question", "Expert answer (from Wix)", "A correct answer must say", "A correct answer must NOT say", "Anything unclear?"])
for n, i in enumerate(pick, 1): s.append([n, clean(rows[i]["question"]), clean(rows[i]["answer"]), "", "", ""])
for n in range(41, 51): s.append([n, "", "No answer in the help articles", "", "", "Your own question"])
for c in s[1]: c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1D6B52")
for col, w in zip("ABCDEF", (6, 45, 70, 45, 40, 28)): s.column_dimensions[col].width = w
for r in s.iter_rows():
    for c in r:
        c.alignment = Alignment(wrap_text=True, vertical="top")
        if isinstance(c.value, str) and c.value[:1] in "=+-@": c.data_type = "s"
s.freeze_panes = "C2"; wb.save("test-sheet.xlsx"); json.dump(pick, open("picked-rows.json", "w"))
for n, i in enumerate(pick[:10], 1): print(f"{n}. [{len(rows[i]['answer'].split())} words] {clean(rows[i]['question'])[:230]}")
