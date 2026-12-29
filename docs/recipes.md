# SciForge recipes

> **Adopted by the maintainer on 28 December 2026, "for now": it may still change.** It goes with [CONVENTIONS.md](../CONVENTIONS.md).

One way to do each task that comes back in every project. "Model" is the best example in the code today; where it departs from the
recipe, the recipe says so. Commits: LogicAL `021966b`, AlgebraicAL `53eacb5`, NumericAL `0883dbc`, SciForge `a9b2df5`.

`<ns>` is the namespace (`logical`), `<NS>` the same in capitals, `<layer>` a directory under `include/<ns>/`.

## 1. A header

**Model:** `LogicAL/include/logical/graph/closure.hpp:1-22`, with the `\file` path of `AlgebraicAL/include/algebraical/core/stop.hpp:2`.

1. The name is what it holds: `include/<ns>/<layer>/<topic>.hpp`. Add it to the umbrella `<layer>/<layer>.hpp`.
2. Open and close it so:

   ```cpp
   /*!
    * \file <ns>/<layer>/<topic>.hpp
    * \brief What it is for, in one sentence.
    *
    *        Its one key idea: ...
    */
   #ifndef <NS>_<LAYER>_<TOPIC>_HPP
   #define <NS>_<LAYER>_<TOPIC>_HPP

   #include <vector>            // the standard library, in order

   #include "../core/stop.hpp"  // the library, by relative path, from this layer or below

   namespace <ns>::<layer> {
   } // namespace <ns>::<layer>

   #endif // <NS>_<LAYER>_<TOPIC>_HPP
   ```

3. Every public entity has `\brief`, `\param`, `\return`, `\throws`, and its complexity where a caller would ask.
4. `make headers-alone check-layers doc`.

**Done when** the header compiles alone under both compilers and `family_check.py` reports no F8.

## 2. An error

**Model:** `NumericAL/include/numerical/vector.hpp:29-105` (`error`, `tagged`, `argument_error`, `index_error`), taken up in
[`core/error.hpp`](../core/error.hpp).

1. Refuse at the public function, before any work, with the type that names the kind:

   | Kind | Throw | Standard base | Python: `<module>.error` and |
   | --- | --- | --- | --- |
   | an argument outside what is taken | `argument_error` | `std::invalid_argument` | `ValueError` |
   | a value outside the domain | `value_error` | `std::domain_error` | `ValueError` |
   | a division by zero | `division_by_zero` | `std::domain_error` | `ZeroDivisionError` |
   | an index past its sequence | `index_error` | `std::out_of_range` | `IndexError` |
   | a size past a limit | `size_error` | `std::length_error` | `ValueError` and `OverflowError` |
   | a result its type cannot hold | `large_error`, `exponent_error` | `std::overflow_error`, `std::range_error` | `OverflowError` |
   | a call out of order | `state_error` | `std::logic_error` | `RuntimeError` |
   | anything else | `run_error` | `std::runtime_error` | (`<module>.error` alone) |

2. The message names the function, then what is wrong, with the values: `"graph::path_to: vertex 7 of 6"`.
3. An error with more to say (a position, a line) derives from one of these and adds members: `LogicAL/include/logical/core/error.hpp:18`.
4. Test both handlers: `EXPECT_THROWS(f(), std::out_of_range)` and `EXPECT_THROWS(f(), <ns>::error)`.

Two built-in types for a size, because today LogicAL raises `ValueError` and AlgebraicAL `OverflowError`: with both, no handler breaks.

## 3. A computation that can be stopped

**Model:** `AlgebraicAL/include/algebraical/ntheory/factor.hpp:215-250` for an answer that is whole or absent;
`LogicAL/include/logical/graph/clique.hpp:114-124` for a search that keeps its best answer.

1. The last parameter is `stop_flag stop = nullptr`; its `\param` says what separates two polls.
2. Poll between units of work of a few milliseconds at most, and pass the flag to every inner computation that may be long.
3. When it is set: a search returns its best answer with a status `unknown` (or `optimal = false`); any other computation throws
   `<ns>::stopped`. Document which.
4. In Python, `interruptible(slow, [&](stop_flag stop) { ... })`. `slow` is a test of the operands that keeps a short call off a thread:
   `AlgebraicAL/python/src/_algebraical.cpp:501`.
5. Test it at both ends: the flag set beforehand in C++ (`AlgebraicAL/tests/test_core_stop.cpp:42`), Ctrl-C in Python
   (`AlgebraicAL/python/tests/test_interrupt.py`).

