#!/usr/bin/env bash
# Self-test of tools/run-gate.sh and make/quality.mk, in a scratch git repository: every verdict the tiers can
# give, each provoked on purpose — a pass, a red step stopping the rest, a tree edited or committed mid-gate (an
# already modified file edited again included), a gate killed mid-step, a live lock refused, a dead holder's lock
# reclaimed, a lock without a pid refused, `make -n` running nothing, the tiers' step order, and coverage-gate's
# 100 % rule both ways (a missed line that rounds to 100.00 % included).
set -u
# The scratch repositories answer to no one's git configuration: a user's hooks (a commit-msg that refuses author
# t@t) or settings (commit signing) would fail commits the test makes on purpose.
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
here="$(cd "$(dirname "$0")/../.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
cd "$work" || exit 1
git init -q . && git config user.email t@t && git config user.name t
cat > Makefile <<MK
SCIFORGE := $here
QUALITY_COMMIT   := ok-a
QUALITY_PUSH     := ok-b
QUALITY_RELEASE  := ok-c
QUALITY_FIRST    := first
QUALITY_LAST     := last
QUALITY_COVERAGE := fake-coverage
include \$(SCIFORGE)/make/quality.mk
ok-a ok-b ok-c first last:
	@echo "ran \$@" >> order.log
red:
	@echo "ran red" >> order.log; exit 3
edit:
	@echo x >> tracked.txt
slow:
	@echo "ran slow" >> order.log; sleep 2
commit:
	@echo y >> tracked.txt; git add tracked.txt; git commit -q -m mid
fake-coverage:
	@printf 'TOTAL  10  0  100.00%%  5  0  100.00%%  20500  %s  %s  8  0  100.00%%\n' "\$(or \$(MISSED),0)" "\$(LINES)"; exit \$(SUITE)
MK
printf 'order.log\nbuild/\n' > .gitignore
echo base > tracked.txt
git add -A && git commit -q -m init

fails=0
expect() { # expect <description> <wanted exit> <command...>
  local what=$1 want=$2; shift 2
  "$@" > out.log 2>&1; local got=$?
  if [ "$got" -ne "$want" ]; then echo "FAIL: $what (exit $got, wanted $want)"; sed 's/^/    /' out.log; fails=$((fails + 1)); fi
}
gate() { bash "$here/tools/run-gate.sh" "$@"; }

expect "every step green passes" 0 gate t build make ok-a ok-b
grep -q "check-t: PASS" out.log || { echo "FAIL: no PASS line"; fails=$((fails + 1)); }
rm -f order.log
expect "a red step fails the tier" 1 gate t build make ok-a red ok-b
[ "$(cat order.log)" = "$(printf 'ran ok-a\nran red')" ] || { echo "FAIL: steps after the red one ran"; fails=$((fails + 1)); }
expect "an edit mid-gate voids it" 1 gate t build make ok-a edit
grep -q "TREE CHANGED" out.log || { echo "FAIL: edit not reported"; fails=$((fails + 1)); }
git checkout -q -- tracked.txt
expect "a commit mid-gate voids it" 1 gate t build make commit
grep -q "TREE CHANGED" out.log || { echo "FAIL: commit not reported"; fails=$((fails + 1)); }
echo before >> tracked.txt
expect "an already modified file edited again mid-gate voids it" 1 gate t build make ok-a edit
grep -q "TREE CHANGED" out.log || { echo "FAIL: a second edit to a modified file not reported"; fails=$((fails + 1)); }
git checkout -q -- tracked.txt

# TERM mid-step: the tier ends (143) once the step returns, runs no later step, and leaves no lock.
rm -f order.log
bash "$here/tools/run-gate.sh" t build make slow ok-a > out.log 2>&1 & # not gate(): $! must be the tier itself
killed=$!
for _ in $(seq 50); do grep -q "ran slow" order.log 2>/dev/null && break; sleep 0.1; done
kill -TERM "$killed"
wait "$killed"
got=$?
[ "$got" -eq 143 ] || { echo "FAIL: a gate killed mid-step exited $got, wanted 143"; sed 's/^/    /' out.log; fails=$((fails + 1)); }
grep -q "ran ok-a" order.log && { echo "FAIL: a step ran after TERM"; fails=$((fails + 1)); }
grep -q "PASS" out.log && { echo "FAIL: a killed gate printed PASS"; fails=$((fails + 1)); }
[ ! -e build/.gate.lock ] || { echo "FAIL: a killed gate left its lock"; fails=$((fails + 1)); }

# make -n (-q, -t) runs a recipe holding $(MAKE) anyway: the tier must run nothing, and never print PASS.
for flag in -n -q -t -ns; do
  rm -f order.log
  want=0; [ "$flag" = -q ] && want=1 # make -q answers "not up to date" itself: 1 from make 3.81, 0 from make 4
  make --no-print-directory "$flag" check-commit > out.log 2>&1; got=$?
  [ "$got" -eq 0 ] || [ "$got" -eq "$want" ] || { echo "FAIL: make $flag check-commit exited $got"; sed 's/^/    /' out.log; fails=$((fails + 1)); }
  [ ! -e order.log ] || { echo "FAIL: make $flag check-commit ran a step"; fails=$((fails + 1)); }
  grep -q "PASS" out.log && { echo "FAIL: make $flag check-commit printed PASS"; fails=$((fails + 1)); }
