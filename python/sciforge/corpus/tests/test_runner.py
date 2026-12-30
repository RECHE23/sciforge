"""The runner's self-test: a mini internal corpus where each of the five statuses is exercised at least
once, driven by stub engine/oracle functions. The runner proves it classifies end-to-end before any
real corpus is loaded. Plus the TOML and Fowler-.dat loaders round-trip.
"""

import os
import tempfile
import unittest

from sciforge.corpus import (
    BUG,
    EXCLUDED_BY_DESIGN,
    INTENTIONAL_DIVERGENCE,
    OUT_OF_CONTRACT,
    PASS,
    Case,
    Manifest,
    SchemaError,
    UNSTATED,
)
from sciforge.corpus.runner import (
    load_cases_dat,
    load_cases_rust_toml,
    load_cases_toml,
    re_like_engine,
    run_corpus,
)


def _stub(table):
    """An engine/oracle driver that looks up a pre-programmed observable by pattern."""
    return lambda pattern, text, api, flags: table[pattern]


def _manifest(**over):
    base = dict(origin="mini", sha256="x", license="MIT", attribution="a", retrieved="2026-07-03",
                semantics="leftmost-first", type="text", api="search", oracle="python_re")
    base.update(over)
    return Manifest(**base).validate()


class TestFiveStatusSelfTest(unittest.TestCase):
    def test_every_status_is_reached(self):
        # Corpus A (leftmost-first): pass, bug, excluded_by_design, intentional_divergence.
        cases_a = [
            Case(pattern="pass", input="x", expected={"span": [0, 1]}),
            Case(pattern="bug", input="x", expected={"span": [0, 1]}),
            Case(pattern="backref", input="x", expected={"span": [0, 2]}, requires="backreference"),
            Case(pattern="ext", input="x", expected={"span": [0, 3]},
                 status_expected={"status": INTENTIONAL_DIVERGENCE, "reason": "\\< extension",
                                  "link": "div_wordedge"}),
        ]
        engine_a = _stub({"pass": {"span": [0, 1]}, "bug": {"span": [0, 9]},
                          "backref": None, "ext": {"span": [0, 3]}})
        oracle_a = _stub({"pass": {"span": [0, 1]}, "bug": {"span": [0, 1]},
                          "backref": {"span": [0, 2]}, "ext": "error"})  # re rejects the extension
        report_a = run_corpus(cases_a, _manifest(), engine=engine_a, oracle=oracle_a)
        counts_a = report_a.counts()
        self.assertEqual(counts_a[PASS], 1)
        self.assertEqual(counts_a[BUG], 1)
        self.assertEqual(counts_a[EXCLUDED_BY_DESIGN], 1)
        self.assertEqual(counts_a[INTENTIONAL_DIVERGENCE], 1)

        # Corpus B (leftmost-longest origin, leftmost-first oracle): out_of_contract.
        cases_b = [Case(pattern="a|ab", input="ab", expected={"span": [0, 2]})]  # RE2 stored "ab"
        engine_b = _stub({"a|ab": {"span": [0, 1]}})   # real: leftmost-first "a"
        oracle_b = _stub({"a|ab": {"span": [0, 1]}})   # re:   leftmost-first "a"
        report_b = run_corpus(cases_b, _manifest(semantics="leftmost-longest"),
                              engine=engine_b, oracle=oracle_b)
        self.assertEqual(report_b.counts()[OUT_OF_CONTRACT], 1)

        # All five statuses were reached across the two mini-corpora.
        reached = set()
        for report in (report_a, report_b):
            reached.update(r.status for r in report.results)
        self.assertEqual(reached, {PASS, BUG, EXCLUDED_BY_DESIGN, INTENTIONAL_DIVERGENCE, OUT_OF_CONTRACT})

    def test_real_only_uses_stored_expected_as_oracle(self):
        # With oracle == real_only the stored expectation IS the authority; a match passes, a miss bugs.
        cases = [Case(pattern="ok", input="x", expected={"span": [0, 1]}),
                 Case(pattern="ko", input="x", expected={"span": [0, 1]})]
        engine = _stub({"ok": {"span": [0, 1]}, "ko": None})
        report = run_corpus(cases, _manifest(oracle="real_only"), engine=engine, oracle=None)
        self.assertEqual(report.counts()[PASS], 1)
        self.assertEqual(report.counts()[BUG], 1)


