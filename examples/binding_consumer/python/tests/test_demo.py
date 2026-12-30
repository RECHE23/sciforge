import ctypes
import os
import subprocess
import sys
import sysconfig
import unittest

import bindingdemo


def _expected(n):
    return sum(i % 7 for i in range(n))


# --------------------------------------------------------------------------- N1
class SetCppErrorTest(unittest.TestCase):
    def test_runtime_error_maps_to_module_error(self):
        with self.assertRaises(bindingdemo.error) as cm:
            bindingdemo.raise_runtime()
        self.assertIn("boom from C++", str(cm.exception))

    def test_bad_alloc_maps_to_memoryerror(self):
        with self.assertRaises(MemoryError):
            bindingdemo.raise_bad_alloc()

    def test_message_not_utf8_keeps_the_error(self):
        with self.assertRaises(bindingdemo.error) as cm:
            bindingdemo.latin1_boom()
        self.assertEqual(str(cm.exception), "caf\\xe9")
        with self.assertRaises(TypeError) as cm:
            bindingdemo.latin1_cast()
        self.assertEqual(str(cm.exception), "caf\\xe9")

    def test_unknown_maps_to_internal_error(self):
        with self.assertRaises(bindingdemo.error) as cm:
            bindingdemo.raise_unknown()
        self.assertIn("internal error", str(cm.exception))


class GilTest(unittest.TestCase):
    def test_below_threshold_keeps_gil(self):
        self.assertEqual(bindingdemo.compute(10), _expected(10))

    def test_above_threshold_releases_gil(self):
        self.assertEqual(bindingdemo.compute(5000), _expected(5000))

    def test_gil_restored_on_throw(self):
        with self.assertRaises(bindingdemo.error):
            bindingdemo.release_then_throw()
        # The interpreter must still be usable (the RAII restored the GIL on the throw).
        self.assertEqual(bindingdemo.compute(3), _expected(3))


# --------------------------------------------------------------------------- N2
class CasterTest(unittest.TestCase):
    def test_int_and_bool(self):
        self.assertIs(bindingdemo.is_even(4), True)
        self.assertIs(bindingdemo.is_even(3), False)

    def test_double_and_int(self):
        self.assertEqual(bindingdemo.scale(2.5, 3), 7.5)

    def test_str(self):
        self.assertEqual(bindingdemo.echo("hi"), "hi")

    def test_string_view_roundtrip(self):  # A10: str -> view -> str in one call
        self.assertEqual(bindingdemo.sv_echo("hello"), "hello")

    def test_bytes_only(self):
        self.assertEqual(bindingdemo.blen(b"abc"), 3)
        with self.assertRaises(TypeError):  # A2: str is not bytes
            bindingdemo.blen("abc")

    def test_vector_to_list(self):
        self.assertEqual(bindingdemo.upto(3), [0, 1, 2])

    def test_void_returns_none(self):
        self.assertIsNone(bindingdemo.noop())

    def test_throw_maps_to_module_error(self):  # the N1 bridge fires through the dispatch
        with self.assertRaises(bindingdemo.error) as cm:
            bindingdemo.boom()
        self.assertIn("boom via dispatch", str(cm.exception))


class _Index:
    def __init__(self, value):
        self.value = value

    def __index__(self):
        if isinstance(self.value, BaseException):
            raise self.value
        return self.value


class _Float:
    def __float__(self):
        raise KeyboardInterrupt


class NumberCasterTest(unittest.TestCase):
    def test_index_is_an_int(self):  # numpy.int64 and the like
        self.assertIs(bindingdemo.is_even(_Index(4)), True)
        self.assertEqual(bindingdemo.scale(2.5, _Index(3)), 7.5)

    def test_index_that_raises_keeps_its_error(self):
        with self.assertRaises(ValueError):
            bindingdemo.is_even(_Index(ValueError("no index")))

    def test_float_is_no_int(self):
        with self.assertRaises(TypeError):
            bindingdemo.is_even(4.0)

    def test_int_too_large_for_a_float_is_overflow(self):
        with self.assertRaises(OverflowError):
            bindingdemo.scale(10**400, 1)

    def test_float_interrupted_keeps_the_interrupt(self):
        with self.assertRaises(KeyboardInterrupt):
            bindingdemo.scale(_Float(), 1)

    def test_str_is_no_float(self):
        with self.assertRaises(TypeError):
            bindingdemo.scale("2.5", 1)


