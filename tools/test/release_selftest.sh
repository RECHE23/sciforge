#!/usr/bin/env bash
# Self-test of tools/release.sh through make/release.mk, in a scratch repository with a bare remote: a dry run leaves
# the tree as it found it; a release commits, tags (annotated with its CHANGELOG section) and pushes, the next one of
# the month numbered after it; each refusal provoked on purpose — a dirty tree, another branch, an empty Unreleased,
# a failing bump, a bump touching another file, a failing precheck, a TERM during the bump, a remote main ahead of
# HEAD — leaves the tree clean and pushes nothing. `make -n release` runs nothing; an Unreleased section holding only
# headings is empty; the patch follows the month's highest numeric one, past a gap or a pre-release tag.
set -u
# The scratch repositories answer to no one's git configuration: a user's hooks (a commit-msg that refuses author
# t@t) or settings (commit signing) would fail commits the test makes on purpose.
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
here="$(cd "$(dirname "$0")/../.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
git init -q --bare "$work/remote.git"
git init -q -b main "$work/repo" 2>/dev/null || { git init -q "$work/repo" && git -C "$work/repo" checkout -q -b main; }
cd "$work/repo" || exit 1
git config user.email t@t && git config user.name t
git remote add origin "$work/remote.git"
cat > Makefile <<MK
SCIFORGE      := $here
RELEASE_FILES := version.txt
RELEASE_CI    :=
RELEASE_PRECHECK := \$(if \$(RED_PRECHECK),red-check,green-check)
RELEASE_ADVISORY := advise
include \$(SCIFORGE)/make/release.mk
release-bump:
	@echo "\$(VERSION)" > version.txt; \$(if \$(STRAY),echo x > other.txt;,) \$(if \$(TERM_BUMP),kill -TERM \$\$(ps -o ppid= -p \$\$PPID);,) \$(if \$(FAIL_BUMP),exit 4,true)
green-check:
	@true
red-check:
	@exit 5
advise:
	@echo "advice given"; exit 6
MK
echo 0 > version.txt
printf 'out.log\n' > .gitignore
printf '# Changelog\n\n## Unreleased\n\n### Added\n- the first thing.\n\n## 2000.1.0 — 2000-01-01\n\n- old.\n' > CHANGELOG.md
git add -A && git commit -q -m init && git push -q origin main

fails=0
expect() { # expect <description> <wanted exit> <command...>
  local what=$1 want=$2; shift 2
  "$@" > out.log 2>&1; local got=$?
  if [ "$got" -ne "$want" ]; then echo "FAIL: $what (exit $got, wanted $want)"; sed 's/^/    /' out.log; fails=$((fails + 1)); fi
}
clean() { [ -z "$(git status --porcelain)" ] || { echo "FAIL: $1 left the tree dirty:"; git status --porcelain; fails=$((fails + 1)); git checkout -q -- .; rm -f other.txt; }; }
year=$(date -u +%Y); month=$(date -u +%m | sed 's/^0//')
remote_state() { git --git-dir="$work/remote.git" for-each-ref --format='%(refname) %(objectname)'; }
untouched() { # untouched <what> <HEAD before> <local tags before> <remote refs before>
  [ "$(git rev-parse HEAD)" = "$2" ] || { echo "FAIL: $1 moved HEAD"; fails=$((fails + 1)); }
  [ "$(git tag -l)" = "$3" ] || { echo "FAIL: $1 changed the local tags"; fails=$((fails + 1)); }
  [ "$(remote_state)" = "$4" ] || { echo "FAIL: $1 changed the remote"; fails=$((fails + 1)); }
}

# GNU make runs the recipe (it holds $(MAKE)) even under -n, -q, -t: release.sh must then run nothing at all.
for flag in -n -q -t -ns; do
  want=0; [ "$flag" = -q ] && want=1 # make -q answers "not up to date" itself: 1 from make 3.81, 0 from make 4
  make --no-print-directory "$flag" release > out.log 2>&1; got=$?
  [ "$got" -eq 0 ] || [ "$got" -eq "$want" ] || { echo "FAIL: make $flag release exited $got"; sed 's/^/    /' out.log; fails=$((fails + 1)); }
  untouched "make $flag release" "$(git rev-parse HEAD)" "" "$(remote_state)"
  clean "make $flag release"
done
# As GNU make 3.81 (macOS's) writes MAKEFLAGS: the letter flags after a dash.
for flags in "-n" " --no-print-directory -n" " --no-print-directory -ns" " --no-print-directory -nj" "nj" "nI /tmp" "nl 2"; do
  expect "MAKEFLAGS '$flags' release" 0 env MAKEFLAGS="$flags" bash "$here/tools/release.sh" # make 4 would rewrite them
  untouched "MAKEFLAGS '$flags' release" "$(git rev-parse HEAD)" "" "$(remote_state)"
  clean "MAKEFLAGS '$flags' release"
