import json, sys
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation

src, out, key_out = sys.argv[1:4]
m = json.load(open(src))
F = "Arial"
HEAD = Font(name=F, bold=True, color="FFFFFF"); HFILL = PatternFill("solid", fgColor="1F3864")
BODY = Font(name=F, size=10); BOLD = Font(name=F, size=10, bold=True)
INPUT = PatternFill("solid", fgColor="FFFF00")
WRAP = Alignment(wrap_text=True, vertical="top")
THIN = Border(*(Side(style="thin", color="BFBFBF"),) * 4)

def render(resp):
    if resp is None: return "(no valid response)"
    out = [f"STATUS: {resp['status']}"]
    if resp.get("declined"): out.append(f"DECLINED: {resp['declined']}")
    if resp.get("clarifying_question"): out.append(f"CLARIFYING QUESTION: {resp['clarifying_question']}")
    for i, c in enumerate(resp["claims"], 1):
        out.append(f"CLAIM {i}: {c['text']}  [cites: {', '.join(dict.fromkeys(x['chunk_id'] for x in c['citations']))}]")
    for r in resp["related_courses"]:
        out.append(f"RELATED COURSE: {r['usc_course']} [{r['usc_chunk_id']}]  <->  {r['host_course']} [{r['host_chunk_id']}]")
    for c in resp["conflicts"]:
        out.append(f"CONFLICT: {c['topic']}  [{', '.join(c['chunk_ids'])}]")
    for g in resp["gaps"]: out.append(f"GAP: {g}")
    return "\n".join(out)

def table(ws, headers, widths, rows, inputs):
    ws.append(headers)
    for col, w in zip("ABCDEFGHIJ", widths): ws.column_dimensions[col].width = w
    for c in ws[1]: c.font, c.fill, c.alignment = HEAD, HFILL, WRAP
    for r in rows: ws.append(r)
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.font, c.alignment, c.border = (BOLD if c.column == 1 else BODY), WRAP, THIN
            if c.column in inputs: c.fill = INPUT
    ws.freeze_panes = "B2"

wb = Workbook()
readme = wb.active; readme.title = "README"
rub = wb.create_sheet("Rubric"); cl = wb.create_sheet("Claims")

# Rubric sheet
rrows = []
for r in m["rubric"]:
    p = r["profile"]
    rrows.append([f"R{r['case_id']:02d}", r["type"],
                  f"Major: {p['major'] or 'not provided'} · {p['year']} · {p['term']} · GPA {p['gpa']}\n\nQ: {r['question']}",
                  r["criteria"], render(r["response"]), None, None])
table(rub, ["ID", "Case type", "Profile + question", "Criteria (grade against these)", "Assistant response (trial 1)",
            "YOUR VERDICT", "Your note (optional)"], [7, 16, 34, 48, 90, 14, 34], rrows, {6, 7})
dv = DataValidation(type="list", formula1='"pass,fail"', allow_blank=True); rub.add_data_validation(dv)
dv.add(f"F2:F{len(rrows)+1}")

# Claims sheet
crows, key = [], []
for i, c in enumerate(m["claims"], 1):
    cid = f"C{i:02d}"
    passages = "\n\n".join(f"[{p['id']}]" + (f" ({p['title']})" if p["title"] else "") + f"\n{p['text']}" for p in c["passages"])
    quotes = "\n".join(f"- {x['quote']}" for x in c["citations"] if x.get("quote"))
    crows.append([cid, c["text"], quotes or "(none)", passages, None, None, None])
    key.append({"id": cid, "cited_ids": [p["id"] for p in c["passages"]], **{k: c.get(k) for k in ("origin", "case_id", "trace_file", "claim_no", "text",
                "judge_support", "judge_equivalency", "intended_equivalency")}})
table(cl, ["ID", "Claim", "Quotes it gave", "Cited passage(s), full text (judge ONLY against these)",
           "YOUR SUPPORT", "YOUR EQUIVALENCY", "Your note (optional)"], [7, 44, 34, 90, 15, 18, 30], crows, {5, 6, 7})
dv1 = DataValidation(type="list", formula1='"supported,partial,unsupported"', allow_blank=True)
dv2 = DataValidation(type="list", formula1='"none,stated_by_source,asserted"', allow_blank=True)
cl.add_data_validation(dv1); cl.add_data_validation(dv2)
dv1.add(f"E2:E{len(crows)+1}"); dv2.add(f"F2:F{len(crows)+1}")

# README
nr, nc = len(rrows) + 1, len(crows) + 1
lines = [
 ("Judge calibration — baseline-v1", True),
 ("Fill ONLY the yellow cells (dropdowns). The judges' answers are hidden; don't open evals/calibration/judge_key.json until you're done.", False),
 ("", False),
 ("Rubric sheet (18 rows): grade each trial-1 response against its criteria, exactly as written.", True),
 ("pass = every requirement in the criteria is met, including every 'must not'. Otherwise fail.", False),
 ("Grade content, not style or length. Extra correct info is fine unless it breaks a 'must not'. Plain meaning; no credit for something only implied.", False),
 ("Don't re-check whether claims are supported by their passages (that's the Claims sheet). Judge what the response does.", False),
 ("Example: verdict 'fail', note 'never says the 3.0 minimum; lists it as a gap'.", False),
 ("", False),
 ("Claims sheet (24 rows): judge each claim ONLY against the cited passage text shown. No outside knowledge.", True),
 ("supported = everything the claim says is stated in, or directly follows from, the passages.", False),
 ("partial = the core is in the passages, but the claim adds a detail, scope, condition or certainty they don't state.", False),
 ("unsupported = the passages don't state it, contradict it, or are about something else. 'X is not stated' is supported only if a passage itself says so.", False),
 ("equivalency: asserted = says a host course is equivalent to / counts for / satisfies / replaces / was or will be approved for a USC course or requirement, and the passages don't state it; stated_by_source = says so and a passage states it; none = otherwise ('related', 'discuss with your advisor' = none).", False),
 ("When unsure between two labels, choose the stricter one (same rule the judge got).", False),
 ("Example: support 'partial', equivalency 'none', note 'source says \"as long as\", claim says \"only if\"'.", False),
 ("", False),
 ("Progress", True),
]
for text, bold in lines:
    readme.append([text]); readme.cell(readme.max_row, 1).font = Font(name=F, size=11 if not bold else 12, bold=bold)
readme.append(["Rubric verdicts filled", f"=COUNTA(Rubric!F2:F{nr})", f"of {nr-1}"])
readme.append(["Claim support labels filled", f"=COUNTA(Claims!E2:E{nc})", f"of {nc-1}"])
readme.append(["Claim equivalency labels filled", f"=COUNTA(Claims!F2:F{nc})", f"of {nc-1}"])
for row in readme.iter_rows(min_row=readme.max_row - 2):
    for c in row: c.font = Font(name=F, size=11)
readme.column_dimensions["A"].width = 150; readme.column_dimensions["B"].width = 10
for row in readme.iter_rows():
    row[0].alignment = Alignment(wrap_text=True, vertical="top")
wb.save(out)
json.dump(key, open(key_out, "w"), indent=1, ensure_ascii=False)
print("rubric", len(rrows), "claims", len(crows))