class DispatchErrorTest(unittest.TestCase):
    def test_wrong_type_is_typeerror(self):
        with self.assertRaises(TypeError):
            bindingdemo.is_even("not an int")

    def test_wrong_arity_is_typeerror(self):
        with self.assertRaises(TypeError):
            bindingdemo.is_even()          # too few
        with self.assertRaises(TypeError):
            bindingdemo.is_even(1, 2)      # too many


class PassThroughTest(unittest.TestCase):
    def test_identity_and_refcount(self):  # A4: borrowed in / new ref out, no leak
        obj = object()
        before = sys.getrefcount(obj)
        result = bindingdemo.identity(obj)
        self.assertIs(result, obj)
        del result
        self.assertEqual(sys.getrefcount(obj), before)


    def test_a_returned_new_reference_is_not_leaked(self):
        import gc
        import tracemalloc
        gc.collect()
        tracemalloc.start()
        for _ in range(200):
            bindingdemo.fresh_list()
        before = tracemalloc.get_traced_memory()[0]
        for _ in range(5000):
            bindingdemo.fresh_list()
        grown = tracemalloc.get_traced_memory()[0] - before
        tracemalloc.stop()
        self.assertLess(grown, 20000)  # a list leaked per call comes to ~300 kB over 5000

    def test_a_null_return_keeps_the_error_set(self):
        with self.assertRaises(ValueError) as caught:
            bindingdemo.value_error()
        self.assertIn("set by the function", str(caught.exception))


class CapsuleTest(unittest.TestCase):
    def test_capsule_caster_roundtrip(self):
        capsule = bindingdemo.make_handle(7)
        self.assertEqual(bindingdemo.handle_value(capsule), 7)

    def test_wrong_capsule_is_typeerror(self):
        with self.assertRaises(TypeError):  # not a capsule -> cast_error -> TypeError
            bindingdemo.handle_value(object())


# --------------------------------------------------------------------------- N3a
class ArgSyntaxTest(unittest.TestCase):
    def test_scalar_default(self):
        self.assertIs(bindingdemo.greater(5), True)         # n defaults to 0
        self.assertIs(bindingdemo.greater(5, 10), False)    # positional
        self.assertIs(bindingdemo.greater(5, n=10), False)  # keyword

    def test_str_default(self):
        self.assertEqual(bindingdemo.suffixed("hi"), "hi!")            # default '!'
        self.assertEqual(bindingdemo.suffixed("hi", "?"), "hi?")       # positional
        self.assertEqual(bindingdemo.suffixed("hi", suffix="?"), "hi?")  # keyword

    def test_none_sentinel(self):
        obj = object()
        self.assertIs(bindingdemo.defaulted_to_none(obj), True)            # extra defaults to None
        self.assertIs(bindingdemo.defaulted_to_none(obj, 5), False)        # positional
        self.assertIs(bindingdemo.defaulted_to_none(obj, extra=5), False)  # keyword

    def test_missing_required_is_typeerror(self):
        with self.assertRaises(TypeError):
            bindingdemo.greater()

    def test_unknown_keyword_is_typeerror(self):
        with self.assertRaises(TypeError):
            bindingdemo.greater(5, nope=1)

    def test_too_many_positional_is_typeerror(self):
        with self.assertRaises(TypeError):
            bindingdemo.greater(1, 2, 3)


# ------------------------------------------------------------------ optional (Part A)
class OptionalArgTest(unittest.TestCase):
    def test_present_str_positional(self):
        self.assertEqual(bindingdemo.maybe_len("abc", "wxyz"), 4)   # opt present -> len(opt)

    def test_present_str_keyword(self):
        self.assertEqual(bindingdemo.maybe_len("abc", opt="wxyz"), 4)

    def test_absent_is_nullopt(self):
        self.assertEqual(bindingdemo.maybe_len("abc"), 3)           # opt absent -> nullopt -> len(s)

    def test_explicit_none_positional_is_nullopt(self):
        self.assertEqual(bindingdemo.maybe_len("abc", None), 3)

    def test_explicit_none_keyword_is_nullopt(self):
        self.assertEqual(bindingdemo.maybe_len("abc", opt=None), 3)

    def test_wrong_type_is_typeerror(self):
        with self.assertRaises(TypeError):  # opt is neither str nor None -> caster<str> trips
            bindingdemo.maybe_len("abc", 5)


