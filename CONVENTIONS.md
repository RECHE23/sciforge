# SciForge conventions

> **Adopted by the maintainer on 28 December 2026, "for now": it may still change.**

The rules that REAL, SciLex, NumericAL, LogicAL, AlgebraicAL and every later library share. **Being alike is the default:
a difference between two projects is a defect, or an exception with a reason written down.** What is alike is easy to
compare, and what departs from it stands out.

The order is that of importance: what makes an answer trustworthy (1), how far a library may be relied on (2), what changes
may cost its users (3), the common form (4). The recipes for daily work are in [docs/recipes.md](docs/recipes.md), what
moves into SciForge in [docs/shared.md](docs/shared.md), where each project stands in the nightly `ecosystem` run's `family` job.

## How a rule is held

- `check/family_check.py` compares the projects and lists every departure, with its file and line. It reads; it changes
  nothing. Each project runs it on itself in `check-push` (`--project`), SciForge on all of them every night. It searches text: it
  finds what is missing or named otherwise, not whether what is there is good. Reviews stay needed.
- An exception is an entry of `check/family.toml`: the project, the rule, what it covers, the reason, and
  `agreed = true` once the maintainer has agreed. An exception that covers nothing any more is reported, to be deleted.
- A rule that no check can hold is a recommendation, and is listed as one.
- A new check is shown to fail once, with its subject broken on purpose (`check/test_family_check.py`), before it is trusted.

"Breaks code" below says whether bringing a project in line can break its users' code. If it can, the change is listed under
**Breaking** and waits for the release that section 3 allows.

## 1. Quality: binding

| Rule | What it requires | Why | Breaks code |
| --- | --- | --- | --- |
| **Q1** | A library that takes or returns floating-point numbers under a promise refuses to compile under `-ffast-math` or `-ffinite-math-only`. | Under GCC's `-ffast-math`, `numerical::symmetric_eigen` of a matrix holding a NaN returned `nan 4` instead of refusing it, and AlgebraicAL's `rational::to_double()`, which promises the nearest double, returned 0 for the smallest one. | yes: a build that used these flags |
| **Q2** | `RELEASING.md` has the sections "Versions and breaking changes", "Release cadence", "Stable surface" and "Correctness record". | A user must find what is promised, and when an answer was last found wrong. | no |
| **Q3** | Every layer is fuzzed against an independent oracle: briefly on each push, long every week from a fresh seed. A campaign prints its seed. In CI an absent oracle fails (`SCIFORGE_REQUIRE_ORACLES=1`). | A campaign that compares nothing exits 0 today in AlgebraicAL. | no |
| **Q4** | `coverage-gate` in the commit tier: lines, functions, regions and branches at 100 %. | A line never run is a line never checked. | no |
| **Q5** | An answer is a function of the input and an explicit seed. No clock, no `std::random_device`, no standard engine. The answer is the same to the bit on any number of threads; a function that cannot promise it says so where it is declared. | A wrong answer that cannot be reproduced cannot be corrected. | no |
| **Q6** | Every exception a library throws derives from `<ns>::error` **and** from the standard type that names its kind ([`core/error.hpp`](core/error.hpp) has the names). Only `std::bad_alloc` and `std::system_error` pass as they are. In Python it derives from `<module>.error` and from the built-in type. | One handler takes them all, and a handler of the standard type still works. | no |
| **Q7** | A computation whose time has no useful bound takes a `stop_flag` last, null by default, and polls it between units of work. Python runs it through SciForge's `interruptible`, so Ctrl-C stops it. | A language built on the library must stay in control. | no |
| **Q8** | The Python suite runs on a free-threaded CPython, threads sharing objects included, before a wheel for it ships. | SciForge declares every module safe without the GIL; only a test shows it. | no |
| **Q9** | `py.typed`, `mypy --strict`, and `mypy.stubtest` in CI, mypy pinned. | Neither LogicAL nor AlgebraicAL runs stubtest, and it fails on both today. | no |
| **Q10** | One SciForge version in the workflows, CMake and `pyproject.toml`: the latest released. | Two versions are two sets of gates. | no |
| **Q11** | The CMake package says what the version policy says: `SameMinorVersion` where a month's first release may break code, `SameMajorVersion` where only a year's may. | `find_package(numerical 2026.1)` accepts 2026.12 today, though months in between broke code. | yes: a request for an older month |
| **Q12** | `<ns>/version.hpp`, reached by the umbrella header: `<NS>_VERSION_MAJOR`, `_MINOR`, `_PATCH`, `_STRING`, and an `#error` below C++20. | A consumer can test the version, and gets one clear message instead of a hundred. | no |
| **Q13** | Third-party code or data the library follows or carries is named in `NOTICE` with its licence, and `NOTICE` goes in the sdist and the wheel. The library itself is MIT. | Licences ask for it, and what is built on the libraries inherits it. | no |
| **Q14** | A library in layers includes downwards only, and `check-layers` holds it. | A layer that can be used alone stays so. | no |
| **Q15** | Each workflow opens with `permissions: contents: read`; a job asks for more itself. Every job has `timeout-minutes`. | The jobs that publish are the ones worth attacking. | no |
| **Q16** | Tests build with `-Wall -Wextra -Wpedantic -Wshadow -Wconversion -Wsign-conversion -Werror`, under GCC and Clang, and `/W4 /WX` under MSVC. | A header is compiled with its user's warnings. | no |
| **Q17** | Every commit is the maintainer's alone; the job `commits` checks it. | The maintainer's rule. | no |
| **Q18** | `SECURITY.md` has "Threat model": malformed input, cost, wrong answers, threads. It says what the code does now. | LogicAL's says that the library starts no thread; its races do. | no |

