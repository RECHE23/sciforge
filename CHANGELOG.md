# Changelog

All notable changes to SciForge, by tag. Versions are CalVer (`vYEAR.MONTH.PATCH`, the patch resetting each
month). A change to what an existing name means is listed under **Contract changes** (see CONVENTIONS.md,
"Versioning"). Changes are written under `## Unreleased` as they land; `make release` files that section under the
version it cuts and refuses an empty one.

## Unreleased

### Added
- **`<sciforge/binding/version.hpp>`**: `SCIFORGE_VERSION_STRING`, its year, month and patch, and `SCIFORGE_VERSION`, one
  integer that orders the releases, so a binding can say which SciForge it was built with. `make release-bump` writes
  them; `make version-check`, in the commit tier, compares them with sciforge-build's version.

### Fixed
- **`check/family_check.py` compared each project's SciForge with 2026.12.0** after 2026.12.1 was out: `check/family.toml`
  held the version, and no release wrote it. Rule Q10 now reads it from `python/sciforge-build/pyproject.toml`, which the
  release writes.
- **`make family-selftest` stopped at the first project that changed its pin**, and ended in an `IndexError` without an
  argument. A mutation that changes nothing is now a failed case and the next one runs; without an argument it prints its
  usage; the nightly `family` job runs it.
- **`bench_table` could return another table than the one asked for**: under a heading followed at once by its table,
  the next table of the section; under a bold title with no table, the next table of the file, from any section, with
  the text between as its caption; and it refused a table that ends the file. It now reads by lines: under a bold title
  the table comes right after the paragraph, under a heading it is the first one before the next heading.
- **`build-wheels.yml` dropped the project's own cibuildwheel environment**: it exported `CIBW_ENVIRONMENT` even empty,
  which cibuildwheel takes over `[tool.cibuildwheel] environment`, so the macOS wheels lost `MACOSX_DEPLOYMENT_TARGET`
  and its tag. It is exported only when `cibw-environment` is given; `ci-selftest.yml` checks the x86_64 wheel's tag.
- **A C++ message that is not UTF-8 became a `UnicodeDecodeError`**, hiding the module's error or the `TypeError` of a
  `cast_error`. `set_error_text` reads it with each such byte as `\xNN`; `set_cpp_error` and the casters use it.
- **The float caster turned every error into `TypeError`**: an int too large for a double now raises `OverflowError`,
  and a `KeyboardInterrupt` in `__float__` is no longer lost. Only a `TypeError` becomes the caster's.
- **The integer caster refused `numpy.int64`** and every object with `__index__`; it now takes them, and keeps the
  error of an `__index__` that raises. A `float` is still refused.
- **`SCIFORGE_MODULE` declared every module safe without the GIL**, and ignored a failure to say so. A module whose
  own state needs the GIL defines `SCIFORGE_BINDING_KEEP_GIL` before including `module.hpp`, and keeps it; the
  declaration's failure fails the import. `binding-selftest` has a 3.14t leg that checks both.
- **`sciforge::binding` asked for C++17**, though its headers need C++20 (`std::cmp_not_equal`): a consumer that set
  no standard failed to compile. The target asks for C++20; `examples/dummy_consumer` builds a binding from it with no
  `CXX_STANDARD`.
- **A consumer's `cmake --install` installed SciForge's headers with its own files.** SciForge installs only as the
  top-level project; the dummy consumer's CI job checks its install holds nothing of SciForge.
- **`tools/check-pins.sh` missed pins and saw commented ones**: it accepted `SCIFORGE_TAG "main"`, the `GIT_TAG` of
  `FetchContent_Declare(sciforge …)` and `sciforge-build==VERSION`, and reported a commented-out `# uses:`. It now
  reads those forms, and a comment pins nothing; `--self-test` holds each.