class TestRunnerKeepsGoing(unittest.TestCase):
    def test_an_override_with_another_status_is_that_status(self):
        # Excluded by design with its reason: engine and oracle differ, and the case is not a bug.
        cases = [Case(pattern="lookbehind", input="x",
                      status_expected={"status": EXCLUDED_BY_DESIGN, "reason": "unbounded lookbehind"})]
        report = run_corpus(cases, _manifest(), engine=_stub({"lookbehind": "error"}),
                            oracle=_stub({"lookbehind": {"span": [0, 1], "groups": []}}))
        self.assertEqual(report.results[0].status, EXCLUDED_BY_DESIGN)

    def test_a_driver_that_raises_is_that_case_s_outcome(self):
        # One case crashes the engine: it is a bug with the exception as its observable, and the next
        # case still runs.
        def engine(pattern, text, api, flags):
            if pattern == "crash":
                raise RuntimeError("boom")
            return None

        cases = [Case(pattern="crash", input="x"), Case(pattern="fine", input="x")]
        report = run_corpus(cases, _manifest(), engine=engine, oracle=lambda *_: None)
        self.assertEqual([result.status for result in report.results], [BUG, PASS])
        self.assertEqual(report.results[0].real_result, {"exception": "RuntimeError"})


class TestLoaders(unittest.TestCase):
    def test_toml_round_trip(self):
        doc = (
            '[manifest]\n'
            'origin = "u"\nsha256 = "s"\nlicense = "MIT"\nattribution = "a"\n'
            'retrieved = "2026-07-03"\nsemantics = "leftmost-first"\ntype = "text"\n'
            'api = "search"\noracle = "python_re"\n\n'
            '[[case]]\npattern = "a+"\ninput = "aaa"\nflags = ["icase"]\n'
            'expected = { span = [0, 3] }\n'
        )
        with tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False) as handle:
            handle.write(doc)
            path = handle.name
        try:
            manifest, cases = load_cases_toml(path)
            self.assertEqual(manifest.semantics, "leftmost-first")
            self.assertEqual(len(cases), 1)
            self.assertEqual(cases[0].pattern, "a+")
            self.assertEqual(cases[0].flags, ["icase"])
        finally:
            os.unlink(path)

    def _load(self, cases, oracle="real_only"):
        doc = (
            '[manifest]\n'
            'origin = "u"\nsha256 = "s"\nlicense = "MIT"\nattribution = "a"\n'
            f'retrieved = "2026-07-03"\nsemantics = "leftmost-first"\ntype = "text"\napi = "search"\noracle = "{oracle}"\n\n'
            + cases
        )
        with tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False) as handle:
            handle.write(doc)
            path = handle.name
        try:
            return load_cases_toml(path)
        finally:
            os.unlink(path)

    def test_toml_mistyped_key_refused(self):
        with self.assertRaisesRegex(SchemaError, "unknown key.*expeced"):
            self._load('[[case]]\npattern = "a"\ninput = "b"\nexpeced = { span = [0, 1] }\n')

    def test_toml_real_only_needs_an_expectation(self):
        with self.assertRaisesRegex(SchemaError, "real_only"):
            self._load('[[case]]\npattern = "a"\ninput = "b"\n')

    def test_toml_no_match_stated(self):
        _, cases = self._load('[[case]]\npattern = "a"\ninput = "b"\nno_match = true\n')
        self.assertIsNone(cases[0].expected)
        with self.assertRaisesRegex(SchemaError, "expected and no_match"):
            self._load('[[case]]\npattern = "a"\ninput = "a"\nno_match = true\nexpected = { span = [0, 1] }\n')

    def test_toml_unstated_under_an_oracle(self):
        _, cases = self._load('[[case]]\npattern = "a"\ninput = "b"\n', oracle="python_re")
        self.assertIs(cases[0].expected, UNSTATED)

    def test_run_records_its_mode(self):
        manifest = _manifest()
        cases = [Case(pattern="a", input="a")]
        stub = _stub({"a": {"span": [0, 1], "groups": []}})
        self.assertEqual(run_corpus(cases, manifest, engine=stub, oracle=stub).mode, "static")
        self.assertEqual(run_corpus(cases, manifest, engine=stub, oracle=stub, mode="exhaustive").mode, "exhaustive")
        with self.assertRaises(SchemaError):
            run_corpus(cases, manifest, engine=stub, oracle=stub, mode="sweep")

    def test_a_crash_is_a_bug_whatever_the_case_says(self):
        def crash(pattern, text, api, flags):
            raise RuntimeError("engine down")
        case = Case(pattern="a", input="a", status_expected={"status": PASS, "reason": "known"}).validate()
        report = run_corpus([case], _manifest(), engine=crash, oracle=_stub({"a": None}))
        self.assertEqual(report.results[0].status, BUG)

    def test_run_real_only_refuses_an_unstated_case(self):
        manifest = Manifest(origin="u", sha256="s", license="MIT", attribution="a", retrieved="2026-07-03",
                            semantics="leftmost-first", type="text", api="search", oracle="real_only").validate()
        with self.assertRaisesRegex(SchemaError, "no expectation"):
            run_corpus([Case(pattern="a", input="b")], manifest, engine=_stub({"a": None}), oracle=None)
        report = run_corpus([Case(pattern="a", input="b", expected=None)], manifest,
                            engine=_stub({"a": None}), oracle=None)
        self.assertEqual(report.results[0].status, PASS)

    def test_dat_adapter(self):
        # Lines in the Fowler layout, read as Go's testFowler reads them: fields split on RUNS of tabs,
        # NULL empty, SAME the previous pattern, $ C escapes, control and :comment: prefixes, i icase,
        # E as written and L quoted, B (basic) and NIL lines not run, a POSIX error code a rejection.
        data = "\n".join([
            "# a comment",
            "NOTE something",
            "BE\ta...b\t\tabababbb\t\t(2,7)",
            "E\t(a)|(b)\t\tb\t\t(0,1)(?,?)(0,1)",
            "E\tSAME\t\tc\t\tNOMATCH",
            "E\ta{1\t\tNULL\tEBRACE",
            "BE$\t\\na\t\t\\x01a\t(1,2)",
            "{E\ta+\taa\t(0,2)",
            "}",
            ":HA#1:E\tx\tx\t(0,1)",
            "Ei\tA\ta\t(0,1)",
            "L\ta.b\ta.b\t(0,3)",
            "B\t\\(a\\)\ta\t(0,1)(0,1)",
            "E\ta\tNIL\t(0,1)",
            "C\tde_DE\t\t",
        ])
        with tempfile.NamedTemporaryFile("w", suffix=".dat", delete=False) as handle:
            handle.write(data)
            path = handle.name
        try:
            cases, filtered = load_cases_dat(path, _manifest(semantics="posix"), with_filtered=True)
            self.assertEqual(filtered, 2)  # the B-only line and the NIL line
            read = [(case.pattern, case.input, case.expected, case.flags) for case in cases]
            self.assertEqual(read, [
                ("a...b", "abababbb", {"span": [2, 7], "groups": []}, []),
                ("(a)|(b)", "b", {"span": [0, 1], "groups": [[-1, -1], [0, 1]]}, []),
                ("(a)|(b)", "c", None, []),
                ("a{1", "", "error", []),
                ("\na", "\x01a", {"span": [1, 2], "groups": []}, []),
                ("a+", "aa", {"span": [0, 2], "groups": []}, []),
                ("x", "x", {"span": [0, 1], "groups": []}, []),
                ("A", "a", {"span": [0, 1], "groups": []}, ["icase"]),
                ("a\\.b", "a.b", {"span": [0, 3], "groups": []}, []),
            ])
            self.assertEqual(load_cases_dat(path, _manifest(semantics="posix")), cases)
        finally:
            os.unlink(path)

    def test_rust_toml_adapter(self):
        # The rust-regex shape: [[test]] with regex/haystack/matches (a list of matches, each a group-0
        # span or a list of group spans). anchored / bounds / non-utf8 tests are filtered and counted.
        doc = "\n".join([
            '[[test]]', 'name = "a"', "regex = 'a(b)'", 'haystack = "ab"',
            'matches = [[[0, 2], [1, 2]]]', 'unicode = false',
            '',
            '[[test]]', 'name = "b"', "regex = 'a'", 'haystack = "aa"',
            'matches = [[0, 1], [1, 2]]',
            '',
            '[[test]]', 'name = "skip"', "regex = 'a'", 'haystack = "a"',
            'matches = [[0, 1]]', 'anchored = true',   # out-of-API -> filtered
        ])
        with tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False) as handle:
            handle.write(doc)
            path = handle.name
        try:
            cases, filtered = load_cases_rust_toml(path)
            self.assertEqual(filtered, 1)               # the anchored test is filtered
            self.assertEqual(len(cases), 2)
            self.assertEqual(cases[0].flags, ["ascii"])  # unicode=false -> ascii
            self.assertEqual(cases[0].expected, [{"span": [0, 2], "groups": [[1, 2]]}])
            self.assertEqual(cases[1].expected,
                             [{"span": [0, 1], "groups": []}, {"span": [1, 2], "groups": []}])
        finally:
            os.unlink(path)

    def test_rust_byte_offsets_become_character_indices(self):
        # Rust reports byte offsets; a str engine reports characters. é is two bytes: the `a` after it
        # is bytes [2, 3] and characters [1, 2]. A match that ends inside é has no str form.
        doc = "\n".join([
            '[[test]]', 'name = "after"', "regex = 'a'", 'haystack = "éa"', 'matches = [[2, 3]]',
            '',
            '[[test]]', 'name = "split"', "regex = '.'", 'haystack = "é"', 'matches = [[0, 1]]',
        ])
        with tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False, encoding="utf-8") as handle:
            handle.write(doc)
            path = handle.name
        try:
            cases, filtered = load_cases_rust_toml(path)
            self.assertEqual(filtered, 1)
            self.assertEqual(cases[0].expected, [{"span": [1, 2], "groups": []}])
        finally:
            os.unlink(path)

    def test_re_like_engine_drives_a_module(self):
        # Any re-compatible module works; use the stdlib re as both engine and oracle -> all pass.
        import re
        cases = [Case(pattern="a(b)c", input="abc", expected=None)]
        driver = re_like_engine(re)
        report = run_corpus(cases, _manifest(), engine=driver, oracle=driver)
        self.assertEqual(report.counts()[PASS], 1)
        # the observable carries the group span too
        self.assertEqual(report.results[0].real_result["groups"], [[1, 2]])


