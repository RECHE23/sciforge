// SciForge binding substrate — per-argument casters (Limited-API, abi3-safe).
//
// caster<T> bridges one C++ value <-> one Python object. Contract:
//   from_python(PyObject*) -> a C++ value or a BORROWED view (never an owning
//                             PyObject*); throws binding::cast_error on a type
//                             mismatch ("expected X, got Y").
//   to_python(const T&)    -> a NEW reference.
// Only the site-justified types are specialized (anti-cruft): bool, the integral
// types, double, str (std::string / std::string_view, str-only), bytes_view
// (bytes-only), std::vector<T> (return side), and PyObject* (pass-through). A
// binding adds its own capsule handles by specializing caster<HandleT> (see the
// pattern note at the bottom). Uses only Py_LIMITED_API functions.
#ifndef SCIFORGE_BINDING_CONVERT_HPP
#define SCIFORGE_BINDING_CONVERT_HPP

#include <Python.h>

#include <sciforge/binding/error.hpp>

#include <cstddef>
#include <limits>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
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

  // A conversion failure (wrong Python type / out of range). The dispatch maps it to
  // a Python TypeError; it never reaches set_cpp_error.
  struct cast_error : std::runtime_error {
    using std::runtime_error::runtime_error;
  };

  // The Python type name of an object, for "expected X, got Y" messages. Limited-API
  // (no tp_name access): go through type(o).__name__. Only called on the error path.
  inline std::string py_type_name(PyObject* obj)
  {
    PyObject*   type = PyObject_Type(obj);                                   // new ref
    PyObject*   name = (type != nullptr) ? PyObject_GetAttrString(type, "__name__") : nullptr;
    std::string out  = "?";
    if (name != nullptr) {
      Py_ssize_t  size = 0;
      const char* data = PyUnicode_AsUTF8AndSize(name, &size);
      if (data != nullptr) {
        out.assign(data, static_cast<std::size_t>(size));
      }
    }
    Py_XDECREF(name);
    Py_XDECREF(type);
    return out;
  }

  // Primary template — undefined; only the specializations below exist.
  template <class T, class Enable = void>
  struct caster;

  // PyObject* — pass-through. Borrowed in (the dispatch hands the borrowed tuple item
  // straight through). Out, CPython's convention: a function returning PyObject* hands over a NEW
  // reference (Py_NewRef what it got as an argument), and nullptr means it set a Python error.
  template <>
  struct caster<PyObject*> {
    static PyObject* from_python(PyObject* obj)
    {
      return obj;
    }                                                                        // borrowed

    static PyObject* to_python(PyObject* obj)
    {
      if (obj == nullptr) {
        throw error_already_set {};
      }
      return obj;                                                            // the function's new ref
    }
  };

  // bool — truthiness in (matches the 'p' format), True/False out.
  template <>
  struct caster<bool> {
    static bool from_python(PyObject* obj)
    {
      const int truth = PyObject_IsTrue(obj);
      if (truth < 0) {
        throw error_already_set {}; // __bool__ raised: its error stands
      }
      return truth != 0;
    }

    static PyObject* to_python(bool value)
    {
      return PyBool_FromLong(value ? 1 : 0);
    }
  };

  // Integers — ONE caster for every integral type (int, long, long long, Py_ssize_t).
  // Separate caster<long long> + caster<Py_ssize_t> would be the SAME specialization
  // on LLP64 (Windows, where Py_ssize_t is long long) and fail to compile, so the
  // integral types are handled uniformly through long long + a range check.
  template <class T>
  struct caster<T, std::enable_if_t<std::is_integral_v<T> && !std::is_same_v<T, bool>>> {
    // An int, or what __index__ makes one (numpy.int64): not a float. An __index__ that raises
    // something else than TypeError keeps its error.
    static T from_python(PyObject* obj)
    {
      if (PyLong_Check(obj) != 0) {
        return from_int(obj);
      }
      PyObject* index = PyNumber_Index(obj);    // new ref
      if (index == nullptr) {
        if (PyErr_ExceptionMatches(PyExc_TypeError) == 0) {
          throw error_already_set {};
        }
        PyErr_Clear();
        throw cast_error("expected int, got " + py_type_name(obj));
      }
      try {
        const T value = from_int(index);
        Py_DECREF(index);
        return value;
      } catch (...) {
        Py_DECREF(index);
        throw;
      }
    }

    static T from_int(PyObject* obj)
    {
      if constexpr (std::is_unsigned_v<T> && sizeof(T) >= sizeof(unsigned long long)) {
        // Past long long's range: its max read as a long long is -1, which no value fits under.
        const unsigned long long wide = PyLong_AsUnsignedLongLong(obj);
        if (wide == std::numeric_limits<unsigned long long>::max() && PyErr_Occurred() != nullptr) {
          PyErr_Clear();
          throw cast_error("int out of range");
        }
        return static_cast<T>(wide);
      }
      else {
        const long long wide = PyLong_AsLongLong(obj);
        if (wide == -1 && PyErr_Occurred() != nullptr) {
          PyErr_Clear();
          throw cast_error("int out of range");
        }
        bool fits {};
        if constexpr (std::is_signed_v<T>) {
          fits = wide >= static_cast<long long>(std::numeric_limits<T>::min())
                 && wide <= static_cast<long long>(std::numeric_limits<T>::max());
        }
        else {
          fits = wide >= 0
                 && static_cast<unsigned long long>(wide) <= static_cast<unsigned long long>(std::numeric_limits<T>::max());
        }
        if (!fits) {
          throw cast_error("int out of range");
        }
        return static_cast<T>(wide);
      }
    }

    static PyObject* to_python(T value)
    {
      if constexpr (std::is_unsigned_v<T>) {
        return PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(value));
      }
      else {
        return PyLong_FromLongLong(static_cast<long long>(value));
      }
    }
  };

  // double.
  template <>
  struct caster<double> {
    static double from_python(PyObject* obj)
    {
      const double value = PyFloat_AsDouble(obj);
      if (value == -1.0 && PyErr_Occurred() != nullptr) {
        // Only a TypeError says the object is no number: an int too large (OverflowError), or a
        // __float__ interrupted (KeyboardInterrupt), keeps its error.
        if (PyErr_ExceptionMatches(PyExc_TypeError) == 0) {
          throw error_already_set {};
        }
        PyErr_Clear();
        throw cast_error("expected float, got " + py_type_name(obj));
      }
      return value;
    }

    static PyObject* to_python(double value)
    {
      return PyFloat_FromDouble(value);
    }
  };

  // str (only) — shared UTF-8 extraction; the returned view is valid only while the
  // str object is alive (during the call).
  inline std::string_view as_utf8(PyObject* obj)
  {
    if (PyUnicode_Check(obj) == 0) {
      throw cast_error("expected str, got " + py_type_name(obj));
    }
    Py_ssize_t  size = 0;
    const char* data = PyUnicode_AsUTF8AndSize(obj, &size);
    if (data == nullptr) {
      throw error_already_set {}; // a lone surrogate: Python's UnicodeEncodeError stands
    }
    return {data, static_cast<std::size_t>(size)};
  }

  // Shared str-out path: a new str from a UTF-8 byte range (std::string / std::string_view).
  inline PyObject* to_python_utf8(const char* data,
                                  std::size_t size)
  {
    return PyUnicode_FromStringAndSize(data, static_cast<Py_ssize_t>(size));
  }

  template <>
  struct caster<std::string_view> {
    // The view borrows the str's buffer — it must NOT escape the call.
    static std::string_view from_python(PyObject* obj)
    {
      return as_utf8(obj);
    }

    static PyObject*         to_python(std::string_view value)
    {
      return to_python_utf8(value.data(), value.size());
    }
  };

  template <>
  struct caster<std::string> {
    static std::string from_python(PyObject* obj)
    {
      return std::string(as_utf8(obj));
    }

    static PyObject*   to_python(const std::string& value)
    {
      return to_python_utf8(value.data(), value.size());
    }
  };

  // bytes (only). A borrowed view of the bytes buffer (valid during the call).
  struct bytes_view {
    const char* data = nullptr;
    Py_ssize_t  size = 0;
  };

  template <>
  struct caster<bytes_view> {
    static bytes_view from_python(PyObject* obj)
    {
      if (PyBytes_Check(obj) == 0) {
        throw cast_error("expected bytes, got " + py_type_name(obj));
      }
      char*      data = nullptr;
      Py_ssize_t size = 0;
      if (PyBytes_AsStringAndSize(obj, &data, &size) < 0) {
        throw cast_error("invalid bytes");
      }
      return bytes_view {.data = data, .size = size};
    }
  };

  // std::optional<T> (arg side) — None -> std::nullopt, otherwise caster<T>::from_python.
  // The site: an optional argument that is "a T or None" and must stay plain C++. It
  // composes with the arg-syntax None sentinel: an optional arg whose default is
  // binding::none is materialized once to Py_None, so an absent OR an explicit None
  // argument both arrive here as Py_None and become std::nullopt; any other value goes
  // through caster<T>. The motivating site is an optional where None is a genuine value
  // distinct from absent (e.g. scinum asarray's z=str-or-None). An optional that defaults
  // to a concrete value instead (None must be rejected) uses caster<T> + arg(...)=literal,
  // NOT this. to_python is intentionally absent: no return site produces an optional yet —
  // add it the day one does (anti-cruft).
  template <class T>
  struct caster<std::optional<T>, void> {
    static std::optional<T> from_python(PyObject* obj)
    {
      if (obj == Py_None) {
        return std::nullopt;
      }
      return caster<T>::from_python(obj);
    }
  };

  // std::vector<T> -> list (return side; built element-wise through caster<T>).
  template <class T>
  struct caster<std::vector<T>, void> {
    static PyObject* to_python(const std::vector<T>& items)
    {
      PyObject* list = PyList_New(static_cast<Py_ssize_t>(items.size()));
      if (list == nullptr) {
        throw error_already_set {};
      }
      try {
        for (std::size_t i = 0; i < items.size(); ++i) {
          PyObject* element = caster<T>::to_python(items[i]);
          if (element == nullptr) {
            throw error_already_set {};
          }
          PyList_SetItem(list, static_cast<Py_ssize_t>(i), element); // steals element
        }
      } catch (...) {
        Py_DECREF(list); // the items set so far go with it; an inner list that threw released its own
        throw;
      }
      return list;
    }
  };

  // std::tuple<Ts...> -> tuple (return side; each element through its OWN caster — the
  // heterogeneous analogue of the vector caster). The motivating site is a multi-value
  // return (scinum's qr/eigh/svd). Taken BY VALUE and the elements MOVED into their casters,
  // so a heavy element (a Tensor) is moved, not copied — parity with a hand-rolled wrap (one
  // copy total). from_python is intentionally absent: no argument site takes a tuple yet —
  // add it the day one does.
  template <class ... Ts>
  struct caster<std::tuple<Ts...>, void> {
    static PyObject* to_python(std::tuple<Ts...> values)
    {
      PyObject* tuple = PyTuple_New(static_cast<Py_ssize_t>(sizeof...(Ts)));
      if (tuple == nullptr) {
        throw error_already_set {};
      }
      try {
        set_all(tuple, values, std::index_sequence_for<Ts...> {}); // moves each element out of the local copy
      } catch (...) {
        Py_DECREF(tuple);                                          // drops the already-set items too; unset slots are null
        throw;
      }
      return tuple;
    }

  private:

    template <std::size_t... I>
    static void set_all(PyObject*                 tuple,
                        std::tuple<Ts...>&        values,
                        std::index_sequence<I...> /*seq*/)
    {
      (set_item<I>(tuple, std::move(std::get<I>(values))), ...);
    }

    template <std::size_t I, class U>
    static void set_item(PyObject* tuple,
                         U&&       value)
    {
      PyObject* element = caster<std::decay_t<U>>::to_python(std::forward<U>(value));
      if (element == nullptr) {
        throw error_already_set {};
      }
      PyTuple_SetItem(tuple, static_cast<Py_ssize_t>(I), element);     // steals element
    }
  };

  // Per-binding capsule handles: a binding specializes caster<HandleT> itself, e.g.
  //
  //   template <> struct sciforge::binding::caster<cursor_state*> {
  //       static cursor_state* from_python(PyObject* o) {
  //           auto* p = static_cast<cursor_state*>(PyCapsule_GetPointer(o, "name"));
  //           if (p == nullptr) throw cast_error("expected a <name> capsule");
  //           return p;
  //       }
  //   };
  //
  // This is documented, not shipped — the substrate carries no binding-specific types.
}  // namespace sciforge::binding

#if defined(__GNUC__)
#pragma GCC visibility pop
#endif

#endif // SCIFORGE_BINDING_CONVERT_HPP
