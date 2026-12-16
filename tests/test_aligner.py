#!/usr/bin/env python3
"""Tests for the H6070 SA-RU aligner parts — pure, no network, no siblings.

Run: python3 tests/test_aligner.py
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))

import align_sentences as al  # noqa: E402
from sandhi_tokenize import sentences_sa, split_clitic, tokenize  # noqa: E402

FAILS: list[str] = []


def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'} :: {name}")
    if not cond:
        FAILS.append(name)


def test_transliteration():
    check("dhṛtarāṣṭra", al.transliterate_iast("dhṛtarāṣṭra") == "дхритараштра")
    check("kurukṣetra", al.transliterate_iast("kurukṣetra") == "курукшетра")
    check("sañjaya", al.transliterate_iast("sañjaya") == "саньджайа")
    check("pāṇḍava", al.transliterate_iast("pāṇḍava") == "пандава")


def test_tokenizer():
    toks = tokenize("Dharmakṣetre kurukṣetre samavetā yuyutsavaḥ")
    check("lowercased", "dharmakṣetre" in toks)
    check("clitic split", "ca" in tokenize("dharmakṣetreca"))
    sents = sentences_sa(
        "dhṛtarāṣṭra uvāca । dharmakṣetre kurukṣetre ॥ BhG 1.1॥")
    check("danda split", len(sents) == 2)
    check("label dropped", all("BhG" not in s for s in sents))


def test_tokenize_label_stamp():
    check("verse label token dropped", tokenize("BhG 1.1") == [])
    toks = tokenize("dhṛtarāṣṭra uvāca BhG 1.1")
    check("label stamp mid-text dropped", "bhg" not in toks)
    toks2 = tokenize("dharmakṣetre kurukṣetre")
    check("plain tokens kept",
          "dharmakṣetre" in toks2 and "kurukṣetre" in toks2)


def test_tokenize_punctuation():
    # Punctuation alone does not turn a short Sanskrit word into a label.
    assert tokenize("yoga, iti.") == ["yoga", "iti"]
    assert tokenize("ca ; iti") == ["ca", "iti"]
    assert tokenize("rāma,sītā।guruḥ") == ["rāma", "sītā", "guruḥ"]
    assert tokenize("so'ham") == ["soham"]
    assert tokenize("BhG1.1॥ yoga; BhG 1.2") == ["yoga"]


def test_lexical_bridge():
    s = al.lexical_overlap(tokenize("dhṛtarāṣṭra uvāca"),
                           "Дхритараштра сказал: «О Санджая!")
    check("name bridges scripts", s >= 0.25)


def test_lexical_guard():
    # 'xxx' transliterates to '' (all chars unmapped); '' in r is always
    # True, so the empty string must never count as a shared token.
    s = al.lexical_overlap(["xxx"], "Совершенно постороннее предложение сюда")
    check("empty translit no bridge", s == 0.0)
    # 'axg' -> 'аг' (len 2): a 2-char output is substring bait ('бумага').
    s2 = al.lexical_overlap(["axg"], "бумага лежала на столе")
    check("short translit no bridge", s2 == 0.0)


def test_clitic_hosts():
    check("host keeps vowel (dharmakṣetreca)",
          split_clitic("dharmakṣetreca") == ["dharmakṣetre", "ca"])
    check("host keeps vowel (kurukṣetreca)",
          split_clitic("kurukṣetreca") == ["kurukṣetre", "ca"])
    check("host keeps vowel (gacchana)",
          split_clitic("gacchana") == ["gaccha", "na"])
    check("aiva -> host + eva",
          split_clitic("rāmasyaiva") == ["rāmasya", "eva"])
    check("caiva tail -> eva",
          split_clitic("pāṇḍavāścaiva") == ["pāṇḍavāśca", "eva"])
    check("tokenizer host intact", "dharmakṣetre" in tokenize("dharmakṣetreca"))


def test_label_only_sentence():
    check("label-only SA text yields no sentence",
          sentences_sa("BhG 1.1") == [])


def test_align_ru_raw_mismatch():
    try:
        al.align([["dhṛtarāṣṭra", "uvāca"]], ["Дхритараштра сказал"], ru_raw=[])
        ok = False
    except ValueError:
        ok = True
    check("ru_raw length mismatch raises ValueError", ok)


def test_align_translit_cached():
    # Perf pin without wall-clock: transliteration must be precomputed
    # once per SA token, not redone for every DP block.
    orig = al.transliterate_iast
    calls = [0]

    def counting(tok):
        calls[0] += 1
        return orig(tok)

    sa = [[f"word{i}x", f"word{i}y"] for i in range(20)]
    ru = ["Дхритараштра сказал слово"] * 20
    al.transliterate_iast = counting
    try:
        al.align(sa, ru)
    finally:
        al.transliterate_iast = orig
    check("transliteration precomputed once per token", calls[0] <= 40)


def test_dp_micro():
    """Three pādas + two RU sentences in order — the canonical verse shape."""
    sa = [tokenize(t) for t in [
        "dhṛtarāṣṭra uvāca",
        "dharmakṣetre kurukṣetre samavetā yuyutsavaḥ",
        "māmakāḥ pāṇḍavāścaiva kimakurvata sañjaya",
    ]]
    ru = ["Дхритараштра сказал: «О Санджая!",
          "Что сделали в жажде войны мои сыновья и сыновья Панду?"]
    blocks = al.align(sa, ru)
    # expected: (0,)↔(0,), (1,2)↔(1,) — merge block absorbs the pāda pair
    shape = [(a, b) for a, b in blocks if a and b]
    check("two blocks", len(shape) == 2)
    check("merge block present", any(len(a) == 2 for a, b in shape))
    check("no cross order", shape[0][0][0] == 0 and shape[0][1][0] == 0)


def test_load_streams_validation():
    import json
    import tempfile

    import align_sa_ru as A

    def expect_value_error(name, rows, needle=""):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "f.jsonl"
            p.write_text("\n".join(rows), encoding="utf-8")
            try:
                A.load_streams([p])
                res = ""
            except ValueError as e:
                res = str(e)
            except Exception as e:  # wrong exception type is a failure
                res = f"WRONG:{type(e).__name__}"
            check(name, needle in res)

    def row(group, seg, text):
        return json.dumps({"group": group, "seg": seg, "text": text},
                          ensure_ascii=False)

    sa_row = row("g1", "sa", "dhṛtarāṣṭra uvāca ।")
    ru_row = row("g1", "ru", "Дхритараштра сказал.")
    dup = row("g1", "sa", "dharmakṣetre kurukṣetre ।")
    expect_value_error("duplicate seg raises", [sa_row, dup, ru_row], "duplicate")
    expect_value_error("missing text raises",
                       ['{"group":"g1","seg":"sa"}', ru_row], "missing")
    expect_value_error("bad json raises", ["{not json", ru_row], "invalid JSON")


def test_write_predictions_csv():
    import csv
    import tempfile

    import align_sa_ru as A

    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "pred.csv"
        sa_sents = ['Он сказал: "О Санджая", слушай\nвторая строка', "normāls"]
        ru_sents = ["=2+5+cmd", "обычный текст"]
        try:
            A.write_predictions(out, [((0,), (0,)), ((1,), (1,))],
                                sa_sents, ru_sents, {(0, 0)})
            with out.open(encoding="utf-8", newline="") as fh:
                rows = list(csv.reader(fh))
            ok = (rows[0] == ["sa_idx", "ru_idx", "sa_text", "ru_text", "in_gold"]
                  and rows[1][2] == sa_sents[0]
                  and rows[1][3] == "'=2+5+cmd"
                  and rows[1][4] == "1" and rows[2][4] == "0")
        except Exception:
            ok = False
        check("predictions csv quoting + formula guard", ok)


def test_eval_harness():
    """Group-derived gold on a synthetic two-verse stream."""
    fixture = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / \
        "bhagavadgita_sample60.jsonl"
    if not fixture.is_file():
        check("fixture present (skipped)", True)
        return
    import align_sa_ru as A
    sa, ru, gold = A.load_streams([fixture])
    check("streams non-empty", len(sa) > 50 and len(ru) > 50)
    check("gold cross-product sane", 0 < len(gold) < len(sa) * len(ru))


def main() -> int:
    test_transliteration()
    test_tokenizer()
    test_tokenize_label_stamp()
    test_tokenize_punctuation()
    test_lexical_bridge()
    test_lexical_guard()
    test_clitic_hosts()
    test_label_only_sentence()
    test_align_ru_raw_mismatch()
    test_align_translit_cached()
    test_dp_micro()
    test_load_streams_validation()
    test_write_predictions_csv()
    test_eval_harness()
    if FAILS:
        print(f"\n{len(FAILS)} FAILED: {FAILS}")
        return 1
    print("\nALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())