- **A corpus case with a mistyped `expected` expected no match**, and under `real_only` it passed when the engine found
  none. A case states `expected` or `no_match = true`; `load_cases_toml` refuses another key, and under `real_only`
  a case that states neither, as `run_corpus` does. A `Case` built without `expected` holds `UNSTATED`.
- **A failing `EXPECT_EQ` on two `std::uint8_t*` read past their buffers**: a stream takes a signed or unsigned char
  pointer for a string. Every pointer but a `char` one is printed as its address; `framework-selftest` runs that
  scenario under AddressSanitizer.
- **`EXPECT_NEAR` refused two equal infinities** (`inf - inf` is a NaN). Equal values are near.
- **A failure printed `0.1 + 0.2` and `0.3` alike, and a `std::uint8_t` as a character.** A floating value is printed with
  every digit that tells it apart (`max_digits10`), an 8-bit integer as a number.
- **`.def_init<&make>()` did not compile** for a factory with no parameter; `Type()` now takes no argument. `class.hpp`
  no longer says a method takes `arg()` keywords and defaults, which only module functions and `def_init` take, and
  `docs/binding.md` says `std::vector` and `std::tuple` are returned, not taken.
- **`hash()` of an uninitialised instance raised the module's error**, where every other slot raises `TypeError`; it
  raises `TypeError` too.
- **Text that the code no longer bore out**: `docs/binding.md` allowed a second `__init__`, which every type refuses;
  `MISRA.md` and `docs/binding.md` named two consumers of five, and `MISRA.md` no suppression where `dispatch.hpp`
  has two; `docs/consuming.md` called 2026.9.0 the latest tag and `sciforge-build` a build backend; the release
  workflow's comment put the notes file before the tag's annotation; `docs/shared.md` said LogicAL had no site where its
  Doxygen reference is published; comments named internal steps instead of the constraint.
- **The release workflow never reached its fallback notes**: a lightweight tag's `%(contents)` is its commit's message,
  which it took for an annotation. `tools/release-notes.sh` reads the annotation of an annotated tag only;
  `release-selftest` holds the three cases.
- **The publishing job downloaded what it publishes with a movable tag** (`actions/download-artifact@v8`); it is pinned
  by commit, as the publishing action is.
- **The `sciforge-build` sdist held neither the licence nor its name.** It carries the repository's `LICENSE` and
  `License-Expression: MIT`, as the wheel does; `ci-selftest.yml` checks both.
- **Two extension modules that wrap one C++ type shared its registry on Linux with GCC**, which makes the statics of
  inline functions and templates one per process: the second module's type was the first's, and it lacked its own
  name. The binding headers hide their symbols (`#pragma GCC visibility`); `_shared_a` and `_shared_b`, built without
  `-fvisibility=hidden`, show each keeps its type.
- **`bench-cpp-selftest` ran g++ twice on Linux**, where `c++` is g++, skipped every compiler when `CXX` was the
  resolved path of `g++`, failed on multi-word `CXX` values (`ccache g++`, `g++ -m64`), and skipped the first compiler
  on an empty `CXX=`: it takes Clang first when there is one, treats an empty `CXX=` as unset, compares version lines
  without the invoked binary's name to drop a duplicate `g++`, accepts multi-word `CXX`, and fails if no compiler ran.
  `test_compare.py` defined a test class after `unittest.main()`, which a direct run never reached.
- **The exhaustive enumerator never generated a sequence of five elements or more**, so its own example `aabaa|b` was
  out of reach: a cap of four elements per sequence stood beside the budget. The budget alone bounds a sequence now;
  the spaces up to four constructs are unchanged, and the counts at four and five are pinned.
- **The corpus and bench substrates let five things through**: `run_corpus` called every report `static` (it now takes
  `mode`, one of `MODES`); a case's status override could pass an engine that crashed (a crash is a bug whatever the
  case says); `verdict` passed with no key case measured (`no-data` now fails); a case's `extra` could replace its
  `name`, `unit`, `samples` or `result` in the JSON (refused); and `ascii_boxplot` raised on a series without samples
  (a row says so).
