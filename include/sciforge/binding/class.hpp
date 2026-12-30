// SciForge binding substrate — class_<T>: wrap a C++ type as an abi3 heap type.
//
// class_<T, ErrorGetter>("pkg.Name") creates a CPython heap type whose instances hold a
// heap-allocated T at a compile-time-fixed offset, and accumulates its methods/properties:
//   .def<&free_fn>("m", doc)     — a method: free_fn's FIRST parameter is the unwrapped
//                                  instance (T& / const T&), the rest are positional arguments
//                                  through their casters (no arg() keywords or defaults, which
//                                  only module functions and def_init take). There is NO
//                                  member-pointer machinery: a real C::method is wrapped in a
//                                  free function at the call site.
//   .def_init<&make>(arg(...)…)  — Type(...) calls make, a free function returning T; with no
//                                  arg(), Type() takes no argument.
//   .def_prop_ro<&getter>("p")   — a computed read-only property (getter(const T&) -> R).
//   .raw("m", fn, flags)         — a manual PyCFunction, for the non-castable cases.
//
// Storage (the make-or-break under Py_LIMITED_API 3.10): an instance is
// wrapper<T> { PyObject_HEAD; T* held; }. The T lives on the heap; the pointer sits right
// after the object header, so it is reached by reinterpret_cast at a compile-time offset —
// PyObject_GetTypeData (3.12+) is never used. This is exactly what the hand-rolled types do.
//
// caster<T> (from SCIFORGE_WRAPPED(T)) bridges T <-> the heap type: from_python unwraps a
// borrowed reference, to_python wraps a copy. So a module function can take or return a T.
#ifndef SCIFORGE_BINDING_CLASS_HPP
#define SCIFORGE_BINDING_CLASS_HPP

#include <Python.h>

#include <sciforge/binding/convert.hpp>
#include <sciforge/binding/dispatch.hpp>
#include <sciforge/binding/error.hpp>

#include <cstddef>
#include <cstring>
#include <new>
#include <string>
#include <type_traits>
#include <utility>
#include <vector>

// Hidden from other shared objects: on Linux, GCC makes the statics of an inline function or a template one per
// process (STB_GNU_UNIQUE), so two extensions would share their registries without it.
#if defined(__GNUC__)
#pragma GCC visibility push(hidden)
#endif

namespace sciforge::binding {

  // The instance layout: the object header followed by a heap pointer to the C++ value.
  template <class T>
  struct wrapper {
    PyObject_HEAD
    T* held;
  };

  // Per-T registry: the created heap type, its qualified name, and the method/getset tables
  // (which must outlive PyType_FromSpec). One set of statics per wrapped type.
  template <class T>
  inline PyObject*& class_type()
  {
    static PyObject* type = nullptr;
    return type;
  }

  template <class T>
  inline const char*& class_name()
  {
    static const char* name = "?";
    return name;
  }

  template <class T>
  inline std::vector<PyMethodDef>& class_methods()
  {
    static std::vector<PyMethodDef> table;
    return table;
  }

  template <class T>
  inline std::vector<PyGetSetDef>& class_getsets()
  {
    static std::vector<PyGetSetDef> table;
    return table;
  }

  // Unwrap a borrowed instance to a reference into its held T (valid for the call). A wrong
  // type becomes a cast_error -> TypeError.
  template <class T>
  inline T& class_unwrap(PyObject* obj)
  {
    PyObject* type = class_type<T>();
    // The object's real type, not its `__class__`: a stand-in that claims the class (a mock) holds no T.
    if (type == nullptr || PyObject_TypeCheck(obj, reinterpret_cast<PyTypeObject*>(type)) == 0) {
      throw cast_error(std::string("expected a ") + class_name<T>());
    }
    T* held = reinterpret_cast<wrapper<T>*>(obj)->held;
    if (held == nullptr) {                                   // __new__ without __init__
      throw cast_error(std::string("uninitialized ") + class_name<T>());
    }
    return *held;
  }

