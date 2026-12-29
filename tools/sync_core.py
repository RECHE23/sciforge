#!/usr/bin/env python3
"""Writes a library's copies of the headers of core/, or checks that they are still the source's.

usage: tools/sync_core.py NAMESPACE INCLUDE [HEADER ...] [--check]

INCLUDE is the library's include directory: core/error.hpp becomes INCLUDE/NAMESPACE/core/error.hpp, with the namespace, the
guard and the file's name in the place of `example`. Without a HEADER, those the library already has, so that a project's gate
names none. --check writes nothing and exits 1 when a copy differs or is absent: it needs this checkout and no network, and the
library needs neither to be used.
"""
import argparse
import difflib
import pathlib
import re
import sys

CORE = pathlib.Path(__file__).resolve().parent.parent / "core"


def copy_of(name, namespace):
    """The text of core/`name` for `namespace`."""
    text = (CORE / name).read_text(encoding="utf-8")
    return re.sub(r"EXAMPLE(?=_)", namespace.upper(), re.sub(r"\bexample\b", namespace, text))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("namespace")
    parser.add_argument("include", type=pathlib.Path)
    parser.add_argument("header", nargs="*")
    parser.add_argument("--check", action="store_true")
    options = parser.parse_args()
    known = sorted(p.name for p in CORE.glob("*.hpp"))
    if not re.fullmatch(r"[a-z][a-z0-9_]*", options.namespace):
        parser.error(f"not a namespace: {options.namespace}")
    if not options.include.is_dir():
        parser.error(f"no such directory: {options.include}")
    unknown = [h for h in options.header if h not in known]
    if unknown:
        parser.error(f"not in core/: {', '.join(unknown)} (it has {', '.join(known)})")
    place = options.include / options.namespace / "core"
    names = options.header or [n for n in known if (place / n).is_file()]
    if not names:
        parser.error(f"{place} has none of core/'s headers: name those it takes")
    differ = 0
    for name in names:
        path, wanted = place / name, copy_of(name, options.namespace)
        held = path.read_text(encoding="utf-8") if path.is_file() else ""
        if held == wanted:
            print(f"sync_core: {path} is core/{name}")
        elif options.check:
            differ += 1
            print(f"sync_core: {path} differs from core/{name}; change it there, and run this without --check")
            sys.stdout.writelines(difflib.unified_diff(wanted.splitlines(True), held.splitlines(True), f"core/{name}", str(path)))
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(wanted, encoding="utf-8")
            print(f"sync_core: {path} written")
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main())