# ------------------------------------------------------------------ tuple caster (S2)
class TupleCasterTest(unittest.TestCase):
    def test_heterogeneous_2_tuple(self):
        result = bindingdemo.classify(4)
        self.assertIsInstance(result, tuple)
        self.assertEqual(result, (4, "even"))
        self.assertIsInstance(result[0], int)
        self.assertIsInstance(result[1], str)

    def test_odd(self):
        self.assertEqual(bindingdemo.classify(3), (3, "odd"))

    def test_3_tuple(self):                          # the svd arity
        result = bindingdemo.triple(10)
        self.assertIsInstance(result, tuple)
        self.assertEqual(result, (10, 11, 12))


# ------------------------------------------------------------------ class_ (N3b)
class WidgetTest(unittest.TestCase):
    def test_make_returns_wrapped_type(self):       # wrap (to_python)
        w = bindingdemo.make_widget(3, 4)
        self.assertIsInstance(w, bindingdemo.Widget)

    def test_method_self_unwrap(self):              # method dispatch (self -> T&)
        self.assertEqual(bindingdemo.make_widget(3, 4).area(), 12)

    def test_property_ro(self):                     # def_prop_ro
        self.assertEqual(bindingdemo.make_widget(3, 4).width, 3)

    def test_computed_pyobject_property(self):      # def_prop_ro returning PyObject* (a tuple)
        dims = bindingdemo.make_widget(3, 4).dims
        self.assertIsInstance(dims, tuple)          # a real tuple, built by the getter
        self.assertEqual(dims, (3, 4))
        self.assertEqual(bindingdemo.make_widget(3, 4).dims, (3, 4))  # repeatable (passthrough, no over-ref)

    def test_property_is_read_only(self):
        w = bindingdemo.make_widget(3, 4)
        with self.assertRaises(AttributeError):
            w.width = 9

    def test_raw_method(self):                      # the .raw escape hatch
        self.assertEqual(bindingdemo.make_widget(3, 4).describe(), "Widget(3, 4)")

    def test_def_repr(self):                        # def_repr wires tp_repr
        self.assertEqual(repr(bindingdemo.make_widget(3, 4)), "Widget(3, 4)")

    def test_def_richcompare_equality(self):        # def_richcompare wires tp_richcompare (__eq__/__ne__)
        a, b, c = bindingdemo.make_widget(3, 4), bindingdemo.make_widget(3, 4), bindingdemo.make_widget(5, 6)
        self.assertTrue(a == a)                     # reflexive
        self.assertTrue(a == b and b == a)          # symmetric, by value
        self.assertTrue(a != c)
        self.assertFalse(a == c)

    def test_richcompare_foreign_type_is_notimplemented(self):
        # A comparison against a non-Widget returns NotImplemented -> Python yields False (not TypeError).
        w = bindingdemo.make_widget(3, 4)
        self.assertFalse(w == 42)
        self.assertFalse(w == "Widget(3, 4)")
        self.assertTrue(w != object())
        self.assertNotEqual(w, None)

    def test_def_hash_consistency_and_containers(self):  # def_hash wires tp_hash; equal -> equal hash
        a, b, c = bindingdemo.make_widget(3, 4), bindingdemo.make_widget(3, 4), bindingdemo.make_widget(5, 6)
        self.assertEqual(hash(a), hash(b))          # a == b  =>  hash(a) == hash(b)
        self.assertIn(a, {b})                       # usable as a set/dict key by value
        self.assertEqual(len({a, b, c}), 2)         # a and b collapse; c is distinct
        self.assertEqual({a: "x"}[b], "x")          # dict lookup by an equal-but-distinct instance

    def test_module_fn_unwraps_arg(self):           # unwrap (from_python) on an arg
        self.assertEqual(bindingdemo.widget_perimeter(bindingdemo.make_widget(3, 4)), 14)

    def test_wrong_type_to_module_fn_is_typeerror(self):
        with self.assertRaises(TypeError):
            bindingdemo.widget_perimeter("not a widget")

    def test_direct_instantiation_disallowed(self):
        with self.assertRaises(TypeError):
            bindingdemo.Widget()

    def test_a_stand_in_that_claims_the_class_is_refused(self):  # __class__ lies; the real type does not
        from unittest import mock
        stand_in = mock.MagicMock(spec=bindingdemo.Widget)
        self.assertIsInstance(stand_in, bindingdemo.Widget)
        with self.assertRaises(TypeError):
            bindingdemo.widget_perimeter(stand_in)


    def test_double_register_is_inert_and_safe(self):  # B1: re-register guard
        # The module registers Widget twice; the second registration must be inert (no new
        # method) and must not realloc/dangle the live table — so the type still works.
        w = bindingdemo.make_widget(3, 4)
        self.assertEqual(w.area(), 12)              # first type intact (no dangling tp_methods)
        self.assertEqual(w.width, 3)
        self.assertFalse(hasattr(w, "area_again"))  # the second .def was a no-op


