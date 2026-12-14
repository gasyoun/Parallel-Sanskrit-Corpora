# Bughunt findings — Parallel-Sanskrit-Corpora — 14.12.2026

_Created: 14-12-2026 · Last updated: 14-12-2026_
_Dr. Mārcis Gasūns_

Day-mode interactive hunt (MG present) of the bughunt rotation NEXT repo,
recent code: H6070 SA-RU aligner (`tools/align_sa_ru.py`,
`tools/align_sentences.py`, `tools/sandhi_tokenize.py`), H4707 baseline
builder (`tools/build_baseline.py`), H8764 secret-gate copies and workflows
(vendored canon — not hand-edited here; template lives in Uprava). Baseline
`33e825e` (v0.1.0), 7 code files / 1255 lines read. MG chose: this repo,
report + fix HIGH+MEDIUM same pass. Every candidate below was live-probed
before grading; two LOWs in touched files were fixed in the same pass.
Regression pins were authored first (red), then fixes (green) — same
commands both sides, §Pins.

## Premortem (before landing on `master`)

- Failure mode: scoring/tokenizer changes silently shift frozen alignment
  metrics. Signal: `align_sa_ru.py --check` FAIL. Mitigation verified:
  metrics identical post-fix (135 predicted / 310 gold / 4 correct,
  precision 0.0296); only `predictions.csv` quoting style changed on
  regeneration.
- Failure mode: `load_streams` now raises where it silently overwrote a
  duplicate `seg` row. Intended loud failure; the shipped fixture loads
  clean and `--check` passes.
- Failure mode: stricter `recall_check` identity reds the baseline
  `--check` on real data. Verified live against the real VisualDCS tree:
  200/200 round-trip, archive overlap 0.985 — PASS.
- Failure mode: new `tests.yml` workflow itself broken. YAML validated
  locally; secret-scan still judges the PR range.
- Point of no return: squash merge to `master`. No migrations or data
  mutations beyond regenerable `predictions.csv`; revert is one commit.

## HIGH

### F1 CLASS — empty/short transliterations fake lexical bridges
`tools/align_sentences.py` `lexical_overlap` (pre-fix line 81).
`transliterate_iast("xxx") == ""`, and `"" in r` is True for every RU
token: probe `lexical_overlap(["xxx"], "Совершенно постороннее …") == 0.2`.
Short outputs are the same shape: `axg -> аг`, substring of `бумага`.
Fix: `_sa_content_tokens` keeps a token only when input len ≥ 3 and
transliterated len ≥ 3; `_shared_count` additionally guards empty sides.
Class: `align()` scored blocks through the same code path per DP cell —
now all scoring goes through the one helper (`sa_sets` precompute).

### F2 CLASS — `split_clitic` eats the host-final vowel
`tools/sandhi_tokenize.py` `split_clitic` (pre-fix lines 41–50).
Probes: `dharmakṣetreca → [dharmakṣetr, ca]`,
`kurukṣetreca → [kurukṣetr, ca]`, `gacchana → [gacch, na]`,
`rāmasyaiva → [rāmasya, va]` (eva mis-split as va),
`pāṇḍavāścaiva → [pāṇḍavāśca, va]`. The host token the scorer bridges on
was corrupted on every plain vowel+clitic glue; the existing test only
asserted `"ca" in tokens`, masking it.
Fix: consonant-initial clitics (ca/na/va/hi) keep the host-final vowel
with the host; guṇa `a/ā + eva → aiva/āiva` strips only `iva`, keeping
the diphthong vowel with the host (`rāmasyaiva → rāmasya + eva`,
`pāṇḍavāścaiva → pāṇḍavāśca + eva`, ca stays fused in host — conservative
per the module docstring). Class: every clitic in `CLITICS` through the
same seam branch.

### F3 CLASS — `align()` re-transliterates per DP block (~25 s on the fixture)
`tools/align_sentences.py` `align`/`block_score` (pre-fix lines 112–117).
`evaluate` on the shipped 135×136 fixture: **24.88 s** pre-fix. Each of
the O(n·m·merges) block scores re-transliterated SA tokens and
re-tokenised RU sentences.
Fix: precompute per-sentence SA content sets, RU token sets and lengths
once; block scores union the cached sets. Post-fix evaluate: **~1.1–1.6 s**,
metrics byte-identical. Deterministic pin: transliteration call counter
≤ 40 on a 20×20 grid (pre-fix: thousands).

## MEDIUM

### F4 CLASS — `load_streams` silently overwrites duplicate rows; opaque crashes
`tools/align_sa_ru.py` `load_streams` (pre-fix lines 37–48). A second
`seg=sa` row for a group silently replaced the first (probe: first SA
sentence lost from streams/gold). Missing keys raised bare `KeyError`.
Fix: line-numbered `ValueError` for invalid JSON, missing
`group/seg/text` keys, and duplicate `seg` per group.

### F5 INSTANCE — hand-quoted `predictions.csv` corrupts on embedded quotes
`tools/align_sa_ru.py` main writer (pre-fix lines 105–112). Probe: a
sentence containing `"` round-trips through `csv.reader` garbled
(unescaped quotes shift the text). Fix: extracted `write_predictions`
on `csv.writer` + spreadsheet formula-injection guard (`_csv_cell`).
Sibling sweep: the repo's other CSV writers (`build_baseline`
sample/metrics) already use the `csv` module — this was the sole manual
site. `data/sa-ru-alignment/predictions.csv` regenerated (quoting style
only; `summary.json` unchanged).

