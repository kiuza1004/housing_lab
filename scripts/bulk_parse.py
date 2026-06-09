"""
필기 PDF 디렉토리 전체 순회 → 회차별 JSON + 통합 JSON 생성.

출력:
  data/out/<code>.json   (회차별; 과목 분리 PDF면 code-수정 후 결합)
  data/questions.json    (통합)
  data/parse_report.txt  (이슈 리포트)

폴더: <project>/주택관리사(보) 자격시험문제/
"""
import sys, io, json
from collections import defaultdict
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
sys.path.insert(0, str(Path(__file__).parent))
from parse_pdf import parse_pdf  # noqa

ROOT = Path(__file__).resolve().parents[1]
PDF_DIR = ROOT / "기출문제"
OUT_DIR = ROOT / "data" / "out"
OUT_DIR.mkdir(parents=True, exist_ok=True)

if not PDF_DIR.exists():
    print(f"PDF 폴더 없음: {PDF_DIR}")
    sys.exit(1)

# 1차 시험 PDF만 대상으로 함 (2차는 포맷이 달라 별도 처리 필요)
# 동일 회차에 (교사용)/(학생용)이 모두 있으면 (교사용) 우선
all_pdfs = sorted([p for p in PDF_DIR.rglob("*.pdf") if "1차" in p.name])
by_code = {}
for p in all_pdfs:
    # session_code는 파일명의 YYYYMMDD
    import re as _re
    m = _re.search(r"(20\d{6})", p.name)
    if not m:
        continue
    code = m.group(1)
    cur = by_code.get(code)
    if cur is None or ("교사용" in p.name and "교사용" not in cur.name):
        by_code[code] = p
targets = sorted(by_code.values(), key=lambda p: p.name)
if not targets:
    print(f"PDF 파일 없음: {PDF_DIR}")
    sys.exit(0)

print(f"대상: {len(targets)}개\n")

# (year, code) 별로 결과를 합침 — 과목 분리 PDF가 있어도 같은 회차로 묶임
buckets = defaultdict(lambda: {"year": None, "session_code": None,
                               "session_label": None, "questions": [],
                               "parse_issues": []})
report = []

for pdf in targets:
    try:
        res = parse_pdf(pdf)
    except Exception as e:
        report.append(f"FAIL {pdf.name}: {e}")
        print(f"  ✗ {pdf.name}: {e}")
        continue
    key = res["session_code"]
    b = buckets[key]
    b["year"] = res["year"] or b["year"]
    b["session_code"] = key
    b["session_label"] = b["session_label"] or res["session_label"]
    # 동일 회차 내 qNum 중복 시 신규 PDF 값으로 덮어쓰기 (마지막 승)
    existing = {q["qNum"]: i for i, q in enumerate(b["questions"])}
    for q in res["questions"]:
        if q["qNum"] in existing:
            b["questions"][existing[q["qNum"]]] = q
        else:
            b["questions"].append(q)
    b["parse_issues"].extend([f"{pdf.name}: {i}" for i in res["parse_issues"]])
    nq = len(res["questions"])
    ni = len(res["parse_issues"])
    line = f"  {'✓' if ni==0 else '!'} {pdf.name}  q={nq:3d}  issues={ni}"
    print(line)
    if ni:
        report.append(f"{pdf.name}:")
        for i in res["parse_issues"]:
            report.append(f"  - {i}")

sessions = []
for key, b in buckets.items():
    b["questions"].sort(key=lambda q: q["qNum"])
    out = OUT_DIR / f"{key}.json"
    out.write_text(json.dumps(b, ensure_ascii=False, indent=2), encoding="utf-8")
    sessions.append(b)

sessions.sort(key=lambda s: str(s["session_code"]), reverse=True)
total_q = sum(len(s["questions"]) for s in sessions)
print(f"\n총 {len(sessions)}회차 · 문제 {total_q}개")
combined = {"sessions": sessions, "summary": {
    "session_count": len(sessions),
    "total_questions": total_q,
}}
(ROOT / "data" / "questions.json").write_text(
    json.dumps(combined, ensure_ascii=False), encoding="utf-8"
)
(ROOT / "data" / "parse_report.txt").write_text(
    "\n".join(report) if report else "(이슈 없음)", encoding="utf-8"
)
print(f"→ data/questions.json")
print(f"→ data/parse_report.txt ({len(report)} 줄)")
