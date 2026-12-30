# SciForge

Shared infrastructure for a scientific-computing ecosystem: the canonical C++
test harness at
`<sciforge/test/framework.hpp>` (the header-only CMake target `sciforge::test`)
and the shared lint configuration in `lint/`. SciForge is header-only
infrastructure and **never a runtime dependency**. Its one published artifact is
`sciforge-build` on PyPI — the C++ binding-substrate headers a consumer renders at
wheel-build time — released with each tag (`release.yml`).

`make test` builds and runs the self-tests (a passing smoke test plus a
`WILL_FAIL` meta test that proves the harness detects failures).

## Consuming SciForge

The harness is consumed two ways; both put `include/` on the test target's
include path, so the headers are reached as `<sciforge/test/framework.hpp>`.

**1. Sibling checkout (local development).** Point a cache variable at a sibling
clone and wire it onto the test binary:

```cmake
set(SCIFORGE_INCLUDE_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../sciforge/include"
    CACHE PATH "Path to SciForge's include directory")
target_include_directories(my_tests PRIVATE "${SCIFORGE_INCLUDE_DIR}")
```

Uncommitted cross-repo edits are visible immediately — handy while co-developing
the harness and its consumers.

**2. FetchContent + pinned tag (CI / reproducible builds).** Pull a pinned
CalVer tag from the remote, no on-disk-layout assumption:

```cmake
include(FetchContent)
FetchContent_Declare(sciforge
    GIT_REPOSITORY https://github.com/RECHE23/sciforge.git
    GIT_TAG        v2026.12.1)   # the release that published this README (each release writes its own tag here)
FetchContent_MakeAvailable(sciforge)
target_link_libraries(my_tests PRIVATE sciforge::test)
```

A worked external example lives in `examples/dummy_consumer/` (it uses
`SOURCE_DIR` instead of a remote so it builds against the local tree).

## Binding substrate (`sciforge/binding/`)

SciForge also owns the **C++ binding substrate** — the proven helpers every abi3
CPython binding in the ecosystem needs, at `include/sciforge/binding/` (namespace
`sciforge::binding`, Limited-API only, cp310+):

- **`error.hpp`** — `set_cpp_error(PyObject* error_type)` (the C++→Python exception
  bridge: `bad_alloc`→`MemoryError`, `std::exception`→`error_type`, else internal
  error) and `register_error(module, name, base = nullptr)`.
- **`gil.hpp`** — `gil_release` (RAII, restores the GIL on every exit incl. a throw)
  and `scoped_gil_release(bool above)` (release only above the consumer's threshold).

Unlike the dev-only test harness, the binding substrate is a **substrate**: it
compiles into each binding's abi3 `.so` and ships in the wheel. Two consumption paths
reach the *same* headers:

- **CMake** — link `sciforge::binding` for the include path, then
  `#include <sciforge/binding/error.hpp>`.
- **Python build** — depend on the build-time-only **`sciforge-build`** package
  (`python/sciforge-build/`) and add `sciforge_build.get_include()` to your
  extension's `include_dirs`:

  ```toml
  [build-system]
  requires = ["setuptools>=68", "wheel", "sciforge-build"]
  ```
  ```python
  import sciforge_build
  Extension(..., include_dirs=[sciforge_build.get_include()])
  ```

  `sciforge-build` is **never a runtime dependency** — it only renders the headers at
  wheel-build time.

## Shared lint configuration

SciForge also owns the lint configuration shared by every ecosystem repository,
in `lint/`:

- **`lint/clang-tidy-misra`** — the MISRA C++:2023-oriented profile (the *base*).
  A consumer's `make misra` points clang-tidy at it with `--config-file`, supplies
  its own `--header-filter`/synthetic TU, and — if it has one extra justified
  deviation — appends it on the command line with `--checks=…` rather than forking
  the file. Each consumer documents its deviations in its own `MISRA.md`.
- **`lint/misra.mk`** — the clang-tidy version the base runs under, named once. A
  consumer includes it and runs `$(MISRA_TIDY)` (clang-tidy-18 on the path, else
  Homebrew's llvm@18) after `$(MISRA_TIDY_CHECK)`, which warns when only another
  version is installed; CI's lint spine installs the version it reads there. The
  versions disagree on what they flag, so a local analysis under another one can
  pass code CI refuses.
- **`lint/uncrustify.cfg`** — the formatter config, used verbatim by every repo's
  `make format` / `format-check`.

`make lint-config` self-tests the base (`lint/test/`): it must parse and still
behave — an enabled check fires, the documented deviations stay suppressed — so a
future edit can't silently break a consumer. The check is behavioural (not
`--verify-config`-strict) because the base deliberately disables checks that exist
in only one clang-tidy version. It runs under `$(MISRA_TIDY)`, and checks that no
workflow names a clang-tidy version other than through `lint/misra.mk`.

Resolve the path the same way as the headers — a sibling `../sciforge/lint` locally,
or the pinned FetchContent checkout in CI.

## Documentation sites

`site/` holds what the libraries' documentation sites have in common, a Sphinx extension that a project's `docs/site/conf.py` reads from
the sibling checkout: [site/README.md](site/README.md) says what is here and what stays in the project. `make site-selftest` builds a
small site with it (`examples/site_consumer/`).

## License

MIT — see [LICENSE](LICENSE).
