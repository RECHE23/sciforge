#!/usr/bin/env bash
# sync_core_selftest.sh — sync_core.py writes copies that compile and pass its check, and refuses one that differs.
set -u
here=$(cd "$(dirname "$0")/../.." && pwd)
work=$(mktemp -d) && trap 'rm -rf "$work"' EXIT
python=${PYTHON:-python3}
cxx=${CXX:-c++}
fails=0
expect() { # what, wanted exit, command...
  local what=$1 want=$2; shift 2
  "$@" > "$work/log" 2>&1; local got=$?
  [ "$got" -eq "$want" ] || { echo "FAIL: $what (exit $got, wanted $want)"; sed 's/^/    /' "$work/log"; fails=$((fails + 1)); }
}
sync() { "$python" "$here/tools/sync_core.py" "$@"; }

mkdir -p "$work/include"
expect "a library with no copy names its headers" 2 sync demo_lib "$work/include" --check
expect "an absent copy fails the check" 1 sync demo_lib "$work/include" error.hpp --check
expect "the copies are written" 0 sync demo_lib "$work/include" error.hpp floating_point.hpp
expect "the copies pass" 0 sync demo_lib "$work/include" --check
grep -rqi example "$work/include" && { echo "FAIL: a copy still names the example"; fails=$((fails + 1)); }
cat > "$work/use.cpp" <<'CPP'
#include <demo_lib/core/error.hpp>
#include <demo_lib/core/floating_point.hpp>
#include <string>

int main()
{
  int seen {0};
  try { throw demo_lib::argument_error("why"); } catch (const demo_lib::error& e) { seen += std::string(e.what()) == "why" ? 1 : 0; }
  try { throw demo_lib::argument_error("why"); } catch (const std::invalid_argument& e) { seen += std::string(e.what()) == "why" ? 1 : 0; }
  try { throw demo_lib::run_error("why"); } catch (const std::runtime_error&) { ++seen; }
  return seen == 3 ? 0 : 1;
}
CPP
expect "they compile" 0 "$cxx" -std=c++20 -Wall -Wextra -Wpedantic -Wshadow -Wconversion -Wsign-conversion -Werror -I "$work/include" "$work/use.cpp" -o "$work/use"
expect "one handler takes both bases" 0 "$work/use"
expect "-ffast-math is refused" 1 "$cxx" -std=c++20 -ffast-math -I "$work/include" -fsyntax-only "$work/use.cpp"
echo "// changed here" >> "$work/include/demo_lib/core/error.hpp"
expect "a copy that differs fails" 1 sync demo_lib "$work/include" --check
expect "an unknown header is refused" 2 sync demo_lib "$work/include" nothing.hpp
[ "$fails" -eq 0 ] && echo "sync_core selftest: OK"
exit "$((fails > 0))"
