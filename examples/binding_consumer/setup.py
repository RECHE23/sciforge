import sys
import sysconfig

import sciforge_build
from setuptools import Extension, setup

# abi3 (cp310): one built extension works on CPython 3.10+, but a free-threaded CPython has no
# limited API, and builds for itself. The substrate headers come from the build-time-only
# sciforge-build package (build-system.requires). C++20 is the ecosystem baseline (it lets
# concepts/consteval constrain caster<T> in N3).
_std = ["/std:c++20"] if sys.platform == "win32" else ["-std=c++20"]
_abi3 = not sysconfig.get_config_var("Py_GIL_DISABLED")


def _extension(name):
    return Extension(
        f"bindingdemo.{name}",
        sources=[f"bindingdemo/{name}.cpp"],
        include_dirs=[sciforge_build.get_include()],
        define_macros=[("Py_LIMITED_API", "0x030A0000")] if _abi3 else [],
        py_limited_api=_abi3,
        # No -fvisibility=hidden: the substrate hides its own symbols, which _shared_a and _shared_b show.
        extra_compile_args=_std,
        language="c++",
    )


setup(
    ext_modules=[_extension(name) for name in ("_demo", "_throwing", "_conflict", "_keepgil", "_shared_a", "_shared_b")],
)