  // Wrap a C++ value in a new instance (a fresh heap copy owned by the object).
  template <class T>
  inline PyObject* class_wrap(T value)
  {
    PyObject* type = class_type<T>();
    if (type == nullptr) {
      PyErr_SetString(PyExc_SystemError, "wrapped type not registered");
      return nullptr;
    }
    PyObject* obj = PyType_GenericAlloc(reinterpret_cast<PyTypeObject*>(type), 0);
    if (obj == nullptr) {
      return nullptr;
    }
    T* held = new (std::nothrow) T(std::move(value));
    if (held == nullptr) {
      Py_DECREF(obj);
      return PyErr_NoMemory();
    }
    reinterpret_cast<wrapper<T>*>(obj)->held = held;
    return obj;
  }

  template <class T>
  inline void class_dealloc(PyObject* self)
  {
    delete reinterpret_cast<wrapper<T>*>(self)->held;
    PyTypeObject* tp = Py_TYPE(self);
    PyObject_Free(self);
    Py_DECREF(reinterpret_cast<PyObject*>(tp));
  }

  namespace detail {
    // Call free_fn(self, arg_1, ..., arg_n) where the args come from the positional tuple
    // (the function's first parameter is the instance, so the I-th tuple item feeds the
    // (I+1)-th function parameter).
    template <auto Func, class T, std::size_t... I>
    PyObject* invoke_method(T&        self,
                            PyObject* args,
                            std::index_sequence<I...> /*seq*/)
    {
      using traits = function_traits<decltype(Func)>;
      if constexpr (std::is_void_v<typename traits::return_type>) {
        Func(self, caster<typename traits::template arg<I + 1>>::from_python(
               PyTuple_GetItem(args, static_cast<Py_ssize_t>(I)))...);
        Py_RETURN_NONE;
      }
      else {
        return caster<std::decay_t<typename traits::return_type>>::to_python(
          Func(self, caster<typename traits::template arg<I + 1>>::from_python(
                 PyTuple_GetItem(args, static_cast<Py_ssize_t>(I)))...));
      }
    }
  }  // namespace detail

  // The generated PyCFunction for a method: unwrap self, then dispatch the remaining
  // positional arguments exactly like a free function.
  template <class T, PyObject* (*Getter)(), auto Func>
  PyObject* call_method(PyObject* self,
                        PyObject* args)
  {
    using traits                 = function_traits<decltype(Func)>;
    constexpr std::size_t kArity = traits::arity;
    static_assert(kArity >= 1, "a method's first parameter must be the instance");
    constexpr std::size_t kArgs = kArity - 1;
    try {
      if (PyTuple_Size(args) != static_cast<Py_ssize_t>(kArgs)) {
        throw cast_error("expected " + std::to_string(kArgs) + " argument(s), got " +
                         std::to_string(PyTuple_Size(args)));
      }
      T& self_obj = class_unwrap<T>(self);
      return detail::invoke_method<Func, T>(self_obj, args, std::make_index_sequence<kArgs> {});
    } catch (const cast_error& err) {
      set_error_text(PyExc_TypeError, err.what());
      return nullptr;
    } catch (...) {
      return set_cpp_error(Getter());
    }
  }

  // The generated getter for a computed read-only property: unwrap self, call getter(self), and
  // convert through the return type's caster. A getter returning PyObject* (a computed dict/tuple no
  // value-caster can build, e.g. a shape tuple or an array-interface dict) hands over a new
  // reference, as every PyObject* return does (caster<PyObject*>).
  template <class T, PyObject* (*Getter)(), auto Get>
  PyObject* property_getter(PyObject* self,
                            void* /*closure*/)
  {
    try {
      T& self_obj = class_unwrap<T>(self);
      using R     = std::decay_t<decltype(Get(self_obj))>;
      return caster<R>::to_python(Get(self_obj));
    } catch (const cast_error& err) {
      set_error_text(PyExc_TypeError, err.what());
      return nullptr;
    } catch (...) {
      return set_cpp_error(Getter());
    }
  }