- **A home page without examples under tabs stopped the site's script** before it showed the theme button: it bound the
  examples' copy button, which such a page lacks. It binds it where it is; `site-selftest` runs the script on such a
  page.
- **The foot wrote "© 2026" whatever the project said.** It takes the project's `copyright` from its `conf.py`;
  `site-selftest` builds the fixture under another year.

## 2026.12.1 — 2026-12-30

### Added
- **`make test-ecosystem`** compiles two programs that include the five libraries at once, and checks their answers. The
  nightly `ecosystem` run holds them, under GCC and Clang, and every project's own tests: NumericAL, LogicAL and
  AlgebraicAL beside REAL and SciLex, none hiding another's break.
- **CONVENTIONS.md holds the family's common norms**: what makes an answer trustworthy, three maturity levels and their
  criteria, what a change may cost its users, and the common form. `docs/recipes.md` has the daily work, `docs/shared.md` what is to
  move into SciForge.
- **`check/family_check.py`** compares the six projects with those norms, each departure with its file and line, and
  `check/family.toml` holds the accepted exceptions with their reasons. The nightly run reports it, failing nothing.
- **`core/error.hpp` and `core/floating_point.hpp`, and `tools/sync_core.py`**, which copies them into a library under its own
  namespace, and refuses a copy that differs, without the network. The library needs SciForge neither to compile nor to run.
- **`site/`, what the libraries' documentation sites share**: a Sphinx extension, `sciforge_site`, with the theme, the home page's
  frame and its parts, the foot, and the tables and examples read from a project's files. A project builds with it from its pinned
  SciForge and keeps its colours, its words and its demonstration. `sciforge_palette` gives a site six colours for its subjects and
  five for the states of an answer, each state with a sign. `make site-selftest` builds `examples/site_consumer` with it.

### Fixed
- **`make -n -j release` released for good with macOS's make 3.81**, which writes the two flags in one word (`nj`) the
  guard did not read; so did `-n -I dir` (`nI dir`) and `-n -l 2` (`nl 2`), and `check-push` printed `PASS` having run
  nothing.
- **`is_empty_iteration_capture` took a group the oracle leaves unset for an empty iteration**: REAL's wrong capture for
  `(a){0}(a)`, a bug since fixed, was filed as a known divergence.

## 2026.12.0 — 2026-12-26

### Fixed
- **The release published with `pypa/gh-action-pypi-publish` 1.14.0**, whose trust store held the emSign root CA whose
  chain was compromised (GHSA-5xjx-3w67-w9x9). It uses 1.14.3, pinned by commit.
- **A dry run skipped the check against the remote** (F-34): `DRY_RUN=1` now fetches the remote's `main` and tags
  and refuses a HEAD behind it, as the release does, so it also numbers the version from the remote's tags. Only the
  prechecks are left to the release, as the documentation now says; `release.sh` no longer calls the patch a count.
- **`make -n release` released for good** (audit F-01): GNU make runs a recipe line holding `$(MAKE)` even under
  `-n`, `-q` or `-t`, so `release.sh` committed, tagged and pushed while its own makes only printed (the bump and the
  prechecks never ran). `release.sh` and `run-gate.sh` now run nothing under those flags, with GNU make 4 as with
  macOS's 3.81 (which writes them as a dashed word after the long options: ` --no-print-directory -n`); `make -n
  check-push` no longer prints `PASS` having run nothing. `DRY_RUN=1` remains the rehearsal.
- **A refused branch push still published the tag** (F-02): the release now refuses when the remote's `main` has
  commits HEAD lacks, and pushes the branch and its tags with `git push --atomic`.
- **A signal did not stop the gate or the release** (F-05): their traps cleaned up and went on, so a gate sent TERM
  ran its next steps unlocked and could print `PASS`, and a release could still tag and push. INT, TERM and HUP (and
  PIPE for the release) now end them (130, 143, 129, 141), the lock freed and the tree restored on exit.
- **The gate missed a second edit to a file already modified** (F-06), the porcelain line being the same: the
  snapshot also hashes `git diff HEAD`. Untracked files are not hashed, so a log written into the tree does not void
  its own gate.
- **`coverage-gate` accepted missed lines that round to 100.00 %** (F-19): each dimension's missed count must be 0.
- **Edge cases of the release** (F-18): a `## Unreleased` holding only headings is empty; the patch is the month's
  highest numeric patch plus one, not a count of its tags (a gap or a `-rc1` tag named an existing tag); a refusal
  restores the whole tree (`git reset --hard`, `git clean`; it was clean when the release began), where a stray file
  of the bump survived and made the next release refuse a dirty tree.
