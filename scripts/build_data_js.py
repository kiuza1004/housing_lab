"""
classified JSON → 앱 임베드용 JS 생성.
출력: data/questions.js  (window.EXAM_QUESTIONS, window.EXAM_SESSIONS)
"""
import sys, io, json
from collections import defaultdict
from pathlib import Path
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "questions_classified.json"
OUT = ROOT / "data" / "questions.js"

if not SRC.exists():
    print(f"입력 없음: {SRC}. 먼저 classify_difficulty.py를 실행하세요.")
    sys.exit(1)

d = json.loads(SRC.read_text(encoding="utf-8"))
qs = d.get("questions", [])

trimmed = []
for q in qs:
    trimmed.append({
        "id": q["id"],
        "code": q["session_code"],
        "label": q["session_label"],
        "year": q["year"],
        "qNum": q["qNum"],
        "subject": q["subject"],
        "question": q["question"],
        "options": q["options"],
        "answer": q["answer"],
        "level": q["level"],
    })

sess_map = defaultdict(lambda: {"qCount": 0})
for q in trimmed:
    s = sess_map[q["code"]]
    s["code"] = q["code"]
    s["label"] = q["label"]
    s["year"] = q["year"]
    s["qCount"] += 1
# 최신 회차가 상단에 오도록 내림차순
sessions = sorted(sess_map.values(), key=lambda x: str(x["code"]), reverse=True)

header = (
    "// Auto-generated. 주택관리사(보) 1차 공개기출 — 공개 문제 본문 기반.\n"
    "// 해설은 저작권 보호를 위해 제외됨.\n"
)
content = (
    header +
    "window.EXAM_QUESTIONS = " + json.dumps(trimmed, ensure_ascii=False, separators=(",", ":")) + ";\n" +
    "window.EXAM_SESSIONS = "  + json.dumps(sessions, ensure_ascii=False, separators=(",", ":")) + ";\n"
)
OUT.write_text(content, encoding="utf-8")

from collections import Counter
lvl_cnt = Counter(q["level"] for q in trimmed)
print(f"문항: {len(trimmed)}")
print(f"회차: {len(sessions)}")
print(f"레벨: {dict(lvl_cnt)}")
print(f"→ {OUT.relative_to(ROOT)} ({OUT.stat().st_size//1024} KB)")