  // The generated tp_repr: unwrap self and call repr(self) -> std::string. A reprfunc is a
  // dedicated slot (CPython does NOT wire tp_repr from a __repr__ in tp_methods for a
  // PyType_FromSpec heap type), so def_repr exists. An uninitialized instance reprs as a
  // placeholder rather than raising (repr must not raise).
  template <class T, PyObject* (*Getter)(), auto Repr>
  PyObject* class_repr(PyObject* self)
  {
    try {
      T&          self_obj = class_unwrap<T>(self);
      std::string text     = Repr(self_obj);
      return PyUnicode_FromStringAndSize(text.data(), static_cast<Py_ssize_t>(text.size()));
    } catch (const cast_error&) {
      return PyUnicode_FromString("<uninitialized>");
    } catch (...) {
      return set_cpp_error(Getter());
    }
  }

  // The generated tp_richcompare: only == and != are wired, via Eq(const T&, const T&) -> bool. A
  // comparison other than == / !=, or against anything that is not an instance of this wrapped type,
  // returns NotImplemented so Python falls back correctly (an uninitialised instance compares unequal).
  // A dedicated slot: PyType_FromSpec does not wire tp_richcompare from a tp_methods __eq__.
  template <class T, PyObject* (*Getter)(), auto Eq>
  PyObject* class_richcompare(PyObject* self,
                              PyObject* other,
                              int       op)
  {
    if (op != Py_EQ && op != Py_NE) {
      Py_RETURN_NOTIMPLEMENTED;
    }
    if (class_type<T>() == nullptr
        || PyObject_TypeCheck(other, reinterpret_cast<PyTypeObject*>(class_type<T>())) == 0) {
      Py_RETURN_NOTIMPLEMENTED;
    }
    try {
      const bool equal  {Eq(class_unwrap<T>(self), class_unwrap<T>(other))};
      const bool result {op == Py_EQ ? equal : !equal};
      if (result) {
        Py_RETURN_TRUE;
      }
      Py_RETURN_FALSE;
    } catch (const cast_error&) {
      Py_RETURN_NOTIMPLEMENTED; // an uninitialised operand is not comparable
    } catch (...) {
      return set_cpp_error(Getter());
    }
  }

  // The generated tp_hash: Hash(const T&) -> std::size_t, mapped to Py_hash_t (never -1, which Python
  // reserves as the error sentinel). A dedicated slot, like tp_repr / tp_richcompare.
  template <class T, PyObject* (*Getter)(), auto Hash>
  Py_hash_t class_hash(PyObject* self)
  {
    try {
      const auto      value {static_cast<Py_hash_t>(Hash(class_unwrap<T>(self)))};
      return value == -1 ? -2 : value;
    } catch (const cast_error& err) {
      set_error_text(PyExc_TypeError, err.what());  // an uninitialised instance, as every other slot says it
      return -1;
    } catch (...) {
      set_cpp_error(Getter());
      return -1;
    }
  }

  namespace detail {
    // Call Factory(arg_0, ..., arg_n) from the parsed objects — the factory's parameters
    // map one-to-one to the constructor arguments (no leading self, unlike a method).
    template <auto Factory, std::size_t... I>
    auto invoke_factory(PyObject* const*          objs,
                        std::index_sequence<I...> /*seq*/)
    {
      using traits = function_traits<decltype(Factory)>;
      return Factory(caster<typename traits::template arg<I>>::from_python(objs[I])...);
    }
  }  // namespace detail

