#!/usr/bin/env python3
"""Shows that each rule of family_check.py can fail: a copy of a project that keeps the rule is broken on purpose.

usage: test_family_check.py ROOT     (the repositories side by side, as family_check.py takes them; they are not changed)
"""
import pathlib
import re
import shutil
import sys
import tempfile
import tomllib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import family_check as fc

HERE = pathlib.Path(__file__).resolve().parent
FAMILY = tomllib.loads((HERE / "family.toml").read_text(encoding="utf-8"))
# Read here, not through family_check.py, so that Q10 comparing with another version fails its case.
RELEASED = tomllib.loads((HERE.parent / "python" / "sciforge-build" / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


class Inert(Exception):
    """A mutation that changed nothing: its case shows nothing, and fails."""


def sub(file, pattern, text, flags=re.M):
    def change(root):
        path = root / file
        old = path.read_text(encoding="utf-8")
        new = re.sub(pattern, text, old, flags=flags)
        if new == old:
            raise Inert(f"the mutation of {file} changed nothing")
        path.write_text(new, encoding="utf-8")
    return change


def drop(file):
    return lambda root: (root / file).unlink()


def add(file, text):
    def change(root):
        (root / file).parent.mkdir(parents=True, exist_ok=True)
        (root / file).write_text(text, encoding="utf-8")
    return change


def both(*changes):
    return lambda root: [c(root) for c in changes]


CI = ".github/workflows/ci.yml"
YEAR = "docs/site/developer/versioning.md"
LONG = ".github/workflows/fuzz-long.yml"
# rule, project, what repairs it first (None: it is kept already), what breaks it, the key reported
CASES = [
    ("Q1", "NumericAL", add("include/numerical/checks.hpp", "#ifdef __FAST_MATH__\n#error \"no\"\n#endif\n"), drop("include/numerical/checks.hpp"), "headers"),
    ("Q2", "SciLex", None, sub("RELEASING.md", "^## Correctness record", "## Record"), "Correctness record"),
    ("Q3", "LogicAL", None, both(sub(CI, "REQUIRE", "WISH"), sub(LONG, "REQUIRE", "WISH")), "oracle"),
    ("Q3", "LogicAL", None, sub(LONG, "cron:", "never:"), "schedule"),
    ("Q4", "AlgebraicAL", None, sub("Makefile", "^(QUALITY_COMMIT.*) coverage-gate", r"\1"), "coverage-gate"),
    ("Q5", "LogicAL", None, add("include/logical/core/luck.hpp", "std::random_device luck;\n"), "include/logical/core/luck.hpp"),
    ("Q6", "REAL", None, sub("include/real/core/program.hpp", r"^  class error$", "  class oops"), "root"),
    ("Q7", "LogicAL", None, drop("include/logical/core/stop.hpp"), "stop.hpp"),
    ("Q8", "LogicAL", None, sub("pyproject.toml", "cp314t", "cp314"), "wheels"),
    ("Q9", "SciLex", None, drop("python/scilex/py.typed"), "py.typed"),
    ("Q10", "LogicAL", sub("CMakeLists.txt", r'SCIFORGE_TAG "v[0-9.]+"', f'SCIFORGE_TAG "v{RELEASED}"'),
     sub("CMakeLists.txt", r'SCIFORGE_TAG "v[0-9.]+"', 'SCIFORGE_TAG "v2026.9.0"'), "SCIFORGE_TAG"),
    ("Q11", "LogicAL", None, sub("CMakeLists.txt", "SameMinorVersion", "SameMajorVersion"), "COMPATIBILITY"),
    ("Q11", "REAL", None, sub(YEAR, "first release of a year", "first release of a month"), "policy"),
    ("Q12", "REAL", None, sub("include/real/version.hpp", r"#\s*error", "#warning"), "standard"),
    ("Q13", "NumericAL", None, sub("MANIFEST.in", " NOTICE", ""), "sdist"),
    ("Q14", "REAL", None, sub("Makefile", "^check-layers:", "layers:"), "check-layers"),
    ("Q15", "AlgebraicAL", None, sub(CI, "^permissions:", "rights:"), "ci.yml"),
    ("Q16", "LogicAL", None, sub("CMakeLists.txt", "-Wshadow ", ""), "-Wshadow"),
    ("Q17", "LogicAL", None, sub(CI, "^  commits:", "  history:"), "commits"),
    ("Q18", "LogicAL", sub("SECURITY.md", "starts no thread", "starts threads in its races"), sub("SECURITY.md", "starts threads in its races", "starts no thread"), "threads"),
    ("F1", "LogicAL", None, drop("SECURITY.md"), "SECURITY.md"),
    ("F2", "AlgebraicAL", None, add("misc/a.txt", "a"), "misc"),
    ("F3", "AlgebraicAL", None, sub("Makefile", "^sanitize:", "clean-run:"), "sanitize"),
    ("F4", "AlgebraicAL", None, sub("Makefile", "^(QUALITY_PUSH.*) sanitize", r"\1"), "PUSH:sanitize"),
    ("F5", "LogicAL", None, sub(CI, "^  fuzz:", "  hunt:"), "ci.yml:fuzz"),
    ("F6", "NumericAL", None, sub("README.md", "^## Install$", "## Setting up"), "Install"),
    ("F7", "LogicAL", None, sub("CHANGELOG.md", "^### Added", "### Novelties"), "Novelties"),
    ("F8", "AlgebraicAL", None, sub("include/algebraical/core/stop.hpp", "ALGEBRAICAL_CORE_STOP_HPP", "STOP_HPP"), "guard"),
    ("F9", "NumericAL", None, sub("python/numerical/__init__.py", "^def get_include", "def include_directory"), "get_include"),
    ("F10", "LogicAL", None, sub("pyproject.toml", '"setuptools>=77"', '"setuptools>=60"'), "setuptools"),
]


def main():
    if len(sys.argv) != 2:
        print(__doc__.strip().splitlines()[-1], file=sys.stderr)
        return 2
    root = pathlib.Path(sys.argv[1])
    entries = {p["name"]: p for p in FAMILY["project"]}
    failed = 0
    for identifier, name, repair, change, key in CASES:
        entry = dict(entries[name])
        source = root / entry.pop("dir")
        with tempfile.TemporaryDirectory() as scratch:
            copy = pathlib.Path(scratch) / "copy"
            shutil.copytree(source, copy, ignore=shutil.ignore_patterns(".git", "build", "ucd", "vendor*", "corpus"))
            keys = lambda: {f.key for f in fc.check([fc.Project(path=copy, **entry)], FAMILY["form"], [identifier])}
            try:
                if repair:
                    repair(copy)
                before = keys()
                change(copy)
                after = keys()
                good, why = key not in before and key in after, ""
            except Inert as inert:
                good, why = False, f" ({inert})"
        failed += not good
        print(f"{'ok  ' if good else 'FAIL'} {identifier} {name}: {key}{why}")
    untested = set(fc.RULES) - {c[0] for c in CASES}
    if untested:
        print("rules never shown to fail:", ", ".join(sorted(untested)))
    print(f"{len(CASES) - failed} of {len(CASES)} mutations seen")
    return 1 if failed or untested else 0


if __name__ == "__main__":
    sys.exit(main())