A project that does not promise something owes nothing for it: `constexpr` is a promise of REAL, LogicAL and AlgebraicAL, not
of NumericAL. Where it is made, the tests hold `static_assert`s on non-trivial cases and `constexpr-check` compiles them at
`-O0` under both compilers, within their default limits.

A SciForge header is never needed to use a library, nor at run time by its Python package. SciForge serves to build, test
and release.

## Recommendations

No check holds these. Each is moved above on the day one can.

- **R1.** Each public function says which guarantee its answer has: exact; within a proven bound; within a tested tolerance,
  named; or a status that says why there is none. SciLang will carry that guarantee to its users.
- **R2.** An answer that has a certificate is checked by it in tests and fuzzing, not only compared.
- **R3.** A speed claim names the machine, the compiler and flags, the version or commit, the date, the competitor's version, the
  method, and the losses beside the gains. Instances used for tuning are said to be so.
- **R4.** A comment states a constraint; history goes in the commit message.
- **R5.** A toolchain named as supported is one CI builds with. Others "may work, and are not tested".
- **R6.** A search that runs out answers `unknown`; a computation that has no such answer throws `<ns>::stopped`. LogicAL and
  AlgebraicAL differ here for that reason, and should.
- **R7.** In the jobs that publish, third-party actions are pinned to a commit.

## 2. Maturity levels

A level is what the classifier of `pyproject.toml` and the README's "Status" say. It is gained when every criterion holds, the
maintainer deciding. A wrong answer found later restarts the clock towards the next level and does not take the level away.

| Level | Classifier | Criteria, beside those of the level before |
| --- | --- | --- |
| **Pre-Alpha** | `2 - Pre-Alpha` | The three tiers run. Each layer has an oracle (Q3) and full coverage (Q4). |
| **Alpha** | `3 - Alpha` | No departure from Q1 to Q18 but accepted exceptions. `RELEASING.md` keeps the correctness record. The documentation has a site. |
| **Beta** | `4 - Beta` | The stable surface is named, in C++ and in Python. A break is announced a month ahead (section 3). No open finding of a wrong answer. No departure from the common form (section 4) but accepted exceptions. |
| **Stable** | `5 - Production/Stable` | Six weeks without a correctness finding in a released version, and six weekly long campaigns green in that time. Breaks wait for a year's first release. A migration guide for each. |

The six weeks and the six campaigns are the rule that REAL, SciLex and NumericAL already state for a "mature" library.

A *correctness finding* is a wrong answer, a crash, a hang, a read or write out of bounds, or a broken guarantee, in a
released version, whoever found it and whatever its severity. Its changelog entry starts with **Wrong answer:**, **Crash:** or
**Broken guarantee:**, and `make release` refuses such an entry while the record of `RELEASING.md` does not name that release.

## 3. Versions and changes

- Calendar versions, `YYYY.M.PATCH`. A fix, an addition or a speed-up goes out when it is ready.
- **Up to Beta, a change that can break code waits for a month's first release** (`YYYY.M.0`) under **Breaking**. From Beta on it is
  also announced a month ahead: the new behaviour under a new name or flag, the old one warning (`DeprecationWarning`,
  `[[deprecated]]`).
- **Once Stable, it waits for a year's first release**, with three months of warning. REAL already promises this, and Cargo and pip
  read its versions so; it keeps the promise at Beta.
- An answer corrected because it was wrong is a fix, not a break.
- What users can rely on is the stable surface of `RELEASING.md`. `<ns>::detail`, the `<NS>_*` macros other than the version's, and
  the layout of the headers under the umbrella are internal.
- SciForge breaks nothing: a contract that changes takes a new name (see "The `sciforge-build` floor").

## 4. The common form

`check/family.toml` holds the lists; this section says what they mean.