  // tp_init for a constructible wrapped type: parse the keyword arguments (the arg() syntax
  // kw_spec), call the factory, and store its result as the held T. A second __init__ is refused:
  // it would delete the held T under a method still running on it (`T& self` across a callback or a
  // released GIL) and under any view of its data (an array interface, a buffer, a DLPack capsule).
  template <class T, PyObject* (*Getter)(), auto Factory>
  int class_init(PyObject* self,
                 PyObject* args,
                 PyObject* kwds)
  {
    using traits             = function_traits<decltype(Factory)>;
    constexpr std::size_t kN                     = traits::arity;
    if (reinterpret_cast<wrapper<T>*>(self)->held != nullptr) {
      PyErr_Format(PyExc_TypeError, "%s cannot be re-initialized", class_name<T>());
      return -1;
    }
    kw_spec&              spec                   = kw_spec_for<Factory>();
    PyObject*             objs[kN == 0 ? 1 : kN] = {};
    if (detail::parse_kw(args, kwds, spec.format.c_str(), spec.kwlist.data(), objs,
                         std::make_index_sequence<kN> {}) == 0) {
      return -1;
    }
    for (std::size_t i = 0; i < kN; ++i) {
      if (objs[i] == nullptr) {
        objs[i] = spec.defaults[i]; // an absent optional uses its stored owned default
      }
      if (objs[i] == nullptr) {
        PyErr_NoMemory();           // a default that failed to allocate at registration (OOM)
        return -1;
      }
    }
    try {
      T value = detail::invoke_factory<Factory>(objs, std::make_index_sequence<kN> {});
      reinterpret_cast<wrapper<T>*>(self)->held = new T(std::move(value));
      return 0;
    } catch (const cast_error& err) {
      set_error_text(PyExc_TypeError, err.what());
      return -1;
    } catch (...) {
      set_cpp_error(Getter());
      return -1;
    }
  }

  // The builder. Methods/properties accumulate into the per-T tables; the heap type is
  // created (and added to the module) once, when the builder is finalized at the end of its
  // full expression — so the usual one-statement chain just works:
  //   m.type<Widget>("pkg.Widget").def<&area>("area").def_prop_ro<&width>("width");
  template <class T, PyObject* (*Getter)()>
  class class_ {
  public:

    class_(const char* qualified_name,
           PyObject*   module)
      : module_(module)
    {
      // A second registration of the same T (a sub-interpreter re-import) must NOT touch the
      // tables that back the already-created type — appending would realloc the static and
      // dangle the pointers the first PyType_FromSpec captured. The whole builder goes inert
      // (every def* below, and finish, are no-ops on the tables); finish reuses the type.
      if (class_type<T>() != nullptr) {
        return;
      }
      class_name<T>()    = qualified_name;
      class_methods<T>() = {};
      class_getsets<T>() = {};
    }

    class_(const class_&)            = delete;
    class_& operator=(const class_&) = delete;

    ~class_()
    {
      finish();
    }

    template <auto Func>
    class_& def(const char* name,
                const char* doc = nullptr)
    {
      if (class_type<T>() != nullptr) {
        return *this; // inert on a re-import: no push_back, no realloc of the live table
      }
      class_methods<T>().push_back(PyMethodDef {name, call_method<T, Getter, Func>, METH_VARARGS, doc});
      return *this;
    }

    template <auto Get>
    class_& def_prop_ro(const char* name,
                        const char* doc = nullptr)
    {
      if (class_type<T>() != nullptr) {
        return *this;
      }
      class_getsets<T>().push_back(
        PyGetSetDef {.name    = name,
                     .get     = property_getter<T, Getter, Get>,
                     .set     = nullptr,
                     .doc     = doc,
                     .closure = nullptr});
      return *this;
    }

    // Wire __repr__ (the tp_repr slot) to a free function Repr(const T&) -> std::string.
    template <auto Repr>
    class_& def_repr()
    {
      if (class_type<T>() != nullptr) {
        return *this;
      }
      repr_ = class_repr<T, Getter, Repr>;
      return *this;
    }

    // Wire __eq__ / __ne__ (the tp_richcompare slot) to a free function Eq(const T&, const T&) -> bool.
    template <auto Eq>
    class_& def_richcompare()
    {
      if (class_type<T>() != nullptr) {
        return *this;
      }
      richcompare_ = class_richcompare<T, Getter, Eq>;
      return *this;
    }