### F6 CLASS — `build_baseline` crashes instead of failing clean
`tools/build_baseline.py`: empty dataset dir → `StopIteration` at the
`cols = next(iter(per_file.values()))` line; a non-numeric CSV filename →
bare `ValueError` from `int(...)` with no filename context. Fix:
`dcs_text_id()` named error (`expected '<numeric_id>_...'`) and an
empty-files guard returning clean `FAIL … return 1`. Also removed a
vestigial `if True` in `parse_file` (same-file sweep, cosmetic).

### F7 INSTANCE — sole mutable action tag; no CI ran the suites
`.github/workflows/dependabot-auto-merge.yml` used
`dependabot/fetch-metadata@v3` (mutable major tag) on a workflow holding
`contents: write` + `pull-requests: write`. Pinned to full SHA
`25dd0e34f4fe68f24cc83900b1fe3fe149efef98 # v3.1.0` (resolved via
`gh api repos/dependabot/fetch-metadata/git/ref/tags/v3`).
Class sweep: `grep uses:` — secret-scan's checkout/setup-python were
already SHA-pinned; this was the only mutable tag. Added `tests.yml`
(running both suites + byte-compile) with the same pinned SHAs: the
suites existed but nothing ran them, which is how F1/F2 shipped green.

### F8 CLASS — `recall_check` round-trip identity ignored text/delta
`tools/build_baseline.py` `recall_check` (pre-fix lines 215–221) matched
on line/seg/label/verdict only, despite the docstring's "re-found
identically". Probe: a sample row with altered `tgt_text` still counted
as a hit. Fix: identity now also requires `tgt_text` and `delta`.
Real-data `--check` still PASS (200/200, archive overlap 0.985).

## LOW (fixed in touched files)

- `sentences_sa` label-only fallback resurrected the label as a sentence
  (`sentences_sa("BhG 1.1") == ["BhG 1.1"]`); now returns `[]`.
- `align(ru_raw=[])` silently fell back via `or`; now `None`-check plus
  a length-mismatch `ValueError` (parallel-list contract).

## Checked, not findings

- Transliteration table: `y → й` is present (an initial misread of the
  wrapped list was discarded by probe; the green suite agrees).
- DP edges (`[]×[]`, SA-only, RU-only) cover every index exactly once.
- `parse_file` empty-verdict groups keep their delta and count as
  `verdict_other` — documented irregular-format handling, unchanged.
- `.githooks/secret_gate.py` is a vendored canon copy ("do not
  hand-edit per repo"); its diff paths always use `--unified=0`, so the
  context-line numbering shape is unreachable in gate use.

## Pins (same commands, pre-fix tree → post-fix tree)

- `python3 tests/test_aligner.py` — pre: 15 FAILs (unique) → post: ALL PASS.
- `python3 tests/test_build_baseline.py` — pre: 4 FAILs → post: ALL PASS.
- `python3 -m py_compile tools/*.py tests/*.py .githooks/*.py` — OK.
- `python3 tools/align_sa_ru.py tests/fixtures/bhagavadgita_sample60.jsonl --out data/sa-ru-alignment --check`
  — PASS, metrics identical to frozen summary.
- `python3 tools/build_baseline.py --check` (real VisualDCS sibling via
  temporary symlink, removed after) — PASS 200/200, archive 0.985.

## Residuals

None open at HIGH/MEDIUM/LOW-fixed level. Documented-not-fixed:
`tokenize("BhG 1.1") == ["bhg"]` on the direct API (pipeline drops
labels via `sentences_sa` first); `pāṇḍavāścaiva` keeps the fused `ca`
inside the host token (conservative by design).

_Dr. Mārcis Gasūns_

## Addendum 14-12-2026 (ZJ1 execution, same day)

Executing GTD row `ZJ1` (the two by-design residuals above) surfaced a
defect in this hunt's own landing: `tests/test_aligner.py` as merged by
PR #17 was truncated — no `main()` and no `test_eval_harness` — so the
`tests` CI job exited 0 without running a single check (vacuous pass;
`test_build_baseline.py` was intact). The truncation came from an
editing mishap during the hunt-day dedupe of doubled test blocks.
Restored here: `test_eval_harness` + `main()` calling every defined
test. With the runner restored, all PR #17 pins pass on the merged
sources (29 checks) — the code fixes were sound; only their CI
guard was absent.

ZJ1 dispositions:

- **`parse_file` verdict-less groups — FIXED.** A group with a target
  label and text but no verdict field (`len(body) < 2`) is truncated
  junk, now counted malformed instead of appended as a match.
  Delta-bearing `[text, '', delta]` groups still count. Real-data
  verdict distribution already implied zero such groups (GOOD+PARTLY
  summed to the match total), and `--check` still passes 200/200.
  Pin: `test_parse_truncated_group`.
- **`tokenize()` verse-label tokens — FIXED.** Direct-API
  `tokenize("BhG 1.1")` yielded `['bhg']`. `tokenize` now drops
  label stamps (ASCII letter chunk + digit-bearing chunk, or a single
  glued chunk) before stripping, mirroring `sentences_sa`; diacritic
  tokens are untouched. Pin: `test_tokenize_label_stamp`. Fixture
  metrics unchanged (`--check` PASS).

_Dr. Mārcis Gasūns_