**The tree (F1, F2).** At the root: `README.md`, `CHANGELOG.md`, `RELEASING.md`, `CONTRIBUTING.md`, `SECURITY.md`, `BENCHMARKS.md`,
`MISRA.md`, `LICENSE`, `CITATION.cff`, `NOTICE` where one is owed, `CMakeLists.txt`, `Makefile`, `Doxyfile`, `pyproject.toml`,
`setup.py`, `MANIFEST.in`, `.clang-tidy`, `.clangd`, `.gitattributes`, `.gitignore`.

```
include/<ns>/<ns>.hpp         the umbrella; <ns>/<layer>/<layer>.hpp for each layer
python/<module>/, python/src/, python/tests/
tests/test_<layer>_<topic>.cpp
fuzz/<layer>.py, fuzz/<layer>_driver.cpp, fuzz/py_<layer>.py
benchmarks/bench_<layer>.cpp, benchmarks/compete/
cmake/<ns>Config.cmake.in, cmake/smoke/
docs/design.md                the contract: layers, promises, conventions
examples/                     optional
tools/                        what only this project needs
```

**The names.** Namespaces, types, functions, variables and files are `lower_snake_case`; template parameters `CamelCase`; macros are rare,
`UPPER_SNAKE_CASE`, and start with `<NS>_`.

**A header (F8).** The guard is the path under `include/`, in capitals; the last line is `#endif // <GUARD>`; `\file` gives the path from
`include/`, then what the header is for and its one key idea. `#pragma once` is not used. Every public entity has `\brief`, `\param`,
`\return` and `\throws`, stating the contract.

**Make targets (F3) and tiers (F4).** The same name does the same thing everywhere. A project adds its own beside them.

| Tier | Steps every project has |
| --- | --- |
| `check-commit` | `format-check` `version-check` `headers-alone` `coverage-gate` |
| `check-push` | the above, `actionlint` `check-pins` `doc-check` `misra` `lint-gate` `test` `test-gcc` `sanitize` `python-test` `python-stubtest` `fuzz` |
| `check-release` | the above, `fuzz-long` |

**CI (F5).** `ci.yml` (jobs `commits`, `lint`, `build`, `python`, `coverage`, `fuzz`, `wheels`), `docs.yml` (`build`, `deploy`), `fuzz-long.yml` (`fuzz`),
`release.yml` (`check-version`, `wheels`, `sdist`, `publish`, `github-release`).

**README (F6).** Status, Scope and non-goals, Install, Quick start, Capabilities, Guarantees, Toolchains, Benchmarks, Documentation,
Development, Changes, License, Author, in that order. What is particular to a library goes under one of them, or in its documentation.

**Changelog (F7).** `CHANGELOG.md` speaks to users. `## Unreleased` on top, then `## <version> — <date>`; in each, Breaking, Deprecated,
Added, Changed, Fixed, Security, Development, in that order, the empty ones left out.

**The Python package (F9, F10).** `__all__`, `__version__`, `get_include()`, `get_config()`; an extension built for another version is
refused at import; the same URLs and classifiers in `pyproject.toml`.

**A new library's names.** The repository and the brand are `<Name>AL`, the namespace and the module the full word in lower case, the PyPI
name `scilang-<module>`. The names already published stay: renaming a package breaks everyone who installs it.

## 5. What SciForge provides

### Purity of the delivered tree

No development-process codes (arc, slice or batch names, ticket ids, reviewer names) in delivered files: code, public docs, tests,
bindings. Reasons are given in domain terms; the genealogy lives in commit messages.

### Verification tiers (`make/quality.mk`)

The tiers run fail-fast and print each step's time; they take one lock per tree and refuse a second gate while the first lives; a gate whose
`HEAD` or working tree moved while it ran reports its verdict void; a signal ends it, and `make -n` runs no gate. A step is a make target
(one that needs arguments is a target of its own). `QUALITY_FIRST` and `QUALITY_LAST` run at the start and the end of every tier. A gate whose
tool is missing says so and fails, or skips with a warning where CI is the backstop. A check moves between tiers when its cost or its catch
rate says so; none leaves every tier without the maintainer's word.

### Documentation under CI's Doxygen (`doc-check`)

A newer local Doxygen can be more permissive than CI's. `doc-check` runs the docs under the exact version CI has (1.9.8), and is skipped
with a warning, never silently, when it cannot.

### Releasing (`make/release.mk`)

As [docs/adopting.md](docs/adopting.md) describes. The maintainer runs `make release`: publishing is theirs.

### Pins

The workflow references, `sciforge-ref:`, direct checkouts and `SCIFORGE_TAG` name one version and move together
(`tools/check-pins.sh`).

### The `sciforge-build` floor

- Consumers pin a floor, `sciforge-build>=X`, never `==X`; SciForge keeps the build backend compatible within a year.
- What an existing name means does not change within a year: a new behaviour gets a new name beside the old. Where that is impossible,
  `CHANGELOG.md` lists it under **Contract changes**, and every consumer raises its floor past it at the same time.
- Generated files are regenerated only by their script, never edited; a change of their content is named in the release notes.