done
if [ "$fails" -gt 0 ]; then # what this make hands a recipe holding $(MAKE), to fix the guard by
  printf 'probe:\n\t@echo "    $(MAKE_VERSION): environment [$$MAKEFLAGS], variable [$(MAKEFLAGS)], MFLAGS [$(MFLAGS)]"; : $(MAKE)\n' > probe.mk
  for flag in -n -q -t; do make --no-print-directory -f probe.mk "$flag" probe; done
  rm -f probe.mk probe
fi
rm -f order.log
expect "a variable whose value holds n, q and t still runs the tier" 0 make --no-print-directory check-commit FOO=nqt
grep -q "check-commit: PASS" out.log || { echo "FAIL: FOO=nqt mistaken for make -n"; fails=$((fails + 1)); }
# MAKEFLAGS as GNU make 3.81 (macOS's) writes it, the letter flags after a dash, and as make 4 does, bare.
for flags in "-n" " --no-print-directory -n" " --no-print-directory -ns" "-wq" "nw" "t -- FOO=x" "ns -I/tmp -Otarget -- X=1" \
             " --no-print-directory -nj" "qj" "tj -B" "nkj" "nI /tmp" "nl 3 - --jobserver-fds=3,4 -j"; do
  rm -f order.log
  expect "MAKEFLAGS '$flags' runs nothing" 0 env MAKEFLAGS="$flags" bash "$here/tools/run-gate.sh" t build make ok-a
  [ ! -e order.log ] || { echo "FAIL: MAKEFLAGS '$flags' ran a step"; fails=$((fails + 1)); }
  grep -q "PASS" out.log && { echo "FAIL: MAKEFLAGS '$flags' printed PASS"; fails=$((fails + 1)); }
done
still=("-w" "--no-print-directory" " -- FOO=nqt" " -j4" " --no-print-directory -I /nqt" "-- X=-n" "-j" "kj")
# Only make 4 writes -Otarget; make 3.81, which has no -O, would read it as a cluster holding -t in the steps' makes.
make --version 2>/dev/null | head -n 1 | grep -q 'Make [4-9]' && still+=("s -I/tmp -Otarget -- X=1" "s -Otarget -I/nqt")
for flags in "${still[@]}"; do
  expect "MAKEFLAGS '$flags' still runs the tier" 0 env MAKEFLAGS="$flags" bash "$here/tools/run-gate.sh" t build make ok-a
  grep -q "check-t: PASS" out.log || { echo "FAIL: MAKEFLAGS '$flags' mistaken for make -n"; fails=$((fails + 1)); }
done

mkdir -p build/.gate.lock
sleep 30 &
live=$!
echo $live > build/.gate.lock/pid
expect "a live holder's lock is refused" 1 gate t build make ok-a
grep -q "REFUSING" out.log || { echo "FAIL: live lock not refused"; fails=$((fails + 1)); }
kill $live 2>/dev/null; wait $live 2>/dev/null
expect "a dead holder's lock is reclaimed" 0 gate t build make ok-a
grep -q "reclaiming" out.log || { echo "FAIL: dead lock not reclaimed"; fails=$((fails + 1)); }
mkdir -p build/.gate.lock
expect "a lock without a pid is refused" 1 gate t build make ok-a
rm -rf build/.gate.lock
expect "a usage error" 2 gate t build make

rm -f order.log
expect "check-release runs every tier in order" 0 make --no-print-directory check-release
[ "$(cat order.log)" = "$(printf 'ran first\nran ok-a\nran ok-b\nran ok-c\nran last')" ] || { echo "FAIL: tier order"; cat order.log; fails=$((fails + 1)); }
rm -f order.log
expect "check-push runs commit then push steps" 0 make --no-print-directory check-push
[ "$(cat order.log)" = "$(printf 'ran first\nran ok-a\nran ok-b\nran last')" ] || { echo "FAIL: push order"; fails=$((fails + 1)); }
rm -f order.log
expect "check-commit runs first, commit, last" 0 make --no-print-directory check-commit
[ "$(cat order.log)" = "$(printf 'ran first\nran ok-a\nran last')" ] || { echo "FAIL: commit order"; fails=$((fails + 1)); }
expect "coverage-gate passes at 100 %" 0 make --no-print-directory coverage-gate LINES=100.00% SUITE=0
expect "coverage-gate fails when the suite fails at 100 % (make: 2)" 2 make --no-print-directory coverage-gate LINES=100.00% SUITE=1
expect "coverage-gate fails below 100 % (make: 2)" 2 make --no-print-directory coverage-gate LINES=99.98% SUITE=0
expect "coverage-gate fails on a missed line that rounds to 100.00 % (make: 2)" 2 make --no-print-directory coverage-gate LINES=100.00% MISSED=1 SUITE=0
expect "coverage-gate fails without a TOTAL line (make: 2)" 2 make --no-print-directory coverage-gate QUALITY_COVERAGE=ok-a SUITE=0

if [ "$fails" -ne 0 ]; then echo "run-gate selftest: $fails FAILED"; exit 1; fi
echo "run-gate selftest: OK"
