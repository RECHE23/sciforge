# What is shared, and where it belongs

> **Adopted by the maintainer on 28 December 2026, "for now": it may still change.** Measured on REAL `c6eda13a`, SciLex `486d2e8`, NumericAL `0883dbc`,
> LogicAL `021966b`, AlgebraicAL `53eacb5`, SciForge `a9b2df5`. Percentages count identical lines of code, comments left out and the
> project's name neutralised.

Two ways to share, so that each library stays usable alone, with a C++20 compiler and nothing else:

- **In SciForge, used to build, test and release.** Never at run time, never by someone who only includes the headers.
- **In SciForge, copied into each library** for what its headers need. A script writes the copies with the library's namespace; a check refuses a
  copy that differs. LogicAL does this today for two headers (`tools/check_shared_core.py`), against AlgebraicAL's `main` over the network.

Cost: S is a day's work or less for an agent's session, M a few sessions, with the consumers' changes counted. These are judgements, not measurements.

## Moves into SciForge

| # | Piece | Today | Goes to | Cost | Users see |
| --- | --- | --- | --- | --- | --- |
| 1 | Interruption and calls from several threads: `interruptible`, `worker_thread`, `exclusive`, `brief`, `computed` | `LogicAL/python/src/binding.hpp:445-665`, `AlgebraicAL/python/src/_algebraical.cpp:211-296`; they differ (stack of 8 MiB against the system's, look every 10 ms against 50) | `sciforge/binding/interrupt.hpp` | M | nothing |
| 2 | C++ exception to Python type, and messages that are not UTF-8 | five versions; `length_error` is `ValueError` in LogicAL (`binding.hpp:135`), `OverflowError` in AlgebraicAL (`_algebraical.cpp:177`) | `sciforge/binding/error.hpp`, new names beside the old | M | an exception that is also `<module>.error` |
| 3 | `setup.py`: SciForge's headers, the abi3 tag, headers in the wheel, compiler flags, sanitizers | five copies; LogicAL and AlgebraicAL 95 %, SciLex and NumericAL 67 % | `sciforge_build.extension_kwargs(...)` | S | nothing |
| 4 | Building the wheels and the sdist, checking the tag | `release.yml` of NumericAL, LogicAL, AlgebraicAL: 97 to 99 % | `build-wheels.yml`, extended to musl and free-threaded wheels. `publish` stays in each project: PyPI trusts that workflow by name | M | nothing |
| 5 | Common make targets | LogicAL and AlgebraicAL 91 %, NumericAL 42 to 46 % | `make/library.mk`, beside `quality.mk` | M | nothing |
| 6 | Test build in CMake: warnings, sanitizers, coverage, finding SciForge | LogicAL and AlgebraicAL 78 %, the others 44 to 79 % | `cmake/SciForgeTests.cmake`, included only when tests are built. The target and the install rules stay in each project | M | nothing |
| 7 | `check_layers.py` | REAL alone; LogicAL and AlgebraicAL declare layers and check nothing | `tools/`, the order of layers read from each project | S | nothing |
| 8 | `check_commits.sh`, `bench_report.py` | two identical copies each | `tools/`, `python/sciforge/bench` | S | nothing |
| 9 | What an absent oracle does | `LogicAL/fuzz/oracles.py`; AlgebraicAL and NumericAL exit 0 | `python/sciforge/fuzz` | S | nothing |
| 10 | The correctness record | written by hand in three projects; REAL's stops at 2026.10.16, though 2026.12.0 corrects wrong matches | `release.mk`: refuses a release whose correctness entries are not in the record | S | a record that is true |
| 11 | `family_check.py` | new | `check/`, nightly on all, `check-push` on one | S | nothing |
| 13 | The documentation sites: faces, inner pages, the home page's frame and parts, the foot, tables and examples read from files | NumericAL's `docs/site`, on its January branch; REAL has its own, SciLex 15 lines of style, LogicAL publishes Doxygen alone (no Sphinx site yet), AlgebraicAL has no site | `site/`, a Sphinx extension; the colours, the words and the demonstration stay in each project (`site/README.md`) | S per library | sites that read as one family |

## Copied into each library, from one source

| # | Piece | Libraries | Cost | Users see |
| --- | --- | --- | --- | --- |
| 12 | `core/error.hpp`, `core/random.hpp`, `core/freeze.hpp`, `core/stop.hpp`, `core/floating_point.hpp`, `version.hpp` | those that need each | S for the script, S per library | `<ns>::error` to catch; the version macros. For `floating_point.hpp`, a build under `-ffast-math` stops |

`core/error.hpp` was tried on copies of LogicAL and AlgebraicAL, 198 and 111 throws changed by a script. Every header still compiles under GCC 13 with all
the warnings of Q16, and both C++ test suites pass whole: 510 tests in LogicAL, 268 in AlgebraicAL.

The root files that tools read in place (`.clang-tidy`, 92 to 100 % alike; `.gitattributes`; `.clangd`; the issue forms) are copied the same way.

## Stays separate, and why

| What | Why |
| --- | --- |
| `stopped` (AlgebraicAL) and `unknown` (LogicAL) | A search has an honest answer when it runs out; a factorisation has none. |
| `constexpr` everywhere, except in NumericAL | Its kernels choose instructions at run time. It promises nothing there. |
| `-ffp-contract=off` for NumericAL's consumers alone | Its answers to the bit rest on it; the others compute on integers. |
| Budgets, statuses, thread counts | Each names its own unit of work. The names follow one pattern (`max_<unit>`). |
| REAL's selection of push checks by what a change touches | Five languages make the whole too long for each push; CI runs it all. |
| REAL's year for breaking changes | Cargo reads the year as the major version. It is what every library will promise once Stable. |
| The oracles, the kernels, the generated tables | They are each library's subject. |
| `numerical::field` and `algebraical::field` | Two concepts of one name, for two ideas. Joining them is SciLang's work, not SciForge's. |

## Order

11 and 12 first: the check shows the rest, and the copied headers settle the errors before more code throws. Then 1 and 2, which correct behaviour. Then 3 to
10, one project at a time, the youngest first. 13 goes on its own: LogicAL, NumericAL once its January release is out, SciLex, AlgebraicAL when it
reaches Alpha, then REAL.
