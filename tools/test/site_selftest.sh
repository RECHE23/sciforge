#!/usr/bin/env bash
# site_selftest.sh — site/'s extension builds a whole site, in one signal and in several colours, and refuses a table that is not there.
# SPHINXBUILD names the sphinx-build of the toolchain in site/requirements.txt (make site-selftest installs it).
set -u
here=$(cd "$(dirname "$0")/../.." && pwd)
work=$(mktemp -d) && trap 'rm -rf "$work"' EXIT
sphinx=${SPHINXBUILD:-sphinx-build}
case $sphinx in */*) sphinx=$(cd "$(dirname "$sphinx")" 2>/dev/null && pwd)/$(basename "$sphinx") ;; esac
command -v "$sphinx" > /dev/null || { echo "site selftest: no $sphinx (make site-selftest installs it)"; exit 1; }
fails=0
fail() { echo "FAIL: $1"; fails=$((fails + 1)); }
has() { grep -qF -- "$3" "$work/$1/$2" || fail "$1: $2 lacks $3"; }
lacks() { ! grep -qF -- "$3" "$work/$1/$2" || fail "$1: $2 holds $3"; }

# The fixture in a copy, beside site/ as a project is: the build writes nothing in the tree.
mkdir -p "$work/tree/examples" && cp -R "$here/site" "$work/tree/" && cp -R "$here/examples/site_consumer" "$work/tree/examples/"
source=$work/tree/examples/site_consumer
build() { # name, SITE_PALETTE
  SITE_PALETTE=$2 "$sphinx" -q -W --keep-going -b html -d "$work/$1.trees" "$source/docs/site" "$work/$1" > "$work/$1.log" 2>&1
}
for name in signal palette; do
  build "$name" "$([ "$name" = palette ] && echo 1 || echo 0)" || { fail "$name: the build"; sed 's/^/    /' "$work/$name.log"; continue; }
  for part in 'Example<span>AL</span>' 'href="getting-started.html">Get started' 'id="tab-2"' 'v2026.1.0' 'pypi.org/project/example-al/' 'width:33.3%' 'aria-label="What it prints">one' \
              "the foot's last words" 'data-one="the other, 1×"'; do has "$name" index.html "$part"; done
  has "$name" guide/index.html '0.75×'
  has "$name" guide/index.html 'class="family"'
  has "$name" guide/index.html 'class="state state-pending">unknown'
  has "$name" contents.html 'url=index.html'
done
if [ "$fails" -eq 0 ]; then
  # A site that does not ask for several colours holds nothing of them.
  lacks signal index.html rich.css; lacks signal index.html hue-; lacks signal index.html 'state-true'; lacks signal guide/index.html rich.css; lacks signal index.html '--dot'
  for part in rich.css 'class="hue-2" id="tab-2"' 'class="state state-true">True' 'class="tiles"' '--dot: '; do has palette index.html "$part"; done
  has palette guide/index.html '--go: var(--c2)'
  # Every name the sheets read is given by base.css or by the signal.css a project starts from.
  sheets=$here/site/sciforge_site/static
  given=$(grep -ohE '^ *--[a-z0-9-]+' "$sheets/base.css" "$source/docs/site/_static/signal.css" | tr -d ' ')
  for name in $(grep -ohE 'var\(--[a-z0-9-]+' "$sheets"/*.css | sed 's/var(//' | sort -u); do
    case $name in --c | --f | --dot | --ground) continue ;; esac # set on the element
    printf '%s\n' "$given" | grep -qx -- "$name" || fail "$name is read and given nowhere"
  done
fi
sed 's/^## Under a heading/## Elsewhere/' "$source/BENCHMARKS.md" > "$work/b" && mv "$work/b" "$source/BENCHMARKS.md"
build refused 0 && fail "a table that is not there was accepted"
grep -q 'has no table under ## Under a heading' "$work/refused.log" || fail "the refusal does not name the table"
[ "$fails" -eq 0 ] && echo "site selftest: OK"
exit "$((fails > 0))"
