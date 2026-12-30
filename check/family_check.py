#!/usr/bin/env python3
"""Compares the projects of the family with the common form, and lists every departure.

usage: family_check.py [ROOT] [--config FILE] [--rule ID ...] [--project NAME ...] [--write DIR]

ROOT holds the repositories side by side (default: the directory above this repository). Read-only: it opens files and asks
git for the commit; it runs nothing of theirs and needs only Python 3.11. The rules and their ids are CONVENTIONS.md's.
family.toml names the projects and the accepted exceptions, each with its reason. A finding is

    departure   the project differs from the common form, and no exception says why
    accepted    it differs, family.toml says why, and the maintainer agreed
    proposed    the same, before the maintainer has agreed: it still counts against the exit status
    stale       an exception that matches nothing any more: delete it

Exit status: 0 when nothing departs, 1 on a departure, a proposed or a stale exception, 2 on a usage error.
"""
import argparse
import fnmatch
import pathlib
import re
import subprocess
import sys
import tomllib
from dataclasses import dataclass, field

RULES = {}  # id -> (title, function)
# The version the release writes, so that no release leaves Q10 comparing with the one before it.
RELEASED = pathlib.Path(__file__).resolve().parent.parent / "python" / "sciforge-build" / "pyproject.toml"


def latest_sciforge():
    """The SciForge version every project pins: the one this checkout releases."""
    return tomllib.loads(RELEASED.read_text(encoding="utf-8"))["project"]["version"]


def rule(identifier, title):
    def register(function):
        RULES[identifier] = (title, function)
        return function
    return register


@dataclass
class Finding:
    rule: str
    project: str
    key: str            # what an exception names: a file, a target, a job, a section
    message: str
    where: str = ""     # file:line
    status: str = "departure"   # or "accepted", "proposed"
    reason: str = ""


@dataclass
class Project:
    name: str
    path: pathlib.Path
    ns: str
    python: str = "python"
    constexpr: bool = False     # promises that every algorithm runs in a constant expression
    layered: bool = False       # declares layers one may include only downwards
    doubles: bool = False       # takes or returns floating-point numbers it reasons about
    searches: bool = False      # has computations whose time has no useful bound
    breaks: str = "month"       # whose first release may break code: "month" or "year"
    policy: str = "RELEASING.md"
    third_party: bool = False   # follows third-party code or data closely enough to owe a notice
    only: tuple = ()            # the rules that apply, for a project that is no library; all of them when empty
    root_files: tuple = ()      # its own list of root files, when it is no library
    cache: dict = field(default_factory=dict)

    def text(self, relative):
        if relative not in self.cache:
            file = self.path / relative
            self.cache[relative] = file.read_text(encoding="utf-8", errors="replace") if file.is_file() else None
        return self.cache[relative]

    def has(self, relative):
        return (self.path / relative).exists()

    def find(self, relative, pattern):
        """The first line of a file that matches: "file:line", or the empty string."""
        for number, line in enumerate((self.text(relative) or "").splitlines(), 1):
            if re.search(pattern, line):
                return f"{relative}:{number}"
        return ""

    @property
    def headers(self):
        if "headers" not in self.cache:
            base = self.path / "include"
            self.cache["headers"] = [str(p.relative_to(self.path)) for p in sorted((base / self.ns).rglob("*.hpp"))]
        return self.cache["headers"]

    def workflows(self):
        return [str(p.relative_to(self.path)) for p in sorted((self.path / ".github/workflows").glob("*.yml"))]

    def targets(self):
        """The targets the Makefile, and what it includes or delegates to in the repository, define."""
        found, lists = {}, {}
        for file in ["Makefile"] + [str(p.relative_to(self.path)) for p in sorted(self.path.glob("mk/*.mk"))]:
            for number, line in enumerate((self.text(file) or "").splitlines(), 1):
                if match := re.match(r"(\w+)\s*:?=\s*(.*)$", line):
                    lists[match.group(1)] = match.group(2)
                if match := re.match(r"\$\((\w+)\)\s*:(?![=:])", line):          # $(DELEGATED): names a list
                    names = lists.get(match.group(1), "").split()
                elif match := re.match(r"([a-zA-Z][\w-]*)-%\s*:(?![=:])", line):   # python-%: forwards to a Makefile
                    names = [f"{match.group(1)}-{name}" for name in self.delegated(match.group(1))]
                else:
                    match = re.match(r"([a-zA-Z][\w \-]*?)\s*:(?![=:])", line)
                    names = match.group(1).split() if match else []
                for name in names:
                    found.setdefault(name, f"{file}:{number}")
        return found

    def delegated(self, prefix):
        for directory in (self.python, f"bindings/{prefix}", prefix):
            text = self.text(f"{directory}/Makefile")
            if directory.rsplit("/", 1)[-1] == prefix and text:
                return re.findall(r"^([a-z][\w-]*)\s*:(?![=:])", text, re.M)
        return []

    def tier(self, name):
        text = (self.text("Makefile") or "").replace("\\\n", " ")
        match = re.search(rf"^QUALITY_{name}\s*:?=(.*)$", text, re.M)
        return match.group(1).split() if match else []

    def jobs(self, workflow):
        body = (self.text(workflow) or "").split("\njobs:")[-1]
        return re.findall(r"^  ([\w-]+):\s*(?:#.*)?$", body, re.M)


