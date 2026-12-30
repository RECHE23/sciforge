// A module whose state is not safe without the GIL: it says so, and a free-threaded CPython keeps the GIL for it.
#define SCIFORGE_BINDING_KEEP_GIL

#include <sciforge/binding/convert.hpp>
#include <sciforge/binding/dispatch.hpp>
#include <sciforge/binding/error.hpp>
#include <sciforge/binding/module.hpp>

namespace {
  long long one()
  {
    return 1;
  }
} // namespace

SCIFORGE_MODULE(_keepgil, "bindingdemo.keepgil_error", m)
{
  m.def<&one>("one", "one() -> 1");
}
