"""
주택관리사(보) 1차 문항을 난이도(초/중/고)로 분류.

휴리스틱 점수 → 33/33/33 분포로 컷오프 재조정.
출력: data/questions_classified.json
"""
import sys, io, json, re
from pathlib import Path
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "questions.json"
OUT = ROOT / "data" / "questions_classified.json"

# 회계 — 계산형 단서
ACCT_CALC = re.compile(r"(\d+(?:,\d{3})*(?:\.\d+)?\s*(원|만원|억|%))|차변|대변|분개|마감|장부가|상각비|충당금")
# 시설 — 단위·수치 + 설비공학 단서
FAC_NUM   = re.compile(r"(\d+(?:\.\d+)?\s*(mm|cm|m|MPa|kPa|kg|kPa|L|kW|kV|V|A|Ω|℃|°C|회/h))")
FAC_KW    = re.compile(r"(트랩|봉수|단열|결로|급수|배수|통기|콘크리트|철근|승강기|소방|스프링클러|환기|보일러)")
# 민법 — 조문/법률용어
LAW_KW    = re.compile(r"(민법|판례|선의|악의|취소|무효|시효|채권|채무|등기|저당|점유|소유|위약|대리|법률행위|상속|배상)")
CALC_VERB = re.compile(r"(구하시오|얼마인가|몇\s|값은|이라고\s*하면|계산)")
RECALL_VERB = re.compile(r"(옳은 것은|틀린 것은|다음 중|잘못된 것은|맞는 것은|어떤 것)")


def score_question(q):
    text = q["question"] or ""
    opts = q["options"] or []
    s = 0
    subject = q.get("subject", 0)
    if subject == 1:
        # 민법: 법률용어 다수 + 사례형
        kw_hits = len(LAW_KW.findall(text))
        s += min(kw_hits, 2)
        if len(text) > 120: s += 1  # 사례형은 보통 길다
    elif subject == 2:
        # 회계: 계산형 +2, 분개형 +1
        if ACCT_CALC.search(text): s += 2
        if any(ACCT_CALC.search(o) for o in opts): s += 1
    elif subject == 3:
        # 시설: 단위·수치 + 전문어
        if FAC_NUM.search(text) or any(FAC_NUM.search(o) for o in opts): s += 2
        if FAC_KW.search(text): s += 1
    if CALC_VERB.search(text): s += 1
    if RECALL_VERB.search(text): s -= 1
    if opts:
        avg_len = sum(len(o) for o in opts) / len(opts)
        if avg_len <= 6: s -= 1
    return s


def label_from_score(s):
    if s <= 0: return "beginner"
    if s <= 2: return "intermediate"
    return "advanced"


def main():
    if not SRC.exists():
        print(f"입력 없음: {SRC}")
        sys.exit(1)
    d = json.loads(SRC.read_text(encoding="utf-8"))
    enriched = []
    for s in d["sessions"]:
        sess_meta = {"year": s["year"], "session_code": s["session_code"],
                     "session_label": s["session_label"]}
        for q in s["questions"]:
            if (len(q["options"]) != 5
                or not all((o or "").strip() for o in q["options"])
                or not q["question"].strip()
                or not q["answer"]):
                continue
            sc = score_question(q)
            enriched.append({
                **sess_meta,
                "qNum": q["qNum"],
                "subject": q["subject"],
                "question": q["question"],
                "options": q["options"],
                "answer": q["answer"],
                "score": sc,
                "level": label_from_score(sc),
            })

    if not enriched:
        print("사용 가능한 문항 0개 — 파싱 단계를 먼저 확인하세요.")
        OUT.write_text(json.dumps({"questions": []}, ensure_ascii=False), encoding="utf-8")
        return

    from collections import Counter
    cnt = Counter(q["level"] for q in enriched)
    print(f"초기 분포: {dict(cnt)}")
    score_hist = Counter(q["score"] for q in enriched)
    print(f"점수 히스토그램: {sorted(score_hist.items())}")

    # 33/33/33 컷오프 재계산
    sorted_qs = sorted(enriched, key=lambda x: x["score"])
    n = len(sorted_qs)
    t1 = n // 3
    t2 = (n * 2) // 3
    s_easy_max = sorted_qs[t1 - 1]["score"] if t1 else 0
    s_mid_max = sorted_qs[t2 - 1]["score"] if t2 else 0
    print(f"균형 컷오프: ≤{s_easy_max}=초급, ≤{s_mid_max}=중급, >{s_mid_max}=고급")
    for q in enriched:
        if q["score"] <= s_easy_max:
            q["level"] = "beginner"
        elif q["score"] <= s_mid_max:
            q["level"] = "intermediate"
        else:
            q["level"] = "advanced"
    cnt2 = Counter(q["level"] for q in enriched)
    print(f"균형 후 분포: {dict(cnt2)}")

    # 안정 ID 부여
    for q in enriched:
        code = q["session_code"]
        q["id"] = f"{code}-{q['qNum']:03d}"

    OUT.write_text(json.dumps({"questions": enriched}, ensure_ascii=False),
                   encoding="utf-8")
    print(f"\n→ {OUT.relative_to(ROOT)} ({len(enriched)}문항)")


if __name__ == "__main__":
    main()