# --- 1. Quality ------------------------------------------------------------------------------------------------------

@rule("Q1", "An answer is right, or refused: no fast-math build")
def fast_math(p):
    if p.doubles and not any("__FAST_MATH__" in (p.text(h) or "") or "__FINITE_MATH_ONLY__" in (p.text(h) or "") for h in p.headers):
        yield "headers", "no header refuses a build that assumes no NaN (-ffast-math, -ffinite-math-only)", f"include/{p.ns}/"


@rule("Q2", "RELEASING.md holds the policy, the stable surface and the correctness record")
def releasing(p):
    if not p.has("RELEASING.md"):
        yield "RELEASING.md", "absent", ""
    else:
        for section in ("Versions and breaking changes", "Release cadence", "Stable surface", "Correctness record"):
            if not p.find("RELEASING.md", rf"^## {section}"):
                yield section, f"no section \"{section}\"", "RELEASING.md"


@rule("Q3", "Long comparative fuzzing every week, from a fresh seed; a missing oracle fails in CI")
def fuzzing(p):
    long = ".github/workflows/fuzz-long.yml"
    if not p.find(long, r"cron:"):
        yield "schedule", "no weekly long campaign", long
    campaigns = [str(f.relative_to(p.path)) for f in sorted((p.path / "fuzz").glob("*.py"))]
    skipping = [c for c in campaigns if re.search(r"import \w+[^\n]*\n[^\n]*except ImportError|is missing[^\n]*skipped", p.text(c) or "")]
    strict = any(re.search(r"REQUIRE", p.text(w) or "") for w in p.workflows())
    if skipping and not strict:
        where = p.find(skipping[0], r"except ImportError|skipped\"") or skipping[0]
        yield "oracle", f"{len(skipping)} campaign(s) go on or pass when the oracle is absent, and CI does not forbid it", where


@rule("Q4", "Coverage at 100 % on every dimension, in the commit tier")
def coverage(p):
    if "coverage-gate" not in p.tier("COMMIT"):
        yield "coverage-gate", "coverage-gate is not in QUALITY_COMMIT", p.find("Makefile", r"^QUALITY_COMMIT")


@rule("Q5", "The same input and seed give the same answer: no ambient randomness")
def randomness(p):
    for h in p.headers:
        where = p.find(h, r"std::random_device|std::mt19937|\bstd::rand\b|\btime\(nullptr\)")
        if where:
            yield h, "a generator the seed does not fix", where


@rule("Q6", "Every exception of the library is a <ns>::error, beside its standard base")
def errors(p):
    text = "\n".join(p.text(h) or "" for h in p.headers)
    if not re.search(r"^\s*class error\b", text, re.M):
        yield "root", f"no class {p.ns}::error to catch them all", f"include/{p.ns}/"
    raw = [(h, n) for h in p.headers for n, line in enumerate((p.text(h) or "").splitlines(), 1)
           if re.search(r"\bthrow std::(?!bad_alloc|system_error)", line)]
    if raw:
        yield "raw", f"{len(raw)} throws of a bare standard type", f"{raw[0][0]}:{raw[0][1]}"