# ------------------------------------------------------------------ def_init (S3a)
class DefInitTest(unittest.TestCase):
    def test_required_only_defaults(self):          # Vec(x) -> scale=None->1, label="v"
        v = bindingdemo.Vec(3)
        self.assertIsInstance(v, bindingdemo.Vec)
        self.assertEqual(v.total(), 3)
        self.assertEqual(v.label, "v")

    def test_no_argument(self):                      # Empty() from def_init<&make_empty>()
        self.assertEqual(bindingdemo.Empty().n(), 7)
        with self.assertRaises(TypeError):
            bindingdemo.Empty(1)
        with self.assertRaises(TypeError):
            bindingdemo.Empty(n=1)

    def test_hash_of_an_uninitialised_instance(self):  # __new__ without __init__: a TypeError, not the module's error
        self.assertEqual(hash(bindingdemo.Empty()), 7)
        with self.assertRaises(TypeError):
            hash(bindingdemo.Empty.__new__(bindingdemo.Empty))

    def test_positional(self):                       # Vec(x, scale)
        self.assertEqual(bindingdemo.Vec(3, 5).total(), 15)

    def test_keyword(self):                          # Vec(x, scale=, label=)
        v = bindingdemo.Vec(3, scale=5, label="hi")
        self.assertEqual(v.total(), 15)
        self.assertEqual(v.label, "hi")

    def test_keyword_skips_optional(self):           # label given, scale omitted -> None->1
        self.assertEqual(bindingdemo.Vec(4, label="z").total(), 4)

    def test_explicit_none_scale(self):              # scale=None -> optional caster -> 1
        self.assertEqual(bindingdemo.Vec(7, scale=None).total(), 7)

    def test_missing_required_is_typeerror(self):
        with self.assertRaises(TypeError):
            bindingdemo.Vec()

    def test_reinit_is_refused(self):                # a method may still hold the first value
        v = bindingdemo.Vec(3, 5)
        with self.assertRaises(TypeError) as caught:
            v.__init__(2, 4)
        self.assertIn("cannot be re-initialized", str(caught.exception))
        self.assertEqual(v.total(), 15)

    def test_reinit_is_refused_when_init_once(self):  # a viewed type keeps its first value
        v = bindingdemo.FixedVec(3)
        with self.assertRaises(TypeError) as caught:
            v.__init__(4)
        self.assertIn("cannot be re-initialized", str(caught.exception))
        self.assertEqual(v.x(), 3)


class UnsignedTest(unittest.TestCase):
    def test_unsigned_64_bit_round_trips(self):
        for n in (0, 5, 2**63, 2**64 - 1):
            self.assertEqual(bindingdemo.echo_u64(n), n)
        self.assertEqual(bindingdemo.u64_max(), 2**64 - 1)

    def test_unsigned_64_bit_out_of_range_is_refused(self):
        for n in (-1, 2**64):
            with self.assertRaises(TypeError):
                bindingdemo.echo_u64(n)


