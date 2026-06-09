"""
주택관리사(보) 1차 기출 PDF → 구조화 JSON 추출.

PDF 포맷 (comcbt.com 교사용):
  - 1차 시험 120문항, 5지선다 (①②③④⑤)
  - 정답은 본문 옵션 기호가 ❶❷❸❹❺ (U+2776-277A) 형태로 채워져 표시됨
  - 마지막 페이지에 정답표 (10문항씩 헤더 + 마크 반복)
  - 과목 순서: Q1-40 민법 / Q41-80 회계원리 / Q81-120 공동주택시설개론

추출 원칙(저작권):
  - 본문 + 5개 선택지 + 정답만 추출
  - 해설/주석은 추출하지 않음 (PDF 본문에 해설 자체가 없는 구성)
"""
import sys, io, re, json, argparse
from pathlib import Path

try:
    import fitz  # PyMuPDF
except ImportError:
    print("PyMuPDF가 필요합니다: pip install pymupdf", file=sys.stderr)
    raise

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

OPT_NORMAL  = "①②③④⑤"
OPT_CORRECT = "❶❷❸❹❺"
OPT_ALL     = OPT_NORMAL + OPT_CORRECT

OPT_IDX = {c: i + 1 for i, c in enumerate(OPT_NORMAL)}
OPT_IDX.update({c: i + 1 for i, c in enumerate(OPT_CORRECT)})
IS_CORRECT = set(OPT_CORRECT)


def subject_from_qnum(n: int) -> int:
    """Q1-40=민법(1), Q41-80=회계원리(2), Q81-120=공동주택시설개론(3)"""
    if 1 <= n <= 40:   return 1
    if 41 <= n <= 80:  return 2
    if 81 <= n <= 120: return 3
    return 0


def extract_full_text(pdf_path: Path) -> str:
    """페이지마다 좌측→우측 column 순으로 텍스트 결합."""
    doc = fitz.open(str(pdf_path))
    out = []
    for page in doc:
        mid = page.rect.width / 2
        left  = page.get_text("text", clip=fitz.Rect(0, 0, mid, page.rect.height))
        right = page.get_text("text", clip=fitz.Rect(mid, 0, page.rect.width, page.rect.height))
        out.append(left)
        out.append(right)
    doc.close()
    return "\n".join(out)


def parse_answer_table(text: str) -> dict:
    """
    정답표 추출.
    포맷: "1\\n2\\n...\\n10\\n[mark1]\\n[mark2]\\n...\\n[mark10]\\n11\\n..."
    전체 텍스트에서 (1..120) 정수와 ①~⑤ 마크를 순서대로 수집하여 매핑.
    """
    # 토큰화: 줄 단위로 정수(1-120) 또는 옵션 마크만 추출
    nums = []
    marks = []
    seq = []  # 등장 순서대로 (kind, value)
    for line in text.split("\n"):
        s = line.strip()
        if not s:
            continue
        # 한 줄에 하나의 토큰만 있는 경우만 정답표 후보로 봄
        if re.fullmatch(r"\d{1,3}", s):
            n = int(s)
            if 1 <= n <= 120:
                seq.append(("n", n))
        elif s in OPT_NORMAL:
            seq.append(("m", OPT_IDX[s]))
        elif re.fullmatch(r"\d{1,3}(?:\s+\d{1,3}){1,11}", s):
            # 한 줄에 여러 숫자 (헤더 행) — 분해
            for t in s.split():
                n = int(t)
                if 1 <= n <= 120:
                    seq.append(("n", n))

    # 10개 숫자 + 10개 마크 패턴 반복 탐색
    result = {}
    i = 0
    while i < len(seq):
        # 헤더: 연속된 10개 숫자 (n, n+1, ..., n+9)
        if seq[i][0] == "n":
            block_nums = []
            j = i
            while j < len(seq) and seq[j][0] == "n" and len(block_nums) < 10:
                block_nums.append(seq[j][1])
                j += 1
            if len(block_nums) == 10 and all(block_nums[k] == block_nums[0] + k for k in range(10)):
                # 다음 10개 마크
                block_marks = []
                k = j
                while k < len(seq) and seq[k][0] == "m" and len(block_marks) < 10:
                    block_marks.append(seq[k][1])
                    k += 1
                if len(block_marks) == 10:
                    for n, m in zip(block_nums, block_marks):
                        result[n] = m
                    i = k
                    continue
        i += 1
    return result


Q_HEADER = re.compile(r"^\s*(\d{1,3})\.\s*(.*)$")
OPT_LINE = re.compile(r"^\s*([" + OPT_ALL + r"])\s*(.*)$")
# 한 줄에 여러 옵션이 들어 있을 때 분해용
OPT_SPLIT = re.compile(r"([" + OPT_ALL + r"])\s*")

FOOTER_PHRASES = (
    "전자문제집 CBT", "www.comcbt.com", "기출문제 및 해설집",
    "최강 자격", "필기 기출", "PC 버전", "구글플레이",
    "교사용/학생용", "OMR 형식", "오답 노트", "다운로드",
    "최신 수정된", "최강 자격증",
)
SKIP_PREFIXES = ("◐", "◑")