@rule("Q7", "A computation without a useful bound takes a stop_flag, and Ctrl-C reaches it")
def interruption(p):
    if p.searches:
        if not p.has(f"include/{p.ns}/core/stop.hpp"):
            yield "stop.hpp", "no core/stop.hpp", f"include/{p.ns}/"
        sources = [str(f.relative_to(p.path)) for f in sorted((p.path / p.python / "src").glob("*pp"))]
        for s in sources:
            where = p.find(s, r"^\s*(static )?auto interruptible\(|^\s*auto interruptible\(")
            if where:
                yield "interruptible", "its own copy of interruptible(), which belongs in sciforge/binding", where


@rule("Q8", "Free-threaded CPython: tested, then shipped")
def free_threading(p):
    if not p.find("pyproject.toml", r"cp314t"):
        yield "wheels", "no cp314t wheel", p.find("pyproject.toml", r"^build = ") or "pyproject.toml"
    if not any("3.14t" in (p.text(w) or "") for w in p.workflows()):
        yield "ci", "the suite does not run on 3.14t", ".github/workflows/ci.yml"


@rule("Q9", "The Python package is typed, and CI checks the stubs against the run time")
def typing(p):
    if not list((p.path / p.python).glob("*/py.typed")):
        yield "py.typed", "absent", p.python
    if not any("stubtest" in (p.text(w) or "") for w in p.workflows()):
        yield "stubtest", "no workflow runs mypy.stubtest", ".github/workflows/"


@rule("Q10", "One SciForge version, the latest released")
def pins(p, family):
    tag = re.search(r'set\(SCIFORGE_TAG "v([\d.]+)"', p.text("CMakeLists.txt") or "")
    latest = latest_sciforge()
    if tag and tag.group(1) != latest:
        yield "SCIFORGE_TAG", f"v{tag.group(1)}, the latest is v{latest}", p.find("CMakeLists.txt", r"set\(SCIFORGE_TAG \"")


@rule("Q11", "CMake promises what the version policy promises")
def compatibility(p):
    wanted = {"month": "SameMinorVersion", "year": "SameMajorVersion"}[p.breaks]
    where = p.find("CMakeLists.txt", r"COMPATIBILITY ")
    if not p.find("CMakeLists.txt", rf"COMPATIBILITY {wanted}\b"):
        yield "COMPATIBILITY", f"not {wanted}, though a {p.breaks}'s first release may break code", where
    if p.breaks == "year" and (said := p.find(p.policy, r"first release of a month")):
        yield "policy", "the policy says that breaks wait for a year's first release, then for a month's", said


@rule("Q12", "The headers name their version and refuse a standard before C++20")
def version_header(p):
    file = f"include/{p.ns}/version.hpp"
    if not p.has(file):
        yield "version.hpp", f"no {file}: a consumer cannot test the version", ""
    elif not p.find(file, r"#\s*error"):
        yield "standard", "no #error below C++20", file


@rule("Q13", "Third-party material has its notice, and the sdist carries it")
def notice(p):
    if p.third_party and not p.has("NOTICE"):
        yield "NOTICE", "no NOTICE for the third-party data or code it carries", ""
    if p.has("NOTICE") and not p.find("MANIFEST.in", r"\bNOTICE\b"):
        yield "sdist", "NOTICE is not in the sdist", "MANIFEST.in"


@rule("Q14", "Layers include downwards only, and a gate checks it")
def layers(p):
    if p.layered and "check-layers" not in p.targets():
        yield "check-layers", "the layers are declared in docs/design.md and checked by nothing", "Makefile"


@rule("Q15", "Workflows ask for no more than contents: read")
def permissions(p):
    for w in p.workflows():
        if not p.find(w, r"^permissions:"):
            yield w.rsplit("/", 1)[1], "no top-level permissions", w