- The release, gate and pin self-tests ignore the user's git configuration (`GIT_CONFIG_GLOBAL=/dev/null`): a global
  commit-msg hook refused their scratch commits. Each fix above has its case, each failing on the code before it.

## 2026.10.7 — 2026-10-30

### Added
- **The binding runs without the GIL on a free-threaded CPython** (3.14t, 3.15t: `Py_GIL_DISABLED`): `SCIFORGE_MODULE`
  declares it (`PyUnstable_Module_SetGIL(module, Py_MOD_GIL_NOT_USED)`), where the interpreter re-enabled the GIL for
  the module with a warning. The substrate writes its state at import only (the method and type tables, each
  function's keyword spec), which the import lock serialises, and reads it afterwards. A consumer builds that wheel
  without `Py_LIMITED_API` (the free-threaded headers refuse it), and declares nothing of its own unless its state is
  safe without the GIL. Tested: NumericAL's binding under CPython 3.14.6t, the GIL still disabled after the import, its
  290 tests, and eight Python threads calling 27 functions 300 times each with byte-identical answers.

## 2026.10.6 — 2026-10-20

### Added
- **`docs/adopting.md`**: how a project takes up the verification tiers (`make/quality.mk`), the calendar release
  (`make/release.mk`) and the pin check (`tools/check-pins.sh`) together, in the order it needs them, with what each
  variable is for and how a consumer raises its pin after a release.
- **Issue forms** (`.github/ISSUE_TEMPLATE/`): a bug report (version, platform, the smallest reproduction, what was
  expected), a feature request, and security issues sent to private reporting.

### Changed
- **The README's `FetchContent` example names the release that published it**: `release-bump` writes the new tag into
  its `GIT_TAG` line (`README.md` joins `RELEASE_FILES`), where it had stayed at `v2026.9.0` across five releases.

## 2026.10.5 — 2026-10-19

### Added
- **`check-pins.sh` judges the SciForge checkout it runs from**: the sibling whose `make/`, `lint/` and `tools/` a
  consumer's Makefile reads must be the version the consumer pins, exactly and unmodified, or the check fails
  (`SIBLING`), naming both and the checkout that agrees. A local gate otherwise ran what no CI run of the pins
  does, and the four consumers came to rely on `RELEASE_CI_IGNORED` before any release had it.
  `SCIFORGE_UNPINNED_OK=1` makes it a warning, to work on SciForge and a consumer together; outside a git checkout
  it is skipped; `SCIFORGE_CHECKOUT` names another checkout. The self-test drives each case (ahead, modified,
  allowed, at the pin, no history), each failing alone with its arm removed.
- **`RELEASE_CI_IGNORED`** (`make/release.mk`): the paths the release's workflows skip, as globs (their
  `paths-ignore`, such as `*.md docs/*`). A HEAD they did not run on, changed in those paths alone since their last
  run, is judged by that run: a CHANGELOG commit no longer stops a release. A workflow that did not run otherwise is
  refused with the command that runs it (`gh workflow run`).

### Changed
- **The Releases page carries the tag's annotation** (`release.yml`): the CHANGELOG section `make release` annotates the
  tag with, before a `docs/release-notes/<tag>.md` and the list of commits it fell back to.

