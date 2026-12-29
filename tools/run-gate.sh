#!/usr/bin/env bash
# run-gate.sh — one verification tier of a SciForge project: its make steps in order, fail-fast, timed.
#
#   run-gate.sh <tier> <build-dir> <make> <step>...
#
# Each <step> is a make target of the calling project (a target, not a command line: a step that needs
# arguments is a target of its own, so that `make <step>` reproduces it alone). The steps run in order and
# the first red one stops the tier; a summary gives each step's time.
#
# Two gates in one tree share its build directory and contend for the machine, and a timing step then reads
# red for a reason the code has nothing to do with. So a tier takes <build-dir>/.gate.lock first and refuses
# while another live gate holds it; a lock whose holder is gone (killed, so its trap never ran) is reclaimed.
#
# A gate whose tree moved under it has judged nothing: early steps read one tree, late steps another. The
# tier records HEAD and `git status --porcelain` before its first step and compares them after its last; a
# difference voids the verdict (exit 1), whatever the steps said. HEAD belongs in the record because the
# likeliest change during a long gate is a commit, which leaves the porcelain as clean as it found it; so does the
# hash of `git diff HEAD`, because a gate usually runs on a tree already modified, whose porcelain line (` M f`)
# a second edit leaves the same. Untracked files are not hashed: a gate whose log goes into the tree would void
# itself.
#
# A signal ends the tier (INT 130, TERM 143, HUP 129) and frees its lock: a tier that went on would run its
# remaining steps unlocked and could print PASS.
#
# GNU make runs a recipe line holding $(MAKE) even under -n, -q or -t, and the steps' own makes then only print:
# such a tier would pass having run nothing. Under those flags it says so and runs nothing (exit 0).
#
# Exit status: 0 when every step passed on a still tree, 1 otherwise; 2 for a usage error.
set -u

make_flags=${MAKEFLAGS:-}
# The letter flags hide in MAKEFLAGS before any "--" (the variables follow it): GNU make 4 writes them bare, first
# ("ns -I/tmp -- X=1"); macOS's 3.81 writes them as a dashed word, after the long options (" --no-print-directory -n").
# A word counts when it holds only the letters of flags without their argument: not -Otarget, -I/tmp or -j4. 3.81 puts
# -j in that word, and last there an -I or -l whose argument is the next one ("nj", "nI /tmp", "nl 2").
read -r -a make_words <<< "$make_flags"
for index in "${!make_words[@]}"; do
  word=${make_words[$index]}
  case "$word" in
    --) break ;;
    --*) continue ;;
    -*) letters=${word#-} ;;
    *) [ "$index" -eq 0 ] || continue; letters=$word ;;
  esac
  letters=${letters%[Il]}
  case "$letters" in
    "" | *[!bBdeijkLnpqrRsStvw]*) ;;
    *[nqt]*) echo "run-gate: make -n/-q/-t runs nothing (MAKEFLAGS '$make_flags'): no gate ran."; exit 0 ;;
  esac
done

if [ "$#" -lt 4 ]; then
  echo "usage: run-gate.sh <tier> <build-dir> <make> <step>..." >&2
  exit 2
fi
tier=$1
build=$2
make_cmd=$3
shift 3

mkdir -p "$build" || exit 2
lock="$build/.gate.lock"
if ! mkdir "$lock" 2>/dev/null; then
  holder="$(cat "$lock/pid" 2>/dev/null || true)"
  if [ -n "$holder" ] && ! kill -0 "$holder" 2>/dev/null; then
    echo "check-$tier: reclaiming $lock -- its holder (pid $holder) is gone."
    rm -rf "$lock"
    mkdir "$lock" || exit 1
  else
    echo "check-$tier: REFUSING -- another gate holds $lock (pid ${holder:-unrecorded}). Wait for it:"
    echo "  two gates in one tree share its build and contend for the machine. A lock with no pid is not"
    echo "  reclaimed (an absent pid is no proof its holder is gone): remove it by hand once you know."
    exit 1
  fi
fi
echo $$ > "$lock/pid"
trap 'rm -rf "$lock" 2>/dev/null || true' EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

snapshot() {
  git rev-parse HEAD 2>/dev/null
  git status --porcelain 2>/dev/null
  git diff HEAD --binary 2>/dev/null | git hash-object --stdin 2>/dev/null
}
before="$(snapshot)"

summary=()
total_start=$SECONDS
status=0
for step in "$@"; do
  echo "── check-$tier: $step"
  start=$SECONDS
  if $make_cmd --no-print-directory "$step"; then
    summary+=("$(printf '  %-28s %5ds' "$step" $((SECONDS - start)))")
  else
    summary+=("$(printf '  %-28s %5ds  FAILED' "$step" $((SECONDS - start)))")
    status=1
    break
  fi
done

echo ""
echo "check-$tier: $((SECONDS - total_start))s"
printf '%s\n' "${summary[@]}"
if [ "$(snapshot)" != "$before" ]; then
  echo ""
  echo "check-$tier: THE TREE CHANGED WHILE THIS GATE RAN -- the verdict above is void. Re-run on a still tree."
  exit 1
fi
if [ "$status" -ne 0 ]; then
  echo "check-$tier: FAILED"
  exit 1
fi
echo "check-$tier: PASS"