    // Wire __hash__ (the tp_hash slot) to a free function Hash(const T&) -> std::size_t. Pair it with
    // def_richcompare so equal values hash equal (Python's hashable contract).
    template <auto Hash>
    class_& def_hash()
    {
      if (class_type<T>() != nullptr) {
        return *this;
      }
      hash_ = class_hash<T, Getter, Hash>;
      return *this;
    }

    class_& raw(const char* name,
                PyCFunction func,
                int         flags,
                const char* doc = nullptr)
    {
      if (class_type<T>() != nullptr) {
        return *this;
      }
      class_methods<T>().push_back(PyMethodDef {.ml_name = name, .ml_meth = func, .ml_flags = flags, .ml_doc = doc});
      return *this;
    }

    // Every wrapped type now refuses a second __init__ (see class_init). Kept so a consumer that
    // still asks for it compiles; it changes nothing.
    class_& init_once()
    {
      return *this;
    }

    // Make the type constructible from Python: Type(args...) parses through the arg() syntax
    // (positional + keyword/optional), calls Factory (a free function returning T), and stores
    // the result. Without this, the type is factory-only (DISALLOW_INSTANTIATION).
    template <auto Factory>
    class_& def_init()
    {
      using traits = function_traits<decltype(Factory)>;
      static_assert(std::is_same_v<typename traits::return_type, T>,
                    "def_init's factory must return the wrapped type T");
      static_assert(traits::arity == 0, "a factory with parameters takes one arg() for each");
      if (class_type<T>() != nullptr) {
        return *this;
      }
      kw_spec& spec = kw_spec_for<Factory>();
      if (claim_kw_spec(spec, class_name<T>())) {
        spec.kwlist.push_back(nullptr);
        spec.format += ':';
        spec.format += class_name<T>();
      }
      init_ = class_init<T, Getter, Factory>;
      return *this;
    }

    template <auto Factory, class Spec0, class ... Specs>
    class_& def_init(Spec0    spec0,
                     Specs... specs)
    {
      using traits = function_traits<decltype(Factory)>;
      static_assert(std::is_same_v<typename traits::return_type, T>,
                    "def_init's factory must return the wrapped type T");
      static_assert(1 + sizeof...(Specs) == traits::arity,
                    "the number of arg() specifications must match the factory's parameter count");
      if (class_type<T>() != nullptr) {
        return *this; // inert on a re-import: keep the existing factory's kw_spec untouched
      }
      static_assert(required_before_optional<Spec0, Specs...>(),
                    "a required arg() cannot follow one with a default (an absent one would have no value)");
      kw_spec& spec = kw_spec_for<Factory>();
      if (claim_kw_spec(spec, class_name<T>())) {
        add_arg(spec, spec0);
        (add_arg(spec, specs), ...);
        spec.kwlist.push_back(nullptr);
        spec.format += ':';
        spec.format += class_name<T>();
      }
      init_ = class_init<T, Getter, Factory>;
      return *this;
    }

  private:

