// One of two modules wrapping bindingdemo_fixture::shared (shared.hpp): its type is its own.
#include <sciforge/binding/class.hpp>
#include <sciforge/binding/convert.hpp>
#include <sciforge/binding/dispatch.hpp>
#include <sciforge/binding/error.hpp>
#include <sciforge/binding/module.hpp>

#include "shared.hpp"

SCIFORGE_WRAPPED(bindingdemo_fixture::shared)

SCIFORGE_MODULE(_shared_a, "bindingdemo.shared_a_error", m)
{
  m.type<bindingdemo_fixture::shared>("bindingdemo.SharedA")
  .def_init<&bindingdemo_fixture::make_shared>()
  .def<&bindingdemo_fixture::shared_n>("n", "n");
}