@rule("Q16", "The same warnings, all errors")
def warnings(p):
    wanted = ("-Wall", "-Wextra", "-Wpedantic", "-Wshadow", "-Wconversion", "-Wsign-conversion", "-Werror")
    lines = [(n, line.split()) for n, line in enumerate((p.text("CMakeLists.txt") or "").splitlines(), 1)
             if "-Wall" in line and not line.lstrip().startswith("#")]
    missing = [w for w in wanted if not lines or any(w not in [f.rstrip(")") for f in flags] for _, flags in lines)]
    if missing:
        yield " ".join(missing), f"a target is built without {' '.join(missing)}", \
            f"CMakeLists.txt:{next((n for n, flags in lines if missing[0] not in ' '.join(flags).split()), 0)}"


@rule("Q17", "Each commit is the maintainer's alone, and CI checks it")
def commits(p):
    if not any("commits" in p.jobs(w) for w in p.workflows()):
        yield "commits", "no job runs tools/check_commits.sh", ".github/workflows/ci.yml"


@rule("Q18", "SECURITY.md states a threat model that the code still has")
def security(p):
    if not p.find("SECURITY.md", r"^## Threat model"):
        yield "threat-model", "no \"## Threat model\"", "SECURITY.md"
    says = p.find("SECURITY.md", r"starts no thread")
    starts = next((p.find(h, r"#include <thread>") for h in p.headers if p.find(h, r"#include <thread>")), None)
    if says and starts:
        yield "threads", f"it says the library starts no thread, and {starts} includes <thread>", says


# --- 2. Form ---------------------------------------------------------------------------------------------------------

@rule("F1", "The same files at the root")
def root_files(p, family):
    for name in p.root_files or family["root_files"]:
        if not p.has(name):
            stem = name.rsplit("/", 1)[-1].rsplit(".", 1)[0]
            other = next((f"docs/{stem}{s}" for s in (".md", ".dox") if p.has(f"docs/{stem}{s}")), "")
            yield name, "elsewhere" if other else "absent", other


@rule("F2", "The same directories")
def directories(p, family):
    for name in family["directories"]:
        if not p.has(name):
            yield name, "absent", ""
    extra = sorted(d.name for d in p.path.iterdir() if d.is_dir() and not d.name.startswith(".")
                   and d.name not in family["directories"] + family["optional_directories"] + ["build"])
    for name in extra:
        yield name, "not in the common tree", f"{name}/"


@rule("F3", "The same make targets")
def make_targets(p, family):
    targets = p.targets()
    wanted = family["targets"] + (["constexpr-check"] if p.constexpr else [])
    for name in wanted:
        other = next((a for a in family["aliases"].get(name, []) if a in targets), None)
        if name not in targets and other:
            yield name, f"named {other} here", targets[other]
        elif name not in targets:
            yield name, "no such target", "Makefile"


@rule("F4", "The same steps in the same tier")
def tiers(p, family):
    before = set()
    for tier in ("COMMIT", "PUSH", "RELEASE"):
        steps = set(p.tier(tier)) | before
        for step in family["tiers"][tier]:
            if not steps & {step, *family["aliases"].get(step, [])}:
                yield f"{tier}:{step}", f"{step} is not in QUALITY_{tier} or before", p.find("Makefile", rf"^QUALITY_{tier}")
        before = steps


@rule("F5", "The same workflows and jobs")
def workflows(p, family):
    for file, jobs in family["workflows"].items():
        path = f".github/workflows/{file}"
        if not p.has(path):
            yield file, "absent", ""
            continue
        for job in jobs:
            other = next((a for a in family["aliases"].get(f"{file}:{job}", []) if a in p.jobs(path)), None)
            if job not in p.jobs(path):
                yield f"{file}:{job}", f"the job is \"{other}\" here" if other else f"no job \"{job}\"", p.find(path, rf"^  {other}:") or path