    void finish()
    {
      if (finished_) {
        return;
      }
      finished_        = true;
      const char* dot  = std::strrchr(class_name<T>(), '.');
      const char* attr = (dot != nullptr) ? dot + 1 : class_name<T>();
      if (class_type<T>() != nullptr) {
        // Re-import: reuse the existing type — the new module gets it, no rebuild (a rebuild
        // would dangle the first type's table pointers). A failed add sets PyErr; PyInit's
        // PyErr_Occurred guard then propagates it.
        PyModule_AddObjectRef(module_, attr, class_type<T>());
        return;
      }
      // finish runs in the destructor, which must not throw: an allocation failure becomes the import's error.
      try {
        class_methods<T>().push_back(PyMethodDef {.ml_name = nullptr, .ml_meth = nullptr, .ml_flags = 0, .ml_doc = nullptr});
        class_getsets<T>().push_back(PyGetSetDef {.name    = nullptr, .get = nullptr, .set = nullptr, .doc = nullptr, .closure = nullptr});
      }
      catch (...) {
        PyErr_NoMemory();
        return;
      }
      // Up to nine slots: dealloc/methods/getset, optionally tp_repr / tp_richcompare / tp_hash,
      // optionally tp_new+tp_init when constructible, then the terminator.
      PyType_Slot  slots[9] = {};
      std::size_t  n        = 0;
      unsigned int flags    = Py_TPFLAGS_DEFAULT;
      slots[n++] = {.slot = Py_tp_dealloc, .pfunc = reinterpret_cast<void*>(class_dealloc<T>)};
      slots[n++] = {.slot = Py_tp_methods, .pfunc = static_cast<void*>(class_methods<T>().data())};
      slots[n++] = {.slot = Py_tp_getset, .pfunc = static_cast<void*>(class_getsets<T>().data())};
      if (repr_ != nullptr) {
        slots[n++] = {.slot = Py_tp_repr, .pfunc = reinterpret_cast<void*>(repr_)};
      }
      if (richcompare_ != nullptr) {
        slots[n++] = {.slot = Py_tp_richcompare, .pfunc = reinterpret_cast<void*>(richcompare_)};
      }
      if (hash_ != nullptr) {
        slots[n++] = {.slot = Py_tp_hash, .pfunc = reinterpret_cast<void*>(hash_)};
      }
      if (init_ != nullptr) {
        slots[n++] = {.slot = Py_tp_new, .pfunc = reinterpret_cast<void*>(PyType_GenericNew)};
        slots[n++] = {.slot = Py_tp_init, .pfunc = reinterpret_cast<void*>(init_)};
      }
      else {
        flags |= Py_TPFLAGS_DISALLOW_INSTANTIATION; // factory-only: no Python construction
      }
      slots[n] = {.slot = 0, .pfunc = nullptr};
      PyType_Spec spec {class_name<T>(), static_cast<int>(sizeof(wrapper<T>)), 0, flags, slots};
      PyObject  * type = PyType_FromSpec(&spec);
      if (type == nullptr) {
        return; // a Python error is set; PyInit propagates it via the module attribute add
      }
      class_type<T>() = type;
      if (PyModule_AddObjectRef(module_, attr, type) < 0) {
        Py_CLEAR(class_type<T>()); // rollback: drop the type — neither registered nor orphaned
        return;                    // PyErr is set; PyInit returns nullptr
      }
    }

    PyObject*    module_      = nullptr;
    initproc     init_        = nullptr; // set by def_init; null = factory-only
    reprfunc     repr_        = nullptr; // set by def_repr; null = default repr
    richcmpfunc  richcompare_ = nullptr; // set by def_richcompare; null = default identity compare
    hashfunc     hash_        = nullptr; // set by def_hash; null = the identity hash, or unhashable once def_richcompare is set
    bool         finished_    = false;
  };
}  // namespace sciforge::binding

#if defined(__GNUC__)
#pragma GCC visibility pop
#endif

// Bridge a wrapped type T <-> its heap type as a per-argument caster: from_python unwraps a
// borrowed reference (valid for the call), to_python wraps a new copy. Expands to a
// namespace-scoped specialization (a standard explicit specialization must be defined inside
// its template's namespace, not via a global-qualified name — g++ rejects the latter). Write
// it once, at namespace scope, next to the class_<T> registration; no trailing semicolon.
#define SCIFORGE_WRAPPED(T)                                                  \
        namespace sciforge::binding {                                               \
          template <>                                                               \
          struct caster<T> {                                                        \
            static T&        from_python(PyObject * obj)                             \
            {                                                                       \
              return class_unwrap<T>(obj);                                          \
            }                                                                       \
            static PyObject* to_python(T value)                                     \
            {                                                                       \
              return class_wrap<T>(std::move(value));                              \
            }                                                                       \
          };                                                                        \
        }

#endif // SCIFORGE_BINDING_CLASS_HPP