done

expect "a dry run passes" 0 make --no-print-directory release DRY_RUN=1
grep -q "Releasing v$year.$month.0" out.log || { echo "FAIL: dry run's version"; fails=$((fails + 1)); }
grep -q "| - the first thing." out.log || { echo "FAIL: dry run's tag body"; fails=$((fails + 1)); }
grep -q "advice given" out.log && grep -q "advisory check 'advise' failed; proceeding" out.log \
  || { echo "FAIL: the advisory check did not run, or blocked, in a dry run"; fails=$((fails + 1)); }
clean "a dry run"
expect "a failing bump is refused" 2 make --no-print-directory release DRY_RUN=1 FAIL_BUMP=1
clean "a failing bump"
expect "a bump touching another file is refused" 2 make --no-print-directory release DRY_RUN=1 STRAY=1
grep -q "outside RELEASE_FILES: other.txt" out.log || { echo "FAIL: stray file not named"; fails=$((fails + 1)); }
clean "a stray bump" # its stray file removed too: a refusal leaves the tree as clean as it found it
expect "a TERM during the bump ends the release" 2 make --no-print-directory release DRY_RUN=1 TERM_BUMP=1
grep -q "would commit" out.log && { echo "FAIL: the release went on after TERM"; fails=$((fails + 1)); }
clean "a TERM during the bump"
printf '# Changelog\n\n## Unreleased\n\n### Added\n\n### Fixed\n\n## 2000.1.0 — 2000-01-01\n\n- old.\n' > CHANGELOG.md
git commit -q -am "docs: headings only"
expect "an Unreleased section holding only headings is refused" 2 make --no-print-directory release DRY_RUN=1
grep -q "is empty or missing" out.log || { echo "FAIL: headings alone taken for entries"; sed "s/^/    /" out.log; fails=$((fails + 1)); }
git reset -q --hard HEAD~1
expect "a red precheck is refused" 2 make --no-print-directory release RED_PRECHECK=1
clean "a red precheck"
echo dirt > version.txt
expect "a dirty tree is refused" 2 make --no-print-directory release DRY_RUN=1
git checkout -q -- version.txt
git checkout -q -b side
expect "another branch is refused" 2 make --no-print-directory release DRY_RUN=1
git checkout -q main

expect "a release" 0 make --no-print-directory release
[ "$(git log -1 --format=%s)" = "release: v$year.$month.0" ] || { echo "FAIL: release commit"; fails=$((fails + 1)); }
[ "$(cat version.txt)" = "$year.$month.0" ] || { echo "FAIL: bump"; fails=$((fails + 1)); }
git cat-file -t "v$year.$month.0" | grep -q tag || { echo "FAIL: tag not annotated"; fails=$((fails + 1)); }
git tag -l --format='%(contents)' "v$year.$month.0" | grep -q "the first thing" || { echo "FAIL: tag body"; fails=$((fails + 1)); }
git --git-dir="$work/remote.git" rev-parse -q --verify "refs/tags/v$year.$month.0" >/dev/null || { echo "FAIL: tag not pushed"; fails=$((fails + 1)); }
[ "$(git --git-dir="$work/remote.git" rev-parse main)" = "$(git rev-parse HEAD)" ] || { echo "FAIL: commit not pushed"; fails=$((fails + 1)); }
grep -qx "## $year.$month.0 — $(date -u +%Y-%m-%d)" CHANGELOG.md || { echo "FAIL: CHANGELOG heading"; fails=$((fails + 1)); }
clean "a release"

expect "an empty Unreleased is refused" 2 make --no-print-directory release DRY_RUN=1
clean "an empty Unreleased"
awk '/^## Unreleased$/{print; print ""; print "- the second thing."; next} {print}' CHANGELOG.md > c.tmp && mv c.tmp CHANGELOG.md
git commit -q -am "docs: second" && git push -q origin main

# A remote main that moved on: the release refuses before it commits or tags, and pushes nothing.
git clone -q -b main "$work/remote.git" "$work/other" && (cd "$work/other" && git config user.email t@t && git config user.name t \
  && echo ahead > ahead.txt && git add ahead.txt && git commit -q -m ahead && git push -q origin main)
