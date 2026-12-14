#!/usr/bin/env python3
"""Tests for build_baseline robustness (bughunt 14-12-2026, day-mode).

Run: python3 tests/test_build_baseline.py
"""
import sys
import tempfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))

import build_baseline as B  # noqa: E402

FAILS: list[str] = []


def check(name, cond):
    print(f"  {'PASS' if cond else 'FAIL'} :: {name}")
    if not cond:
        FAILS.append(name)


def test_empty_live_dir():
    orig_live, orig_out, orig_argv = B.LIVE_DIR, B.OUT_DIR, sys.argv[:]
    try:
        with tempfile.TemporaryDirectory() as d:
            B.LIVE_DIR = Path(d)
            B.OUT_DIR = Path(d) / "out"
            sys.argv = ["build_baseline.py"]
            try:
                rc = B.main()
            except Exception:
                rc = None
            check("empty dataset dir clean FAIL rc=1", rc == 1)
    finally:
        B.LIVE_DIR, B.OUT_DIR, sys.argv = orig_live, orig_out, orig_argv


def test_dcs_text_id():
    try:
        ok = B.dcs_text_id("12345_foo.csv") == 12345
    except Exception:
        ok = False
    check("dcs_text_id parses numeric prefix", ok)
    try:
        B.dcs_text_id("README.csv")
        res = ""
    except ValueError as e:
        res = str(e)
    except Exception:
        res = ""
    check("non-numeric filename named in error", "README.csv" in res)


def test_recall_identity():
    orig = B.LIVE_DIR
    try:
        with tempfile.TemporaryDirectory() as d:
            B.LIVE_DIR = Path(d)
            line = ("Divyāvadāna Divyāv, 13: 13;1;src text here;"
                    "Other Title, 2: 2;target text;GOOD;2\n")
            (Path(d) / "7_x.csv").write_text(line, encoding="utf-8")
            matches, _, _ = B.parse_file(Path(d) / "7_x.csv")
            check("sample parsed", len(matches) == 1)
            good = B.recall_check(matches, None)
            check("identical roundtrip 1.0",
                  good["parser_roundtrip_recall"] == 1.0)
            altered = [dict(matches[0], tgt_text="different target")]
            bad = B.recall_check(altered, None)
            check("altered tgt_text not a hit",
                  bad["parser_roundtrip_recall"] == 0.0)
    finally:
        B.LIVE_DIR = orig


def test_parse_truncated_group():
    with tempfile.TemporaryDirectory() as d:
        # Group = target label + text only (no verdict field): truncated
        # junk, not a match (ZJ1, 14-12-2026).
        line = ("Divyāvadāna Divyāv, 13: 13;1;src text here;"
                "Other Title, 2: 2;target text\n")
        p = Path(d) / "7_x.csv"
        p.write_text(line, encoding="utf-8")
        matches, _n_seg, n_bad = B.parse_file(p)
        check("verdict-less group not a match", len(matches) == 0)
        check("verdict-less group counted malformed", n_bad >= 1)


def main() -> int:
    test_empty_live_dir()
    test_dcs_text_id()
    test_recall_identity()
    test_parse_truncated_group()
    if FAILS:
        print(f"\n{len(FAILS)} FAILED: {FAILS}")
        return 1
    print("\nALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
