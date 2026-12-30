// SciForge binding substrate — call dispatch (Limited-API, abi3-safe).
//
// def<Getter, Func>("name") yields a PyMethodDef whose PyCFunction extracts each
// positional argument through caster<Arg_i>, calls the plain C++ Func, converts the
// return through caster<Ret>, and wraps the whole thing in the error bridge (error.hpp) — so
// a binding writes plain C++ functions instead of the repeated parse -> call ->
// convert -> catch block. Fixed arity and positional, or, with arg() specifications, keywords and defaults.
//
// The module's error type is supplied by a consumer getter baked in as a non-type
// template parameter (Getter), so the substrate holds no global and no module state.
// Uses only Py_LIMITED_API functions.
#ifndef SCIFORGE_BINDING_DISPATCH_HPP
#define SCIFORGE_BINDING_DISPATCH_HPP

#include <Python.h>

#include <sciforge/binding/convert.hpp>
#include <sciforge/binding/error.hpp>

#include <cstddef>
#include <string>
#include <tuple>
#include <type_traits>
#include <utility>
#include <vector>

// Hidden from other shared objects: on Linux, GCC makes the statics of an inline function or a template one per
// process (STB_GNU_UNIQUE), so two extensions would share their registries without it.
#if defined(__GNUC__)
#pragma GCC visibility push(hidden)
#endif

namespace sciforge::binding {

  // Signature deduction — free function pointers only: a member function is wrapped in a free one.
  template <class F>
  struct function_traits;

  template <class R, class ... Args>
  struct function_traits<R (*)(Args...)> {
    using return_type                   = R;
    static constexpr std::size_t arity  = sizeof...(Args);
    template <std::size_t I>
    using arg = std::decay_t<std::tuple_element_t<I, std::tuple<Args...>>>;
  };

  namespace detail {

    // Extract every argument and call. The from_python pack expands as the call's
    // arguments, whose evaluation order is unspecified in C++ — safe here because the
    // casters are pure (convert-or-throw, no cross-argument side effects).
    template <auto Func, std::size_t... I>
    PyObject* invoke(PyObject* args,
                     std::index_sequence<I...> /*seq*/)
    {
      using traits = function_traits<decltype(Func)>;
      if constexpr (std::is_void_v<typename traits::return_type>) {
        Func(caster<typename traits::template arg<I>>::from_python(PyTuple_GetItem(args, static_cast<Py_ssize_t>(I)))...);
        Py_RETURN_NONE;
      }
      else {
        return caster<std::decay_t<typename traits::return_type>>::to_python(
          Func(caster<typename traits::template arg<I>>::from_python(PyTuple_GetItem(args, static_cast<Py_ssize_t>(I)))...));
      }
    }
  } // namespace detail

  // The generated PyCFunction. Getter() yields the module error type for the non-cast
  // branch (a cast_error becomes a Python TypeError instead).
  template <PyObject* (*Getter)(), auto Func>
  PyObject* call_wrapper(PyObject* /*self*/,
                         PyObject* args)
  {
    using traits             = function_traits<decltype(Func)>;
    constexpr std::size_t kN = traits::arity;
    try {
      const Py_ssize_t given = PyTuple_Size(args);
      if (std::cmp_not_equal(given, kN)) {
        throw cast_error("expected " + std::to_string(kN) + " argument(s), got " +
                         std::to_string(given));
      }
      return detail::invoke<Func>(args, std::make_index_sequence<kN>{});
    } catch (const cast_error& err) {
      set_error_text(PyExc_TypeError, err.what());
      return nullptr;
    } catch (...) {
      return set_cpp_error(Getter());
    }
  }

  // Build the method-table entry. Name (and doc) are runtime; Getter + Func are baked
  // in as template parameters.
  template <PyObject* (*Getter)(), auto Func>
  PyMethodDef def(const char* name,
                  const char* doc = nullptr)
  {
    return PyMethodDef{name, call_wrapper<Getter, Func>, METH_VARARGS, doc};
  }

  // --- Keyword / optional arguments (METH_VARARGS | METH_KEYWORDS) ----------------
  //
  // arg("x") is a required parameter; arg("x") = value an optional one with a default.
  // Defaults are resolved to a Python object ONCE, at registration: a scalar/str
  // literal via PyLong/PyFloat/PyUnicode, and binding::none to Py_None (the call-time
  // sentinel for an absent PyObject* argument). At call time an absent optional uses
  // that stored default, so every parameter goes through caster<Arg_i>::from_python
  // uniformly. Required parameters must precede optional ones (PyArg's '|' rule).

  struct none_t {};
  inline constexpr none_t none {};