before_head=$(git rev-parse HEAD); before_tags=$(git tag -l); before_remote=$(remote_state)
expect "a remote main ahead of HEAD is refused" 2 make --no-print-directory release SKIP_PRECHECK=1
grep -q "has commits HEAD lacks" out.log || { echo "FAIL: a remote ahead not named"; fails=$((fails + 1)); }
untouched "a release behind its remote" "$before_head" "$before_tags" "$before_remote"
clean "a release behind its remote"
expect "a dry run behind its remote is refused too" 2 make --no-print-directory release DRY_RUN=1
grep -q "has commits HEAD lacks" out.log || { echo "FAIL: a dry run behind its remote not refused"; fails=$((fails + 1)); }
untouched "a dry run behind its remote" "$before_head" "$before_tags" "$before_remote"
clean "a dry run behind its remote"
git pull -q --ff-only origin main
expect "the month's next release" 0 make --no-print-directory release SKIP_PRECHECK=1 RED_PRECHECK=1
git rev-parse -q --verify "refs/tags/v$year.$month.1" >/dev/null || { echo "FAIL: second release not .1"; fails=$((fails + 1)); }

# The patch is the highest numeric one plus one: a gap (.1 then .5) and a pre-release tag (.7-rc1) are not counted.
git tag "v$year.$month.5" && git tag "v$year.$month.7-rc1"
awk '/^## Unreleased$/{print; print ""; print "- the third thing."; next} {print}' CHANGELOG.md > c.tmp && mv c.tmp CHANGELOG.md
git commit -q -am "docs: third"
expect "a dry run past a gap and a pre-release tag" 0 make --no-print-directory release DRY_RUN=1
grep -q "Releasing v$year.$month.6 " out.log || { echo "FAIL: the patch after .5 and .7-rc1 is not .6"; sed 's/^/    /' out.log | head -3; fails=$((fails + 1)); }
clean "a dry run past a gap"
git tag -d "v$year.$month.5" "v$year.$month.7-rc1" >/dev/null && git reset -q --hard HEAD~1

# A project whose notes are not CHANGELOG.md, whose bump writes a file into a directory, and which cuts a module's tag
# beside its own (as REAL's Go module): the directory's new file committed, the extra tag annotated and pushed, a dry run
# leaving no trace of either, a write outside the directory still refused.
git init -q --bare "$work/remote2.git"
git init -q "$work/repo2" && cd "$work/repo2" && git checkout -q -b main 2>/dev/null
git config user.email t@t && git config user.name t
git remote add origin "$work/remote2.git"
cat > Makefile <<MK
SCIFORGE           := $here
RELEASE_NOTES      := TRAINS.md
RELEASE_FILES      := version.txt notes/
RELEASE_EXTRA_TAGS := module-tag
RELEASE_TAG_BODY   := tag-body
RELEASE_CI         :=
include \$(SCIFORGE)/make/release.mk
release-bump:
	@echo "\$(VERSION)" > version.txt; mkdir -p notes; echo "notes of \$(VERSION)" > notes/v\$(VERSION).md; \$(if \$(STRAY),echo x > elsewhere.txt,true)
module-tag:
	@echo "mod/v0.1.\$(word 3,\$(subst ., ,\$(VERSION)))"
tag-body:
	@cat notes/v\$(VERSION).md
MK
printf 'out.log\n' > .gitignore
echo 0 > version.txt
mkdir -p notes && echo keep > notes/README
printf '# Trains\n\n## Unreleased\n\n- a train.\n' > TRAINS.md
git add -A && git commit -q -m init && git push -q origin main
expect "a dry run with a notes directory and an extra tag" 0 make --no-print-directory release DRY_RUN=1
grep -q "and tag v$year.$month.0 and mod/v0.1.0" out.log || { echo "FAIL: extra tag not announced"; fails=$((fails + 1)); }
clean "a dry run that wrote into the notes directory"
[ ! -e "notes/v$year.$month.0.md" ] || { echo "FAIL: the dry run left its new notes file"; fails=$((fails + 1)); }
expect "a write outside the notes directory is refused" 2 make --no-print-directory release DRY_RUN=1 STRAY=1
grep -q "outside RELEASE_FILES: elsewhere.txt" out.log || { echo "FAIL: stray file beside a directory not named"; fails=$((fails + 1)); }
clean "a stray write beside a directory"
expect "a release with a notes directory and an extra tag" 0 make --no-print-directory release
git ls-files --error-unmatch "notes/v$year.$month.0.md" >/dev/null 2>&1 || { echo "FAIL: the new notes file was not committed"; fails=$((fails + 1)); }
git cat-file -t "mod/v0.1.0" 2>/dev/null | grep -q tag || { echo "FAIL: extra tag not annotated"; fails=$((fails + 1)); }
[ "$(git tag -l --format='%(contents)' "v$year.$month.0" | head -1)" = "notes of $year.$month.0" ] || { echo "FAIL: tag body not from RELEASE_TAG_BODY"; fails=$((fails + 1)); }
git --git-dir="$work/remote2.git" rev-parse -q --verify "refs/tags/mod/v0.1.0" >/dev/null || { echo "FAIL: extra tag not pushed"; fails=$((fails + 1)); }
grep -qx "## $year.$month.0 — $(date -u +%Y-%m-%d)" TRAINS.md || { echo "FAIL: the notes file's heading"; fails=$((fails + 1)); }
clean "a release with a notes directory"