class PythonErrorTest(unittest.TestCase):
    """A conversion that fails inside Python keeps Python's own error, and a container built halfway is
    released, not leaked."""

    def test_a_str_out_that_is_not_utf8_raises_its_decode_error(self):
        with self.assertRaises(UnicodeDecodeError):
            bindingdemo.nested_bad()
        with self.assertRaises(UnicodeDecodeError):
            bindingdemo.tuple_bad()

    def test_a_container_built_halfway_is_released(self):
        import gc
        import tracemalloc
        for call in (bindingdemo.nested_bad, bindingdemo.tuple_bad):
            gc.collect()
            tracemalloc.start()
            for _ in range(200):
                try:
                    call()
                except UnicodeDecodeError:
                    pass
            gc.collect()
            before = tracemalloc.get_traced_memory()[0]
            for _ in range(2000):
                try:
                    call()
                except UnicodeDecodeError:
                    pass
            gc.collect()
            grown = tracemalloc.get_traced_memory()[0] - before
            tracemalloc.stop()
            self.assertLess(grown, 20000, call.__name__)  # a list leaked per call comes to ~200 kB over 2000

    def test_a_lone_surrogate_in_raises_its_encode_error(self):
        with self.assertRaises(UnicodeEncodeError):
            bindingdemo.echo("a\ud800b")

    def test_a_raising_bool_keeps_its_own_error(self):
        class Boom(Exception):
            pass

        class Truthy:
            def __bool__(self):
                raise Boom()

        with self.assertRaises(Boom):
            bindingdemo.negate(Truthy())
        self.assertFalse(bindingdemo.negate(True))


class KeywordSpecTest(unittest.TestCase):
    def test_a_missing_argument_names_the_function(self):
        with self.assertRaises(TypeError) as caught:
            bindingdemo.greater()
        self.assertIn("greater", str(caught.exception))

    def test_an_unsigned_default_above_the_signed_range_keeps_its_value(self):
        self.assertEqual(bindingdemo.up_to(), 2 ** (8 * ctypes.sizeof(ctypes.c_size_t)) - 1)
        self.assertEqual(bindingdemo.up_to(3), 3)

    def test_an_exception_during_registration_fails_the_import(self):
        with self.assertRaises(Exception) as caught:
            import bindingdemo._throwing  # noqa: F401
        self.assertIn("registration failed", str(caught.exception))

    def test_a_function_registered_twice_with_keywords_fails_the_import(self):
        with self.assertRaises(SystemError) as caught:
            import bindingdemo._conflict  # noqa: F401
        self.assertIn("add2", str(caught.exception))



class SharedTypeTest(unittest.TestCase):
    """Two modules that wrap one C++ type each hold their own heap type for it."""

    def test_each_module_its_type(self):
        import bindingdemo._shared_a as a
        import bindingdemo._shared_b as b
        self.assertEqual(a.SharedA().n(), 1)
        self.assertEqual(b.SharedB().n(), 1)
        self.assertIsNot(a.SharedA, b.SharedB)


class FreeThreadingTest(unittest.TestCase):
    """On a free-threaded CPython, a SCIFORGE_MODULE runs without the GIL, and one that defines
    SCIFORGE_BINDING_KEEP_GIL keeps it. Each import runs in its own interpreter: the GIL, once back, stays."""

    def gil_after_import(self, module):
        code = f"import sys, {module}; print(sys._is_gil_enabled())"
        env = {k: v for k, v in os.environ.items() if k != "PYTHON_GIL"}
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, check=True)
        return done.stdout.strip()

    def test_the_gil_as_each_module_says(self):
        free = bool(sysconfig.get_config_var("Py_GIL_DISABLED"))
        if os.environ.get("SCIFORGE_EXPECT_FREE_THREADED") == "1":
            self.assertTrue(free, "this leg is meant to run on a free-threaded CPython")
        if not free:
            self.skipTest("a CPython with the GIL")
        self.assertEqual(self.gil_after_import("bindingdemo._demo"), "False")
        self.assertEqual(self.gil_after_import("bindingdemo._keepgil"), "True")


if __name__ == "__main__":
    unittest.main()
