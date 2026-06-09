# CLAUDE.md

This file provides guidance to Claude Code when working with code in this repository.

## Project

**HomePass** — single-file web app for 주택관리사(보) 1차 CBT 모의고사. Mirror of VoltPass (ElecCert1) repo with housing-exam content.

## Run / Deploy

No build step at runtime. Open `index.html` directly, or serve statically (`python -m http.server`). Tailwind and Pretendard load from CDN. The Python pipeline under `scripts/` only runs when regenerating `data/questions.js` from source PDFs.

## Exam spec (주택관리사(보) 1차)

- 3 subjects: `1=회계원리`, `2=공동주택시설개론`, `3=민법`
- Question count: 120 (Q1–40 회계 / Q41–80 시설 / Q81–120 민법)
- Duration: 100 minutes (6000s) — average 50s per question
- Pass score: 60 (사용자 학습 기준; 실제 시험 합격선과는 다름)
- Per-question timer in countdown mode = `EXAM_SPEC.QSEC = 50s`
- Countdown thresholds: `[5, 10, 20, 30, 40]` (all < QSEC)

Override these constants in `index.html` `[0]` block if format changes.

## Data pipeline (scripts/)

Source PDFs in `주택관리사(보) 자격시험문제/` (gitignored, copyright-protected) → JSON → app-embedded JS. Run order:

```bash
python scripts/bulk_parse.py           # PDFs → data/out/*.json + data/questions.json
python scripts/classify_difficulty.py  # questions.json → questions_classified.json (heuristic 초/중/고)
python scripts/build_data_js.py        # classified.json → data/questions.js  (window.EXAM_QUESTIONS + window.EXAM_SESSIONS)
```

Copyright rule: extract only public exam material (question text + 4 options + answer). **Never extract or persist 해설** — `parse_pdf.py` drops everything after `<문제 해설>` per question. The runtime app never had explanation text; result/review screens show only "정답 N번".

### Per-subject PDFs

`detect_subject_filter()` in `parse_pdf.py` recognises filenames containing `회계` / `시설` / `민법` and forces all questions in that file to a single subject. `bulk_parse.py` merges multiple per-subject PDFs of the same `session_code` into one 120-question session.

### Difficulty classification

`scripts/classify_difficulty.py:score_question` uses subject-specific heuristics:
- 회계: 숫자·금액·분개 키워드 → 계산형 가산
- 시설: 단위·수치 + 설비공학 키워드 가산
- 민법: 법률용어 빈도 + 사례형(>120자) 가산

After scoring, cutoffs are rebalanced to ~33/33/33 thirds.

## Architecture (`index.html`, single-file)

Numbered sections inside one `<script>` block:

- `[0]` `EXAM_SPEC` and `SUBJECTS` — central exam constants. Change here when porting to another cert.
- `[2]` `STUDY_NOTES` — 핵심정리 content for subjects `1`/`2`/`3`.
- `[3]` State + LocalStorage. `STORAGE_KEY = 'homepass_cbt_v1'`. `toggleWrong(id, force)` accepts `true`/`false`/`undefined` for set/remove/toggle.
- `[4]` `mulberry32` PRNG + `seededShuffle`.
- `[4-B]` **Exam engine.** `EXAM_QS`/`EXAM_SES` cached from `window.EXAM_*`, `POOL_LEVEL` / `POOL_CODE` lookups, view helpers, round builders:
  - `buildDiffRound(level, round)` — `ROUND_SIZE` questions per round, seed `round*7919+13`, repeated shuffle fills.
  - `buildYearRound(code)` — all questions of one session, qNum-ordered.
  - `buildExam(view)` — dispatcher.
- `[5-B]` `DIFFICULTIES` metadata.
- `[6]` `navigate(view)` + `render()` switch. Views: `home | diffHome | yearHome | setup | exam | result | notes | note | wrong`.
- `[7]`–`[8]` Exam flow: `renderHome` → `renderDiffHome(level)` or `renderYearHome()` → `renderSetup(view)` (mode picker, **immutable after start**) → `renderExam(view)` → `renderResult(view)`. `renderSetup` redirects to `exam` if a record exists; `renderExam` redirects to `setup` if not.
- `[9]`–`[11]` Result/review/wrong-note rendering. Review/wrong-note panels show "정답 N번 (회차 · Q번호)" instead of explanation text.

### Empty-pool handling

When `EXAM_QUESTIONS` is empty (no PDFs ingested yet):
- Home shows an amber notice with the pipeline instructions.
- `renderDiffHome` shows "기출 데이터 미입력" and hides round buttons.
- `renderYearHome` shows the same empty state.

## View object & navigation

```js
{mode:'diff', level:'beginner'|'intermediate'|'advanced', round:1..10}
{mode:'year', code:'20231015' | '2023-26'}   // session code
```

Each entry function **must call `pureView(input)`** before `navigate({name:'X', ...view})` to avoid re-injecting the previous `name`.

Round key in `state.rounds` is `viewKey(view)`:
- `diff:beginner:1`, `diff:intermediate:3`, `diff:advanced:10`
- `year:20231015` or `year:2023-26`

## State shape

```js
state = {
  rounds: { [viewKey]: {
    view,
    ids,                   // string IDs from EXAM_QS, length is round-specific
    answers, flags, cursor,
    startedAt, durationSec,
    countdownThreshold,    // null = normal, else int seconds from COUNTDOWN_OPTIONS
    finished, score, passed, correct,
    subjectCorrect, subjectTotal, finishedAt, autoSubmitted
  }},
  wrongIds: [],
  activeRound: null
}
```

Schema-breaking change → bump `STORAGE_KEY` (e.g. `_v2`).

## Timer & countdown

Same engine as VoltPass:
- One `setInterval` (`timerHandle`), 1-second tick, attached in `attachTimer()`.
- Total timer = `startedAt + durationSec` (durable across reloads).
- Per-question timer uses in-memory `questionEnteredAt`; reset on every `enterQuestion()`.
- `QSEC = 50` for countdown mode (matches 100min/120q pace).
- Auto-advance at `qElapsed >= QSEC`. **Last question is exempt** — never auto-submits.
- `deactivateCountdown()` is the single cleanup point.
- Length-dependent UI must use `rec.ids.length` / `TOTAL` / `LAST`. Year-mode sessions may have <120 questions if some PDFs were partial.

## Conventions

- All user-facing strings are Korean.
- Question/option text via `escapeHtml()`; `STUDY_NOTES` bodies are trusted raw HTML (use `formula` class for inline equations).
- 주택관리사(보) 1차 시험 출제기준은 한국산업인력공단 고시 기준. STUDY_NOTES 갱신 시 최신 출제기준과 시행규칙(공동주택관리법령) 확인 필요.
- Adding/fixing questions: edit source under `data/questions_classified.json` (or tune `scripts/parse_pdf.py` filters) and re-run `build_data_js.py`. Do **not** hand-edit `data/questions.js` — it's auto-generated.
- `data/out/` is gitignored intermediate artifacts; only `questions.js`, `questions.json`, `questions_classified.json`, `parse_report.txt` should be committed.
