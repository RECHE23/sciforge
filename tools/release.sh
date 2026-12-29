#!/usr/bin/env bash
# release.sh — cut a calendar-versioned release of a SciForge project: vYEAR.MONTH.PATCH, PATCH one past the month's
# highest numeric one (the first of a month is .0; a gap or a pre-release tag is not counted).
#
# Driven by make/release.mk, which passes the project's settings in the environment:
#   RELEASE_MAKE       the make to run the project's targets with
#   RELEASE_NOTES      the notes file whose `## Unreleased` section the release takes (CHANGELOG.md)
#   RELEASE_FILES      the files the version bump may change (besides the notes); one ending in / is a directory, all
#                      of whose files it may change, add or remove
#   RELEASE_TAG_BODY   a make target printing the tags' annotation, given VERSION= after the bump (a release's own notes
#                      file); the notes' section by default
#   RELEASE_EXTRA_TAGS a make target printing, one a line, tags to cut beside v<version> on the release commit (a Go
#                      module's, …); given VERSION=
#   RELEASE_BUMP       the project's make target that writes VERSION=<x> into them
#   RELEASE_PRECHECK   make targets that must pass first (benchmarks against the last release, …); skipped by
#                      SKIP_PRECHECK=1 and by a dry run
#   RELEASE_ADVISORY   make targets run in every mode, dry run included, whose failure warns and never blocks
#                      (benchmarks stamped against another version of a dependency, …)
#   RELEASE_CI         workflows whose run on HEAD must have succeeded (the tag publishes): none checked if empty
#   RELEASE_CI_IGNORED the paths those workflows skip (their paths-ignore, as globs: '*.md docs/*'): a HEAD they did not
#                      run on is judged by their run on the newest commit before it they ran on, where every path
#                      changed since matches one of these
#   RELEASE_REMOTE     the remote to push to (origin)
#   DRY_RUN            1: every guard but the prechecks (the remote's main and tags fetched and checked too) and the
#                      bump, the tag body shown, then the tree restored — nothing committed, tagged or pushed
#
# The notes keep a `## Unreleased` section at their top; a release refuses an empty one, files its entries under
# `## <version> — <date>` and leaves `## Unreleased` above, empty. The tags are annotated with that section.
#
# The tree is restored on any exit before the commit (a failed bump, a refused guard, an interrupted dry run): it
# was clean when the release began, so every change, tracked or not, is the release's own. A signal ends the release
# (HUP 129, INT 130, PIPE 141, TERM 143), never only restores the tree and goes on to tag and push.
#
# The branch and the tags go in one atomic push, after checking that the remote's main is an ancestor of HEAD: a
# refused branch with an accepted tag would publish a commit that is not on main.
#
# GNU make runs a recipe line holding $(MAKE) even under -n, -q or -t, and this script's own makes then only print:
# it would commit, tag and push a release whose bump and prechecks never ran. Under those flags it runs nothing;
# DRY_RUN=1 is the rehearsal.
set -u

die() { echo "release: $*" >&2; exit 1; }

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
    *[nqt]*) echo "release: make -n/-q/-t runs nothing (MAKEFLAGS '$make_flags'); DRY_RUN=1 rehearses"; exit 0 ;;
  esac
done

make_cmd=${RELEASE_MAKE:-make}
notes=${RELEASE_NOTES:-CHANGELOG.md}
extra_tags_target=${RELEASE_EXTRA_TAGS:-}
tag_body_target=${RELEASE_TAG_BODY:-}
files=${RELEASE_FILES:-}
bump=${RELEASE_BUMP:-}
precheck=${RELEASE_PRECHECK:-}
advisory=${RELEASE_ADVISORY:-}
workflows=${RELEASE_CI:-}
ignored=${RELEASE_CI_IGNORED:-}
remote=${RELEASE_REMOTE:-origin}
dry=${DRY_RUN:-}

[ -n "$bump" ] || die "RELEASE_BUMP names no target (the one that writes the version into RELEASE_FILES)"
[ -f "$notes" ] || die "no $notes here"
branch=$(git symbolic-ref --short HEAD 2>/dev/null || true)
[ "$branch" = main ] || die "release from main only (on '${branch:-a detached HEAD}')"
[ -z "$(git status --porcelain)" ] || die "the working tree is not clean"

ci_state() { # the state of workflow $1's run on commit $2: success, failure, in_progress, …, or "not run"
  gh run list --workflow "$1" --commit "$2" --json status,conclusion \
    --jq '.[0] | if . == null then "not run" elif .status != "completed" then .status else .conclusion end' 2>/dev/null
}

only_ignored() { # whether every path changed from commit $1 to HEAD matches one of RELEASE_CI_IGNORED's globs
  local path pattern hit
  local -a patterns
  read -r -a patterns <<< "$ignored" # split, never expanded against the tree
  while IFS= read -r path; do
    hit=
    for pattern in "${patterns[@]}"; do
      # shellcheck disable=SC2254 # a glob on purpose
      case "$path" in $pattern) hit=1; break ;; esac
    done
    [ -n "$hit" ] || return 1
  done < <(git diff --name-only "$1" HEAD)
}