## 2026.10.4 — 2026-10-18

### Added
- **Verification tiers every project shares** (`make/quality.mk`, `tools/run-gate.sh`): `make check-commit`,
  `check-push` and `check-release` run the make targets a project lists in `QUALITY_COMMIT`, `QUALITY_PUSH` and
  `QUALITY_RELEASE` (each tier adding to the one before), in order, fail-fast, each step timed, under one lock per
  tree (a dead holder's lock reclaimed, a live one refused), and void if `HEAD` or the working tree moved while they
  ran; `QUALITY_FIRST` and `QUALITY_LAST` run at every tier's start and end. `coverage-gate`, a step a project may list, requires llvm-cov's `TOTAL` at 100 % on every dimension. SciForge
  runs its own tiers through them; `make quality-selftest` provokes each verdict in a scratch repository.
- **The calendar release every project cuts the same way** (`make/release.mk`, `tools/release.sh`): `vYEAR.MONTH.PATCH`,
  from `main` with a clean tree and, by default, a green `CI` run on `HEAD` (the tag is what publishes); the project's
  prechecks (`RELEASE_PRECHECK`, e.g. benchmarks against the last release; `SKIP_PRECHECK=1`), its advisory checks
  (`RELEASE_ADVISORY`, run in a dry run too, warning without blocking) and its version bump
  (`RELEASE_BUMP`, which may change only `RELEASE_FILES`); `CHANGELOG.md`'s non-empty `## Unreleased` filed under the
  version and annotating the tag; `DRY_RUN=1` rehearses all of it and restores the tree, as does any refusal before
  the commit; `RELEASE_NOTES` names another notes file, a directory in `RELEASE_FILES` (ending in `/`) lets the bump
  write files there, `RELEASE_EXTRA_TAGS` cuts tags beside `v<version>` (a bound module's) and `RELEASE_TAG_BODY` prints their
  annotation. `make release-selftest`
  cuts releases into a bare remote and provokes each refusal. SciForge cuts its own
  releases with it: the version of `sciforge-build` is now written by the release commit, and the tag is annotated.

### Contract changes
- None.

## 2026.10.3

### Fixed
- **The MISRA base self-test gates on clang-tidy's exit status**, as every consumer's `make misra` does: dropping
  `WarningsAsErrors` from `lint/clang-tidy-misra` stayed green before.
- **A crashing test keeps the failures printed before it and names itself.** With stdout redirected, a crash took
  every FAIL line with the unflushed buffer; a SIGSEGV, SIGABRT, SIGFPE or SIGILL now prints the running test and
  its last check, then goes to the handler it had before (a sanitizer's report follows). An exception escaping a
  test is reported at the last check that ran.
- **Binding:** an unsigned default above `LLONG_MAX` (`SIZE_MAX`) kept its value instead of reading as -1; a C++
  exception during module registration, or a failed allocation finishing a class, fails the import instead of
  ending the process.
- **Corpus:** an exception on the engine's side is a bug, never a pass; `out_of_contract` needs the engine to agree
  with the oracle or the stored row; a manifest's `api` must name an entry point the driver calls.
- **Release:** `make release` tags only a commit whose CI and CI selftest are green; `cibuildwheel` and `build`
  are pinned (inputs of `build-wheels.yml`, defaulting to 4.3.1 and 1.6.1); the Uncrustify tarball's sha256 is
  checked.

### Added
- `sciforge::bench::json_integer`, a count or a size written exactly (`json_number`'s `%.6g` writes 1048576 and
  1048577 alike).

### Contract changes
- None.

## 2026.10.2

### Contract changes
- **A `PyObject*` returned through `def<>` or `def_prop_ro` is a new reference** (2b616db): the caster took one
  of its own before. A binding that returned a borrowed reference must now return an owned one. Published sdists
  whose floor admits 2026.10.2 build against this meaning.