  template <class T>
  struct defaulted_arg {
    const char* name;
    T           value;
  };
  struct arg {
    const char* name;
    constexpr explicit arg(const char* n) : name(n)
    {}
    // The `arg("x") = default` spelling (pybind11's): assignment BUILDS a defaulted_arg and leaves
    // this arg untouched, so it deliberately returns neither `arg&` nor modifies `*this`.
    template <class T>
    // NOLINTNEXTLINE(cppcoreguidelines-c-copy-assignment-signature,misc-unconventional-assign-operator)
    constexpr defaulted_arg<T> operator=(T v) const
    {
      return defaulted_arg<T> {name, v};
    }
  };

  // Resolve a default to an OWNED Python reference (every branch, including None). On an
  // allocation failure the conversion returns nullptr; we set MemoryError and propagate the
  // nullptr — never throw, since this runs inside the extern "C" PyInit where a C++ exception
  // crossing the boundary is undefined behaviour. Uniform ownership is what lets def() safely
  // Py_XDECREF the stored defaults on a re-import (a borrowed None there would over-decref).
  template <class T>
  inline PyObject* default_object(T value)
  {
    if constexpr (std::is_same_v<T, none_t>) {
      return Py_NewRef(Py_None); // owned, not the borrowed singleton
    }
    else {
      PyObject* obj = nullptr;
      if constexpr (std::is_same_v<T, const char*>) {
        obj = PyUnicode_FromString(value);
      }
      else if constexpr (std::is_floating_point_v<T>) {
        obj = PyFloat_FromDouble(static_cast<double>(value));
      }
      else {
        static_assert(std::is_integral_v<T>, "unsupported default-argument type");
        if constexpr (std::is_unsigned_v<T>) {
          // Through long long, a value above LLONG_MAX (SIZE_MAX, a "no limit" default) would read as negative.
          obj = PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(value));
        }
        else {
          obj = PyLong_FromLongLong(static_cast<long long>(value));
        }
      }
      return obj != nullptr ? obj : PyErr_NoMemory(); // PyErr_NoMemory sets MemoryError, returns nullptr
    }
  }

  // Per-function keyword spec: kwlist (names + NULL), the all-'O' format (ending in `:name`, so
  // PyArg's messages name the function), and the resolved defaults (nullptr for a required
  // parameter). One static per Func, filled once per module import (`epoch`).
  struct kw_spec {
    std::vector<char*>     kwlist;
    std::string            format;
    std::vector<PyObject*> defaults;
    bool                   optional_started = false;
    std::size_t            epoch            = 0;
  };

  template <auto Func>
  inline kw_spec& kw_spec_for()
  {
    static kw_spec spec;
    return spec;
  }

  // Counts module imports (SCIFORGE_MODULE bumps it), so a spec filled twice within one import is
  // told apart from one a re-import fills again.
  inline std::size_t& registration_epoch()
  {
    static std::size_t epoch = 0;
    return epoch;
  }

  // Empties \p spec for a new registration of \p name. A function holds one keyword spec, keyed by
  // the function itself, so a second registration within one import would rewrite the first's
  // names and defaults: refused with SystemError (the module import then fails).
  inline bool claim_kw_spec(kw_spec&    spec,
                            const char* name)
  {
    if (spec.epoch != 0 && spec.epoch == registration_epoch()) {
      PyErr_Format(PyExc_SystemError,
                   "%s: a function registered with keyword arguments takes one registration per module", name);
      return false;
    }
    for (PyObject* owned : spec.defaults) {
      Py_XDECREF(owned); // release the previous defaults (a re-import re-registers); nullptr is a no-op
    }
    spec       = kw_spec {};
    spec.epoch = registration_epoch();
    return true;
  }

  // Whether the arg() specs put every required parameter before the optional ones (PyArg's '|').
  template <class Spec>
  inline constexpr bool is_defaulted_spec = !std::is_same_v<Spec, arg>;

  template <class ... Specs>
  inline constexpr bool required_before_optional()
  {
    constexpr bool defaulted[]   {is_defaulted_spec<Specs>...};
    bool           seen_optional {false};
    for (const bool d : defaulted) {
      if (!d && seen_optional) {
        return false;
      }
      seen_optional = seen_optional || d;
    }
    return true;
  }

  inline void add_arg(kw_spec&   spec,
                      const arg& a)
  {
    // PyArg_ParseTupleAndKeywords reads the kwlist and never writes it, but before CPython 3.13's
    // headers its parameter is `char**` -- and the bindings build against the 3.10/3.11 Limited API.
    spec.kwlist.push_back(const_cast<char*>(a.name)); // NOLINT(cppcoreguidelines-pro-type-const-cast)
    spec.format += 'O';
    spec.defaults.push_back(nullptr);
  }

  template <class T>
  inline void add_arg(kw_spec&                spec,
                      const defaulted_arg<T>& a)
  {
    if (!spec.optional_started) {
      spec.format          += '|';
      spec.optional_started = true;
    }
    spec.kwlist.push_back(const_cast<char*>(a.name));
    spec.format += 'O';
    spec.defaults.push_back(default_object(a.value));
  }

  namespace detail {
    template <std::size_t... I>
    int parse_kw(PyObject  * args,
                 PyObject  * kwargs,
                 const char* format,
                 char     ** kwlist,
                 PyObject ** objs,
                 std::index_sequence<I...> /*seq*/)
    {
      return PyArg_ParseTupleAndKeywords(args, kwargs, format, kwlist, &objs[I] ...);
    }

    template <auto Func, std::size_t... I>
    PyObject* invoke_objs(PyObject* const* objs,
                          std::index_sequence<I...> /*seq*/)
    {
      using traits = function_traits<decltype(Func)>;
      if constexpr (std::is_void_v<typename traits::return_type>) {
        Func(caster<typename traits::template arg<I>>::from_python(objs[I])...);
        Py_RETURN_NONE;
      }
      else {
        return caster<std::decay_t<typename traits::return_type>>::to_python(
          Func(caster<typename traits::template arg<I>>::from_python(objs[I])...));
      }
    }
  }  // namespace detail

  template <PyObject* (*Getter)(), auto Func>
  PyObject* call_wrapper_kw(PyObject* /*self*/,
                            PyObject* args,
                            PyObject* kwargs)
  {
    using traits             = function_traits<decltype(Func)>;
    constexpr std::size_t kN                     = traits::arity;
    kw_spec&              spec                   = kw_spec_for<Func>(); // non-const: PyArg's kwlist is char**
    PyObject*             objs[kN == 0 ? 1 : kN] = {};
    if (detail::parse_kw(args, kwargs, spec.format.c_str(), spec.kwlist.data(), objs,
                         std::make_index_sequence<kN> {}) == 0) {
      return nullptr; // PyArg sets TypeError: bad type / missing required / unknown keyword
    }
    for (std::size_t i = 0; i < kN; ++i) {
      if (objs[i] == nullptr) {
        objs[i] = spec.defaults[i]; // an absent optional uses its stored owned default
      }
      if (objs[i] == nullptr) {
        return PyErr_NoMemory();    // a default that failed to allocate at registration (OOM)
      }
    }
    try {
      return detail::invoke_objs<Func>(objs, std::make_index_sequence<kN> {});
    } catch (const cast_error& err) {
      set_error_text(PyExc_TypeError, err.what());
      return nullptr;
    } catch (...) {
      return set_cpp_error(Getter());
    }
  }

  // Keyword overload of def: requires at least one arg() spec (so it never competes
  // with the positional def above). Populates this Func's kw_spec once, here.
  template <PyObject* (*Getter)(), auto Func, class Spec0, class ... Specs>
  PyMethodDef def(const char* name,
                  const char* doc,
                  Spec0       spec0,
                  Specs...    specs)
  {
    // One arg() spec per parameter: otherwise call_wrapper_kw reads spec.defaults out
    // of bounds and the all-'O' format disagrees with parse_kw's pointer count (UB).
    static_assert(1 + sizeof...(Specs) == function_traits<decltype(Func)>::arity,
                  "the number of arg() specifications must match the function's parameter count");
    static_assert(required_before_optional<Spec0, Specs...>(),
                  "a required arg() cannot follow one with a default (an absent one would have no value)");
    kw_spec& spec = kw_spec_for<Func>();
    if (claim_kw_spec(spec, name)) {
      add_arg(spec, spec0);
      (add_arg(spec, specs), ...);
      spec.kwlist.push_back(nullptr); // NULL-terminate the kwlist
      spec.format += ':';
      spec.format += name;
    }
    // The two-step cast (-> void(*)() -> PyCFunction) is the standard CPython idiom for storing
    // a METH_KEYWORDS function (signature self,args,kwargs) in a PyCFunction slot: a direct cast
    // between unrelated function-pointer types is ill-formed, so we route through void(*)() (as
    // CPython's own PyCFunction_NewEx and pybind11 do; ~14 sites across the ecosystem).
    return PyMethodDef {.ml_name  = name,
                        .ml_meth  = reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(call_wrapper_kw<Getter, Func>)),
                        .ml_flags = METH_VARARGS | METH_KEYWORDS,
                        .ml_doc   = doc};
  }
}  // namespace sciforge::binding

#if defined(__GNUC__)
#pragma GCC visibility pop
#endif

#endif // SCIFORGE_BINDING_DISPATCH_HPP
