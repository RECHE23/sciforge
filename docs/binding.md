# The binding helpers

`<sciforge/binding/…>` is the shared substrate for the abi3 CPython extensions (REAL, SciLex). It
targets the **Limited API** (`Py_LIMITED_API`), so one wheel spans CPython versions, and it keeps the
per-project extension code to the module's own logic.

## What each header provides

- **`module.hpp`** — `SCIFORGE_MODULE(name, error_qualname, m){ … }` declares the module and its
  exception type; `m.def<&fn>("name", doc)` binds a typed C++ function, `m.raw("name", cfn, flags, doc)`
  binds a hand-written `PyCFunction`. On a free-threaded CPython (3.13t, 3.14t) the module says it runs
  without the GIL; a module whose own state is not safe without it defines `SCIFORGE_BINDING_KEEP_GIL`
  before including the header, and keeps the GIL.
- **`convert.hpp`** — `caster<T>` converts between Python objects and C++ values for the `def<>` path:
  scalars, strings, bytes and `std::optional` both ways; `std::vector` and `std::tuple` are returned (as a
  list and a tuple), not taken.
- **`dispatch.hpp`** — the `def<>` machinery that adapts a C++ signature to a `PyCFunction`.
- **`error.hpp`** — `SCIFORGE_BINDING_ERROR_GETTER;` plus `set_cpp_error(module_error)`: bridge an
  in-flight C++ exception to a Python error (`bad_alloc → MemoryError`, other `std::exception →` the
  module error), so no C++ exception crosses the C-API boundary.
- **`class.hpp`** — `m.type<T>("pkg.Name")` wraps a C++ type: `.def<&fn>`, `.def_prop_ro<&fn>`, and
  `.def_init<&factory>(arg(...)…)` to make it constructible from Python. `__init__` may be called again on
  an instance and replaces its value, unless the type is `.init_once()`: a type whose data other objects
  view in place (an array interface, a buffer, a DLPack capsule) opts in, since a second `__init__` would
  free what those views read.
- **`gil.hpp`** — `gil_release` (RAII): drop the GIL around a pure-C++ region and restore it on every
  exit, including a throw.

## Shape of a binding

```cpp
#include <sciforge/binding/module.hpp>
// … other binding/ headers as needed

SCIFORGE_BINDING_ERROR_GETTER;

SCIFORGE_MODULE(_yourmod, "yourmod.error", m) {
    m.def<&your_function>("your_function", "docstring");
}
```

The GIL-release threshold and the exact error surface are the consumer's to choose; the substrate only
provides the mechanism.