@rule("F6", "The same README sections, in the same order")
def readme(p, family):
    wanted = family["readme"]
    present = re.findall(r"^## (.+?)\s*$", p.text("README.md") or "", re.M)
    aliases = family["readme_aliases"]
    for name in wanted:
        other = next((a for a in aliases.get(name, []) if a in present), None)
        if name not in present:
            yield name, f"named \"{other}\" here" if other else f"no section \"{name}\"", \
                p.find("README.md", "^## " + re.escape(other)) if other else "README.md"
    order = [s for s in present if s in wanted]
    if order != sorted(order, key=wanted.index):
        yield "order", "sections out of order: " + ", ".join(order), "README.md"
    known = set(wanted).union(*aliases.values())
    extra = [s for s in present if s not in known]
    if extra:
        yield "extra", f"{len(extra)} section(s) of its own at the top level: " + ", ".join(extra), p.find("README.md", "^## " + re.escape(extra[0]))


@rule("F7", "The changelog speaks to users, in the same sections")
def changelog(p, family):
    text = p.text("CHANGELOG.md") or ""
    if not re.search(r"^## Unreleased", text, re.M):
        yield "Unreleased", "no \"## Unreleased\"", "CHANGELOG.md"
    recent = re.split(r"^## ", text, flags=re.M)[1:5]
    used = [s for block in recent for s in re.findall(r"^### (.+?)\s*$", block, re.M)]
    if not used:
        yield "sections", "no Breaking/Added/Changed/Fixed sections: the file is not a list of changes", "CHANGELOG.md"
    for name in sorted(set(used) - set(family["changelog"])):
        yield name, f"a section of its own, \"{name}\"", p.find("CHANGELOG.md", "^### " + re.escape(name))


@rule("F8", "Every header opens and closes the same way")
def header_form(p):
    guards, closings, files = [], [], []
    for h in p.headers:
        text = p.text(h)
        name = re.sub(r"[^A-Za-z0-9]", "_", h.removeprefix("include/")).upper()
        if not re.search(rf"^#ifndef {name}\n#define {name}\b", text, re.M):
            guards.append(h)
        if not re.search(rf"^#endif // {name}\s*\Z", text, re.M) and h not in guards:
            closings.append(h)
        if f"\\file {h.removeprefix('include/')}" not in text:
            files.append(h)
    for key, group, message in (("guard", guards, "guards not named after the path"),
                                ("endif", closings, "#endif without its guard's name"),
                                ("file", files, "\\file absent or without the path from include/")):
        if group:
            yield key, f"{len(group)} of {len(p.headers)} headers: {message}", group[0]


@rule("F9", "The Python package answers the same questions")
def python_package(p):
    init = next((str(f.relative_to(p.path)) for f in (p.path / p.python).glob(f"{p.ns}/__init__.py")), None)
    for name in ("__all__", "__version__", "get_include", "get_config"):
        if not (init and p.find(init, rf"^(def )?{name}\b")):
            yield name, "absent", init or p.python
    if init and "the extension was built as" not in p.text(init):
        yield "stale-extension", "an extension of another version is not refused at import", init


@rule("F10", "pyproject.toml says the same things")
def pyproject(p, family):
    data = tomllib.loads(p.text("pyproject.toml") or "")
    project = data.get("project", {})
    for name in family["project_urls"]:
        if name not in project.get("urls", {}):
            yield f"url:{name}", f"no \"{name}\" among the URLs", "pyproject.toml"
    for name in family["classifiers"]:
        if name not in project.get("classifiers", []):
            yield f"classifier:{name}", f"no classifier \"{name}\"", "pyproject.toml"
    if not p.find("pyproject.toml", r'"setuptools>=77"'):
        yield "setuptools", "the floor is not setuptools>=77", p.find("pyproject.toml", "setuptools>=")


# --- The report ------------------------------------------------------------------------------------------------------

def check(projects, family, wanted):
    findings = []
    for identifier, (_, function) in RULES.items():
        if wanted and identifier not in wanted:
            continue
        for p in projects:
            if p.only and identifier not in p.only:
                continue
            takes_family = function.__code__.co_argcount == 2
            for key, message, where in (function(p, family) if takes_family else function(p)):
                findings.append(Finding(identifier, p.name, key, message, where))
    return findings