**Done when** the Python test stops the worst case within a tenth of a second.

## 4. A function bound to Python

**Model:** `LogicAL/python/src/graph.cpp:478-493` (`max_clique`), its registration as in `LogicAL/python/src/sets.cpp:694`.

1. Read the arguments under the GIL; compute without it past a size (`without_gil`), or through `interruptible`; build the result under
   the GIL.
2. The body is inside `translated`, so that no C++ exception crosses the C API and each becomes its Python type.
3. An object that changes is taken by one call at a time (`exclusive`), for free-threaded CPython as for a released GIL.
4. Register it with its signature on the first line of its docstring; add it to the stub and to `__all__`.
5. `make python-test python-stubtest typecheck`.

`interruptible`, `worker_thread`, `exclusive`, `brief`, `translated` and the table of recipe 2 are in
`LogicAL/python/src/binding.hpp:66-665` today, and are to move to SciForge ([shared.md](shared.md), piece 1).

## 5. A test

**Model:** `LogicAL/tests/test_graph_paths.cpp`.

1. `tests/test_<layer>_<topic>.cpp`; its first comment says what it covers. Tests are `TEST(<layer>_<what>)`.
2. A small case checked by hand, the edges (empty, one, the largest), every refusal by its type.
3. A `static_assert` on a non-trivial case where the library promises `constexpr` (line 38 of the model).
4. An algorithm with a fast path and a general one: the same input through both.
5. Break the code on purpose once, and see the test fail.

**Done when** `make coverage-gate TESTS='test_<layer>_*.cpp' COV_PATHS=include/<ns>/<layer>` reads 100 % on every dimension.

## 6. A fuzz campaign against an oracle

**Model:** `LogicAL/fuzz/graph.py` and `graph_driver.cpp`, with `LogicAL/fuzz/oracles.py`.

1. `fuzz/<layer>_driver.cpp` reads problems on standard input and writes answers; its header documents the format.
2. `fuzz/<layer>.py --seed S --iterations N --driver PATH` is a pure function of its seed. It draws ordinary cases, adversarial shapes, and
   operands on both sides of each algorithm's threshold.
3. The oracle is written by others, or is brute force. Check every certificate besides.
4. On a disagreement: print the seed, the case shrunk, both answers; exit 1.
5. No oracle: `missing("...")`, which exits 0 on a workstation and 1 under `SCIFORGE_REQUIRE_ORACLES=1`. CI sets it.
6. `py_<layer>.py` does the same through the binding.

**Done when** the campaign finds a bug planted in the layer, and CI fails with the oracle uninstalled.

## 7. A benchmark

**Model:** `LogicAL/benchmarks/bench_graph.cpp:77-128`; for the words around it, `LogicAL/BENCHMARKS.md`, which says which instances guided the tuning.

1. `benchmarks/bench_<layer>.cpp`: fixed seeds, `sciforge::bench::collect` and `emit_run`. `make bench` reports the median and the spread.
2. Against another tool: each in its own process, every answer checked before it is timed.
3. In `BENCHMARKS.md`: machine, compiler and flags, version or commit, date, versions of the others, method; then the table, the losses first
   in the text.
4. A benchmark never fails a gate. A regression against the last release is looked at before a tag.

## 8. A changelog entry

**Model:** `LogicAL/CHANGELOG.md:8-25`.

1. In the same commit as the change, under `## Unreleased`, in the first section that fits: Breaking, Deprecated, Added, Changed, Fixed, Security,
   Development.
2. Say what a user sees: what was wrong, since which version if known, on which input; what to do. No file names, no process words.
3. A correctness finding opens with **Wrong answer:**, **Crash:** or **Broken guarantee:**, and the record of `RELEASING.md` gets its line in the same
   commit.
4. A break says what replaces the old form, and waits as CONVENTIONS.md section 3 says.

## 9. A release

**Model:** `sciforge/docs/adopting.md`, section 2.

1. `main` green, `## Unreleased` complete, the correctness record up to date.
2. `make check-release`, then `make release DRY_RUN=1` and read the annotation.
3. The maintainer runs `make release`. Nobody else tags or publishes.
4. After it: install the published package in a fresh environment and run the README's quick start.

## 10. A new library

1. Copy the root files and the tree from the youngest library that `family_check.py` reports clean; replace the names.
2. `docs/design.md` first: the scope and its limits, the layers, the oracle of each, what is promised.
3. Add it to `check/family.toml` and to SciForge's `ecosystem.yml`.

**Done when** `family_check.py --project <Name>` reports nothing, before the first algorithm is written.