class TestFlagMapping(unittest.TestCase):
    """The flag mapping must fail loudly, and the witness is the STORED authority.

    The defect this guards: `getattr(module, name.upper(), 0)` compiled `icase` to 0 on every
    module (none has ICASE), so engine and oracle ran case-SENSITIVELY, agreed, and passed --
    while the corpus's stored expectation said otherwise and nothing consulted it.
    """

    def test_icase_reaches_the_engine(self):
        # 'a' on "A" with icase must match [0,1] -- the corpus's stored answer. With the flag
        # dropped, re answers None; asserting the STORED expectation, not engine agreement, is
        # what catches the drop.
        import re
        driver = re_like_engine(re)
        self.assertEqual(driver("a", "A", "search", ["icase"]), {"span": [0, 1], "groups": []})

    def test_unknown_flag_is_a_schema_error(self):
        with self.assertRaises(SchemaError):
            Case(pattern="a", input="x", flags=["i"]).validate()  # short forms are not the vocabulary

    def test_unmapped_flag_raises_at_run(self):
        # Defence in depth: a driver called without validate() still cannot compile a flag to 0.
        import re
        driver = re_like_engine(re)
        with self.assertRaises(KeyError):
            driver("a", "A", "search", ["not-a-flag"])


if __name__ == "__main__":
    unittest.main()