def excuse(findings, exceptions, projects, wanted):
    """Marks what an exception covers; returns the exceptions that cover nothing."""
    stale = []
    names = {p.name for p in projects}
    for e in exceptions:
        if e["project"] not in names or (wanted and e["rule"] not in wanted):
            continue
        hits = [f for f in findings if f.rule == e["rule"] and f.project == e["project"] and fnmatch.fnmatchcase(f.key, e["key"])]
        for f in hits:
            f.status, f.reason = "accepted" if e.get("agreed") else "proposed", e["reason"]
        if not hits:
            stale.append(e)
    return stale


def matrix(findings, projects, wanted):
    lines = ["| Rule | " + " | ".join(p.name for p in projects) + " |", "| --- |" + " --- |" * len(projects)]
    for identifier, (title, _) in RULES.items():
        if wanted and identifier not in wanted:
            continue
        cells = []
        for p in projects:
            if p.only and identifier not in p.only:
                cells.append("n/a")
                continue
            mine = [f for f in findings if f.rule == identifier and f.project == p.name]
            departs = sum(f.status == "departure" for f in mine)
            cells.append(f"**{departs}**" if departs else ("exc." if mine else "ok"))
        lines.append(f"| {identifier} {title} | " + " | ".join(cells) + " |")
    return lines


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    here = pathlib.Path(__file__).resolve().parent
    parser.add_argument("root", nargs="?", default=str(here.parent.parent))
    parser.add_argument("--config", default=str(here / "family.toml"))
    parser.add_argument("--rule", action="append", default=[])
    parser.add_argument("--project", action="append", default=[])
    parser.add_argument("--write", help="also write departures.md in this directory")
    options = parser.parse_args()
    family = tomllib.loads(pathlib.Path(options.config).read_text(encoding="utf-8"))
    unknown = [r for r in options.rule if r not in RULES]
    unknown += [n for n in options.project if n not in {p["name"] for p in family["project"]}]
    if unknown:
        parser.error(f"unknown rule or project: {', '.join(unknown)}")
    projects = []
    for entry in family["project"]:
        entry = dict(entry)
        path = pathlib.Path(options.root) / entry.pop("dir")
        if options.project and entry["name"] not in options.project:
            continue
        if not path.is_dir():
            parser.error(f"{path} is absent: check {entry['name']} out there")
        projects.append(Project(path=path, **entry))

    findings = check(projects, family["form"], options.rule)
    stale = excuse(findings, family.get("exception", []), projects, options.rule)
    departures = [f for f in findings if f.status == "departure"]
    out = ["# Departures from the common form", "", "Compared:", ""]
    for p in projects:
        head = subprocess.run(["git", "-C", str(p.path), "log", "-1", "--format=%h (%cs)"], capture_output=True, text=True)
        out.append(f"- {p.name}: {head.stdout.strip() or 'not a git checkout'}")
    count = {status: sum(f.status == status for f in findings) for status in ("departure", "accepted", "proposed")}
    out += ["", f"{count['departure']} departures; exceptions: {count['accepted']} accepted, {count['proposed']} proposed, {len(stale)} stale. "
            "A number counts the departures; \"exc.\" means that only exceptions are left; \"n/a\" that the rule is for libraries.", ""]
    out += matrix(findings, projects, options.rule)
    for p in projects:
        out += ["", f"## {p.name}", ""]
        mine = [f for f in findings if f.project == p.name]
        for f in (f for f in mine if f.status == "departure"):
            out.append(f"- **{f.rule}** {f.key}: {f.message}" + (f" (`{f.where}`)" if f.where else ""))
        if not any(f.status == "departure" for f in mine):
            out.append("Nothing departs.")
        for status in ("accepted", "proposed"):
            excused = [f for f in mine if f.status == status]
            if excused:
                out += ["", f"Exceptions {status}:", ""] + [f"- **{f.rule}** {f.key}: {f.reason}" for f in excused]
    if stale:
        out += ["", "## Stale exceptions", ""] + [f"- {e['project']} {e['rule']} {e['key']}: covers nothing, delete it" for e in stale]
    report = "\n".join(out) + "\n"
    print(report, end="")
    if options.write:
        (pathlib.Path(options.write) / "departures.md").write_text(report, encoding="utf-8")
    return 1 if departures or stale or count["proposed"] else 0


if __name__ == "__main__":
    sys.exit(main())
