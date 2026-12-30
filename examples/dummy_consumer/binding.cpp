// Proves that an external project builds a binding from sciforge::binding alone: the target gives the include
// path and the C++ standard its headers need.
#include <sciforge/binding/convert.hpp>
#include <sciforge/binding/dispatch.hpp>
#include <sciforge/binding/error.hpp>
#include <sciforge/binding/module.hpp>

namespace {
  long long twice(long long n)
  {
    return 2 * n;
  }
} // namespace

SCIFORGE_MODULE(dummy_binding, "dummy_binding.error", m)
{
  m.def<&twice>("twice", "n -> 2n");
}
