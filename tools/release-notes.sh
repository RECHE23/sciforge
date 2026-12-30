#!/usr/bin/env bash
# release-notes.sh TAG — the notes of the GitHub release of TAG, on stdout: the tag's annotation, which `make release`
# writes from CHANGELOG.md's section (make/release.mk); else docs/release-notes/TAG.md; else the subjects of the
# commits since the previous tag. A lightweight tag has no annotation: its %(contents) is its commit's message.
set -eu
tag=$1
if [ "$(git for-each-ref "refs/tags/$tag" --format='%(objecttype)')" = tag ]; then
  annotation="$(git for-each-ref "refs/tags/$tag" --format='%(contents)')"
else
  annotation=
fi
if [ -n "$(printf '%s' "$annotation" | tr -d '[:space:]')" ]; then
  printf '%s\n' "$annotation"
elif [ -f "docs/release-notes/$tag.md" ]; then
  cat "docs/release-notes/$tag.md"
else
  prev=$(git describe --tags --abbrev=0 --match 'v*' "$tag^" 2> /dev/null || true)
  git log --format='- %s' ${prev:+"$prev.."}"$tag"
fi
