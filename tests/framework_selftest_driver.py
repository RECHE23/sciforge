#!/usr/bin/env python3
"""Drive the framework meta-test child once per scenario, asserting the harness's FAILURE paths.

The child (tests/framework_selftest.cpp) runs one scenario named on argv and returns run_all()'s exit
code. This driver proves the classic blind spot is covered: that a failed assertion is actually counted,
that EXPECT_THROWS fails when nothing throws, that the exit code is non-zero on failure and zero on
success, and that the printed check counts are exact.

Usage: framework_selftest_driver.py <child-binary> [scenario]   (one scenario, or all)
"""

import subprocess
import sys

# scenario -> (expected exit code, a substring the summary line must contain)
SCENARIOS = {
    "pass":               (0, "0 checks failed"),
    "expect_false":       (1, "1 checks failed"),
    "eq_mismatch":        (1, "1 checks failed"),
    "throws_on_nonthrow": (1, "1 checks failed"),
    "mixed_sign_equal":   (0, "2 checks passed | 0 checks failed"),
    "mixed_sign_negative": (1, "1 checks failed"),
    "counts":             (1, "2 checks passed | 1 checks failed"),
    "no_tests":           (1, "FAILED (no test registered)"),
    "cstring_equal":      (0, "2 checks passed | 0 checks failed"),
    "cstring_mismatch":   (1, "0 checks passed | 2 checks failed"),
    "near":               (1, "1 checks passed | 2 checks failed"),
    "near_infinite":      (1, "2 checks passed | 1 checks failed"),
    "byte_pointers":      (1, "0 checks passed | 1 checks failed"),
    "printed_values":     (1, "0 checks passed | 2 checks failed"),
    "filter":             (0, "1 tests | 0 checks passed | 0 checks failed"),
    "filter_argv":        (0, "1 tests | 0 checks passed | 0 checks failed"),
    "filter_none":        (1, "FAILED (no test registered whose name holds no such test)"),
    # A crash (None: any failing exit, a signal included) keeps the failure printed before it and names the test
    # and its last check, even with stdout redirected to a file, where it is fully buffered.
    "crash":              (None, "CRASH [selftest_scenario] signal"),
    "segv":               (None, "CRASH [selftest_scenario] signal"),
    "fpe":                (None, "CRASH [selftest_scenario] signal"),
    "ill":                (None, "CRASH [selftest_scenario] signal"),
    "killed":             (None, "FAIL"),
    "escaped_exception":  (1, "[selftest_scenario] unexpected exception after this check: boom"),
}

# Lines a scenario's output must hold besides its summary.
ALSO = {
    "byte_pointers": ["actual: 0x", "expected: 0x"],
    "printed_values": ["actual: 0.30000000000000004, expected: 0.29999999999999999", "actual: 65, expected: 66"],
    "crash": ["FAIL", "after the check at", "framework_selftest.cpp:"],
    "escaped_exception": ["framework_selftest.cpp:"],
}


def main():
    if len(sys.argv) not in (2, 3):
        print("usage: framework_selftest_driver.py <child-binary> [scenario]", file=sys.stderr)
        return 2
    child = sys.argv[1]
    failures = 0
    chosen = {sys.argv[2]: SCENARIOS[sys.argv[2]]} if len(sys.argv) == 3 else SCENARIOS
    for scenario, (want_rc, want_str) in chosen.items():
        proc = subprocess.run([child, scenario], capture_output=True, text=True)
        if (proc.returncode == 0) if want_rc is None else (proc.returncode != want_rc):
            print(f"FAIL {scenario}: exit {proc.returncode} != {want_rc}")
            failures += 1
        for wanted in [want_str] + ALSO.get(scenario, []):
            if wanted not in proc.stdout:
                print(f"FAIL {scenario}: output missing {wanted!r} in: {proc.stdout.strip()}")
                failures += 1
    if failures:
        print(f"framework-selftest: {failures} check(s) failed")
        return 1
    print(f"framework-selftest: all {len(chosen)} failure/success paths detected")
    return 0


if __name__ == "__main__":
    sys.exit(main())