head=$(git rev-parse HEAD)
for workflow in $workflows; do
  state=$(ci_state "$workflow" "$head") || die "could not read workflow '$workflow' on $head (gh)"
  if [ "$state" = "not run" ] && [ -n "$ignored" ]; then # a change the workflow skips: its run before it decides
    for commit in $(git rev-list --first-parent --max-count=100 "$head^" 2>/dev/null); do
      earlier=$(ci_state "$workflow" "$commit") || die "could not read workflow '$workflow' on $commit (gh)"
      [ "$earlier" = "not run" ] && continue
      if only_ignored "$commit"; then
        echo "release: '$workflow' did not run on $head, changed since $commit in RELEASE_CI_IGNORED's paths alone; there it is '$earlier'"
        state=$earlier
      fi
      break
    done
  fi
  hint=
  [ "$state" = "not run" ] && hint=" (gh workflow run $workflow --ref $branch runs it)"
  [ "$state" = success ] || die "workflow '$workflow' is '$state' on $head: tag only a commit whose CI is green$hint"
done
git fetch --quiet "$remote" main || die "could not fetch main from '$remote'"
git merge-base --is-ancestor FETCH_HEAD HEAD \
  || die "'$remote' main has commits HEAD lacks (or HEAD is not on it): pull, run the gates and CI again, then release"
git fetch --tags --quiet "$remote" || die "could not fetch the tags from '$remote'"

if [ -z "$dry" ] && [ -z "${SKIP_PRECHECK:-}" ]; then
  for target in $precheck; do
    $make_cmd --no-print-directory "$target" \
      || die "precheck '$target' failed (SKIP_PRECHECK=1 to release anyway, knowingly)"
  done
fi

for target in $advisory; do
  $make_cmd --no-print-directory "$target" || echo "release: WARN — advisory check '$target' failed; proceeding (it never blocks)"
done

year=$(date -u +%Y)
month=$(date -u +%m | sed 's/^0//')
today=$(date -u +%Y-%m-%d)
# The highest patch of the month plus one, not a count of its tags: a gap (.0 and .2) or another tag of the month
# (v….1-rc1) would otherwise name a tag that exists, or skip one.
patch=$(git tag -l "v$year.$month.*" | sed -n "s/^v$year\.$month\.\([0-9][0-9]*\)\$/\1/p" \
  | awk 'BEGIN{next_patch=0} $1+1 > next_patch {next_patch=$1+1} END{print next_patch}')
version="$year.$month.$patch"
git rev-parse -q --verify "refs/tags/v$version" >/dev/null && die "tag v$version already exists"

# An entry is a line that is not blank and not a heading: `### Added` alone describes nothing.
awk '/^## Unreleased$/{f=1;next} f&&/^## /{exit 1} f&&NF&&!/^#/{found=1;exit 0} END{if(!found)exit 1}' "$notes" \
  || die "'## Unreleased' in $notes is empty or missing: describe the release first"

committed=
restore() { # the tree was clean when the release began: every change since, tracked or not, is the release's own
  [ -n "$committed" ] && return
  git reset -q --hard HEAD 2>/dev/null || true
  git clean -fdq 2>/dev/null || true
  rm -f "$notes.tmp"
}
trap restore EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 141' PIPE
trap 'exit 143' TERM

echo "Releasing v$version ($today)${dry:+  [DRY_RUN — no commit, tag or push]}"
awk -v v="$version" -v d="$today" '/^## Unreleased$/{print; print ""; print "## " v " — " d; next} {print}' "$notes" \
  > "$notes.tmp" && mv "$notes.tmp" "$notes"
$make_cmd --no-print-directory "$bump" VERSION="$version" || die "the bump '$bump' failed"

allowed() { # whether the bump may change $1: the notes, a listed file, or a file under a listed directory
  local entry
  for entry in "$notes" $files; do
    case "$entry" in
      */) case "$1" in "$entry"*) return 0 ;; esac ;;
      *) [ "$1" = "$entry" ] && return 0 ;;
    esac
  done
  return 1
}
stray=
while read -r _ path; do
  allowed "$path" || stray="$stray $path"
done < <(git status --porcelain --untracked-files=all | sed -E 's/^(..) .* -> /\1 /')
[ -z "$stray" ] || die "the bump changed files outside RELEASE_FILES:$stray"

if [ -n "$tag_body_target" ]; then
  body=$($make_cmd --no-print-directory -s "$tag_body_target" VERSION="$version") || die "'$tag_body_target' failed"
else
  body=$(awk -v h="## $version " 'index($0,h)==1{f=1;print;next} f&&/^## /{exit} f{print}' "$notes")
fi
[ -n "$(printf '%s' "$body" | tr -d '[:space:]')" ] || die "the tag's annotation is empty"
extra=
if [ -n "$extra_tags_target" ]; then
  extra=$($make_cmd --no-print-directory -s "$extra_tags_target" VERSION="$version") || die "'$extra_tags_target' failed"
fi
for tag in $extra; do
  git rev-parse -q --verify "refs/tags/$tag" >/dev/null && die "tag $tag already exists"
done
if [ -n "$dry" ]; then
  echo "would commit 'release: v$version' ($notes $files) and tag v$version${extra:+ and $(echo $extra)}, its body:"
  printf '%s\n' "$body" | sed 's/^/    | /'
  echo "would push HEAD and v$version${extra:+ $(echo $extra)} to $remote"
  exit 0
fi

# shellcheck disable=SC2086 # the files are a list
git add -A -- "$notes" $files || die "git add failed"
git commit -q -m "release: v$version" || die "the release commit failed"
committed=1
for tag in "v$version" $extra; do
  printf '%s\n' "$body" | git tag -a --cleanup=verbatim "$tag" -F - || die "tagging $tag failed (the release commit is local, not pushed)"
done
# shellcheck disable=SC2086 # the extra tags are a list
git push --atomic "$remote" HEAD "v$version" $extra \
  || die "the push failed and pushed nothing (atomic): the commit and tags are local; push them together by hand"
echo "release: v$version${extra:+ and $(echo $extra)} pushed"