def parse_questions(text: str, answer_table: dict, max_q: int = 120):
    lines = text.split("\n")
    questions = []
    issues = []
    cur = None
    inline_answer = None  # 본문 내 ❶~❺ 마커로 감지된 정답
    mode = "idle"

    def finalize(q, inline):
        if not q:
            return
        if len(q["options"]) < 5:
            issues.append(f"q{q['qNum']}: 옵션 {len(q['options'])}개만 발견")
        else:
            q["options"] = q["options"][:5]
        q["question"] = re.sub(r"\s+", " ", q["question"]).strip()
        q["options"] = [re.sub(r"\s+", " ", o).strip() for o in q["options"]]

        table_ans = answer_table.get(q["qNum"])
        # 정답 우선순위: 정답표 > 인라인 마커
        if table_ans is not None:
            q["answer"] = table_ans
            if inline is not None and inline != table_ans:
                issues.append(f"q{q['qNum']}: 인라인({inline})↔표({table_ans}) 불일치 — 표 채택")
        elif inline is not None:
            q["answer"] = inline
        else:
            q["answer"] = None
            issues.append(f"q{q['qNum']}: 정답 미발견")

        q["subject"] = subject_from_qnum(q["qNum"])
        questions.append(q)

    for raw in lines:
        line = raw.rstrip()
        if not line.strip():
            continue
        stripped = line.strip()
        if any(stripped.startswith(p) for p in SKIP_PREFIXES):
            continue
        if any(ph in line for ph in FOOTER_PHRASES):
            continue
        if re.match(r"^\d?\s*과목\s*[:：]", stripped):
            continue
        if stripped.startswith("주택관리사") and len(stripped) < 20:
            continue

        m_hdr = Q_HEADER.match(line)
        if m_hdr:
            qn = int(m_hdr.group(1))
            is_next = cur is None or qn == cur["qNum"] + 1
            if 1 <= qn <= max_q and is_next:
                finalize(cur, inline_answer)
                cur = {"qNum": qn, "question": m_hdr.group(2) or "",
                       "options": [], "subject": None, "answer": None}
                inline_answer = None
                mode = "q_body"
                continue

        m_opt = OPT_LINE.match(line)
        if m_opt and cur is not None:
            mark = m_opt.group(1)
            opt_pos = OPT_IDX[mark]
            expected_pos = len(cur["options"]) + 1
            if opt_pos == expected_pos:
                # 한 줄에 여러 옵션이 있을 수 있음 → 분해
                parts = OPT_SPLIT.split(line.lstrip())
                # parts: ['', mark1, text1, mark2, text2, ...]
                idx = 1
                consumed = False
                while idx < len(parts):
                    mk = parts[idx]
                    body = parts[idx + 1] if idx + 1 < len(parts) else ""
                    pos = OPT_IDX[mk]
                    if pos == len(cur["options"]) + 1:
                        cur["options"].append(body.strip())
                        if mk in IS_CORRECT:
                            inline_answer = pos
                        consumed = True
                    idx += 2
                if consumed:
                    mode = "options"
                    continue
            # 순서 어긋남 → 일반 텍스트로 처리

        if mode == "q_body" and cur is not None:
            cur["question"] += " " + line.strip()
        elif mode == "options" and cur is not None and cur["options"]:
            cur["options"][-1] += " " + line.strip()

    finalize(cur, inline_answer)
    return questions, issues


DATE_RE = re.compile(r"(20\d{6})")


def detect_session(fname: str):
    m = DATE_RE.search(fname)
    if not m:
        return None, "unknown", "회차미상"
    code = m.group(1)
    year = int(code[:4])
    mm, dd = int(code[4:6]), int(code[6:8])
    label = f"{year}년 {mm:02d}월 {dd:02d}일"
    return year, code, label


def parse_pdf(pdf_path: Path) -> dict:
    fname = pdf_path.stem
    year, code, label = detect_session(fname)
    text = extract_full_text(pdf_path)
    ans_table = parse_answer_table(text)
    qs, issues = parse_questions(text, ans_table)

    if len(ans_table) < 60:
        issues.insert(0, f"정답표 {len(ans_table)}/120개 부분 추출")
    if len(qs) < 60:
        issues.insert(0, f"문제 {len(qs)}/120개 부분 추출")

    return {
        "year": year,
        "session_code": code,
        "session_label": label,
        "questions": qs,
        "parse_issues": issues,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf", help="기출 PDF 경로")
    ap.add_argument("--out", help="JSON 출력 경로 (생략 시 stdout)")
    args = ap.parse_args()

    result = parse_pdf(Path(args.pdf))
    data = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(data, encoding="utf-8")
        print(f"→ {args.out} ({len(result['questions'])} questions, "
              f"{len(result['parse_issues'])} issues)")
        for i in result["parse_issues"][:10]:
            print(f"  ! {i}")
    else:
        print(data)
