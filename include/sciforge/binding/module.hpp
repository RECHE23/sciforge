// SciForge binding substrate — declarative module surface (Limited-API, abi3-safe).
//
// SCIFORGE_MODULE(modname, "qualified.error", m) { m.def<&f>("f"); ... } expands to
// PyInit_<modname>: it creates the module, registers the error type once, binds the
// error getter once, runs the registration block (the m.def<…> / m.raw(…) calls
// accumulate a method table), and PyModule_AddFunctions. So the consumer writes
// m.def<&f>("f") instead of def<&getter, &f>("f") — the getter is baked into the
// builder. SCIFORGE_BINDING_ERROR_GETTER; forward-declares the getter so manual
// functions earlier in the file can call sciforge_module_error() too. One module per
// translation unit.
#ifndef SCIFORGE_BINDING_MODULE_HPP
#define SCIFORGE_BINDING_MODULE_HPP

#include <Python.h>

#include <sciforge/binding/class.hpp>
#include <sciforge/binding/dispatch.hpp>
#include <sciforge/binding/error.hpp>

#include <vector>

// Hidden from other shared objects: on Linux, GCC makes the statics of an inline function or a template one per
// process (STB_GNU_UNIQUE), so two extensions would share their registries without it.
#if defined(__GNUC__)
#pragma GCC visibility push(hidden)
#endif

namespace sciforge::binding {

  // Accumulates a module's method table; the error getter is baked into its type, so
  // .def<&f>(...) forwards to def<Getter, &f>(...).
  template <PyObject* (*Getter)()>
  class module_builder {
  public:

    module_builder(std::vector<PyMethodDef>& table,
                   PyObject*                 module) : table_(table), module_(module)
    {}

    // Wrap a C++ type T as a heap type and add it to the module. The returned builder
    // accumulates the type's methods/properties and creates the type when it finalizes (at
    // the end of its full expression), so the usual one-statement chain just works.
    template <class T>
    class_<T, Getter> type(const char* qualified_name)
    {
      return class_<T, Getter> {qualified_name, module_};
    }

    template <auto Func>
    module_builder& def(const char* name,
                        const char* doc = nullptr)
    {
      table_.push_back(::sciforge::binding::def<Getter, Func>(name, doc));
      return *this;
    }

    template <auto Func, class Spec0, class... Specs>
    module_builder& def(const char* name,
                        const char* doc,
                        Spec0       spec0,
                        Specs...    specs)
    {
      table_.push_back(::sciforge::binding::def<Getter, Func>(name, doc, spec0, specs ...));
      return *this;
    }

    // A raw PyCFunction, for the handful of entries the dispatch does not cover
    // (variadic, owned-capsule factories, …).
    module_builder& raw(const char* name,
                        PyCFunction func,
                        int         flags,
                        const char* doc = nullptr)
    {
      table_.push_back(PyMethodDef {.ml_name = name, .ml_meth = func, .ml_flags = flags, .ml_doc = doc});
      return *this;
    }

  private:

    std::vector<PyMethodDef>& table_;
    PyObject*                 module_;
  };
}  // namespace sciforge::binding

#if defined(__GNUC__)
#pragma GCC visibility pop
#endif

// A free-threaded CPython (3.13t, 3.14t: Py_GIL_DISABLED) re-enables the GIL for an extension that does not say it
// runs without one. The substrate's state is written at import only (the method and type tables, each function's
// keyword spec), which the import lock serialises, and read afterwards: SCIFORGE_MODULE says so. A consumer whose own
// state is not safe without the GIL defines SCIFORGE_BINDING_KEEP_GIL before including this header, and its module
// then keeps the GIL.
#ifdef Py_GIL_DISABLED
#define SCIFORGE_BINDING_NO_GIL(module) PyUnstable_Module_SetGIL(module, Py_MOD_GIL_NOT_USED);
#else
#define SCIFORGE_BINDING_NO_GIL(module)
#endif
#if defined(Py_GIL_DISABLED) && !defined(SCIFORGE_BINDING_KEEP_GIL)
#define SCIFORGE_BINDING_MODULE_GIL(module) PyUnstable_Module_SetGIL(module, Py_MOD_GIL_NOT_USED)
#else
#define SCIFORGE_BINDING_MODULE_GIL(module) 0
#endif

// Forward declaration of the module error getter (fixed name within the TU), so
// functions defined before SCIFORGE_MODULE can call sciforge_module_error().
#define SCIFORGE_BINDING_ERROR_GETTER PyObject* sciforge_module_error()

#define SCIFORGE_MODULE(modname, errorname, m)                                                  \
        namespace {                                                                                 \
          PyObject* sciforge_module_error_storage = nullptr;                                          \
        }                                                                                           \
        SCIFORGE_BINDING_ERROR_GETTER { return sciforge_module_error_storage; }                     \
        void sciforge_module_register(::sciforge::binding::module_builder<&sciforge_module_error>&);\
        namespace {                                                                                 \
          PyModuleDef sciforge_module_def = {PyModuleDef_HEAD_INIT, #modname, nullptr, -1,            \
                                             nullptr, nullptr, nullptr, nullptr, nullptr};            \
        }                                                                                           \
        PyMODINIT_FUNC PyInit_##modname()                                                           \
        {                                                                                           \
          PyObject* module = PyModule_Create(&sciforge_module_def);                              \
          if (module == nullptr) {                                                                \
            return nullptr;                                                                     \
          }                                                                                       \
          if (SCIFORGE_BINDING_MODULE_GIL(module) < 0) {                                          \
            Py_DECREF(module);                                                                  \
            return nullptr;                                                                     \
          }                                                                                       \
          sciforge_module_error_storage = ::sciforge::binding::register_error(module, errorname); \
          if (sciforge_module_error_storage == nullptr) {                                         \
            Py_DECREF(module);                                                                  \
            return nullptr;                                                                     \
          }                                                                                       \
          static std::vector<PyMethodDef> sciforge_module_table;                                  \
          sciforge_module_table.clear();  /* a sub-interpreter re-import re-registers; start fresh */ \
          ::sciforge::binding::module_builder<&sciforge_module_error> m(sciforge_module_table,    \
                                                                        module);                  \
          ++::sciforge::binding::registration_epoch();                                            \
          try { /* an exception must not cross the extern "C" PyInit: it becomes the import's error */ \
            sciforge_module_register(m);                                                          \
          }                                                                                       \
          catch (...) {                                                                           \
            ::sciforge::binding::set_cpp_error(sciforge_module_error_storage);                    \
            Py_DECREF(module);                                                                  \
            return nullptr;                                                                     \
          }                                                                                       \
          if (PyErr_Occurred() != nullptr) { /* a default failed to allocate, or a spec registered twice */ \
            Py_DECREF(module);                                                                  \
            return nullptr;                                                                     \
          }                                                                                       \
          sciforge_module_table.push_back(PyMethodDef {nullptr, nullptr, 0, nullptr});            \
          if (PyModule_AddFunctions(module, sciforge_module_table.data()) < 0) {                  \
            Py_DECREF(module);                                                                  \
            return nullptr;                                                                     \
          }                                                                                       \
          return module;                                                                          \
        }                                                                                           \
        void sciforge_module_register(::sciforge::binding::module_builder<&sciforge_module_error>& m)

#endif // SCIFORGE_BINDING_MODULE_HPP