# CI on HEAD: a stub gh answers each commit's state from ci-states (absent: "not run"); a HEAD the workflow skipped is
# judged by its run before it only where the change since is in RELEASE_CI_IGNORED's paths.
mkdir -p "$work/bin"
cat > "$work/bin/gh" <<'GH'
#!/usr/bin/env bash
commit=
while [ "$#" -gt 0 ]; do [ "$1" = --commit ] && commit=$2; shift; done
state=$(awk -v c="$commit" '$1 == c {print $2}' "$CI_STATES" 2>/dev/null)
echo "${state:-not run}"
GH
chmod +x "$work/bin/gh"
git init -q --bare "$work/remote3.git"
git init -q "$work/repo3" && cd "$work/repo3" && git checkout -q -b main 2>/dev/null
git config user.email t@t && git config user.name t
git remote add origin "$work/remote3.git"
cat > Makefile <<MK
SCIFORGE           := $here
RELEASE_FILES      := version.txt
RELEASE_CI         := ci.yml
RELEASE_CI_IGNORED := \$(if \$(NO_IGNORED),,*.md docs/*)
include \$(SCIFORGE)/make/release.mk
release-bump:
	@echo "\$(VERSION)" > version.txt
MK
printf 'out.log\nci-states\n' > .gitignore
echo 0 > version.txt
printf '# Changelog\n\n## Unreleased\n\n- a change.\n' > CHANGELOG.md
git add -A && git commit -q -m code && git push -q origin main
green=$(git rev-parse HEAD)
export CI_STATES="$work/repo3/ci-states"
echo "$green success" > "$CI_STATES"
mkdir -p docs && echo notes > docs/guide.md && echo more >> CHANGELOG.md
git add -A && git commit -q -m docs
expect "a HEAD changed in the skipped paths alone, after a green run" 0 env PATH="$work/bin:$PATH" make --no-print-directory release DRY_RUN=1
grep -q "did not run on" out.log || { echo "FAIL: the run before HEAD not named"; fails=$((fails + 1)); }
clean "a dry run judged by the run before HEAD"
expect "the same without RELEASE_CI_IGNORED is refused" 2 env PATH="$work/bin:$PATH" make --no-print-directory release DRY_RUN=1 NO_IGNORED=1
grep -q "gh workflow run ci.yml" out.log || { echo "FAIL: no hint to run the workflow"; fails=$((fails + 1)); }
echo "$green failure" > "$CI_STATES"
expect "a skipped HEAD after a red run is refused" 2 env PATH="$work/bin:$PATH" make --no-print-directory release DRY_RUN=1
echo "$green success" > "$CI_STATES"
echo changed > version.txt && git add -A && git commit -q -m code-again
expect "a HEAD the workflow skipped though code changed is refused" 2 env PATH="$work/bin:$PATH" make --no-print-directory release DRY_RUN=1
clean "refusals on CI"

# The GitHub release's notes: an annotated tag's annotation; a lightweight tag's notes file, else its commits.
git init -q "$work/notes" && cd "$work/notes" && git config user.email t@t && git config user.name t
git commit -q --allow-empty -m first && git tag v1.0.0
git commit -q --allow-empty -m "second change" && git tag -a v1.1.0 -m "the annotation"
git commit -q --allow-empty -m "third change" && git tag v1.2.0
notes() { bash "$here/tools/release-notes.sh" "$1"; }
[ "$(notes v1.1.0)" = "the annotation" ] || { echo "FAIL: an annotated tag's notes: $(notes v1.1.0)"; fails=$((fails + 1)); }
[ "$(notes v1.2.0)" = "- third change" ] || { echo "FAIL: a lightweight tag's notes: $(notes v1.2.0)"; fails=$((fails + 1)); }
mkdir -p docs/release-notes && echo "from the file" > docs/release-notes/v1.2.0.md
[ "$(notes v1.2.0)" = "from the file" ] || { echo "FAIL: a lightweight tag with a notes file: $(notes v1.2.0)"; fails=$((fails + 1)); }

if [ "$fails" -ne 0 ]; then echo "release selftest: $fails FAILED"; exit 1; fi
echo "release selftest: OK"
