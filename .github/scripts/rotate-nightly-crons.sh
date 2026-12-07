#!/bin/bash
#
# Schedule the nightlies, daily builds and nightly retries of a development
# branch that becomes the default branch, by rotating the versions in
# crons.yaml:
#   - entries marked "# current=<PREVIOUS>" now target <NEW>
#   - entries marked "# old=<OLD>" now target <PREVIOUS>
#   - <OLD> is no longer scheduled
#
# Entries keep their position (and so their cron time); only the version
# they target changes. Per-branch overrides (`step-name:`) of the old
# entries are dropped together with the comment lines right above them.
# The rotation fails on an override of any other entry, to be moved by hand.
#
# Nothing is changed if <NEW> is already the current version.
#
# NOTE: GitHub only runs `schedule:` triggers from the default branch, so
# this rotation is only effective once the repository default branch is
# switched to the <NEW> development branch.
#
# Inputs (env):
#   NEW_SHORT_VERSION       version of the branch to schedule (e.g. 137.0)
#   PREVIOUS_SHORT_VERSION  version expected as current, i.e. the one of
#                           the current default branch (e.g. 136.0). Leave
#                           it empty when <NEW> already is the default
#                           branch: any current version older than <NEW>
#                           is then accepted.
#   CRONS_FILE              file to rotate (default .github/workflows/crons.yaml)

set -euo pipefail

: "${NEW_SHORT_VERSION:?}"
PREVIOUS_SHORT_VERSION=${PREVIOUS_SHORT_VERSION:-}
CRONS_FILE=${CRONS_FILE:-.github/workflows/crons.yaml}

# All markers of a kind must agree, the helper comments being edited by hand
markers() {
  sed -nE "s/^\s*# $1=([0-9.]+)\s*$/\1/p" "$CRONS_FILE" | sort -u
}
current=$(markers current)
old=$(markers old)

if [ "$(wc -w <<< "$current")" -ne 1 ] || [ "$(wc -w <<< "$old")" -ne 1 ]; then
  echo "Expected a single 'current' and 'old' version in $CRONS_FILE," \
    "got current='$current' old='$old'" >&2
  exit 1
fi
if [ "$(printf '%s\n' "$old" "$current" | sort -uV | head -n 1)" != "$old" ] ||
  [ "$old" = "$current" ]; then
  echo "$CRONS_FILE schedules $old as old version, expected older than" \
    "the current version $current" >&2
  exit 1
fi
if [ "$current" = "$NEW_SHORT_VERSION" ]; then
  echo "$CRONS_FILE already schedules $NEW_SHORT_VERSION (current) and $old (old)"
  exit 0
fi
if [ -n "$PREVIOUS_SHORT_VERSION" ]; then
  if [ "$current" != "$PREVIOUS_SHORT_VERSION" ]; then
    echo "$CRONS_FILE schedules $current as current version, expected" \
      "$PREVIOUS_SHORT_VERSION (or $NEW_SHORT_VERSION if already rotated)" >&2
    exit 1
  fi
elif [ "$(printf '%s\n' "$current" "$NEW_SHORT_VERSION" | sort -V | tail -n 1)" != "$NEW_SHORT_VERSION" ]; then
  echo "$CRONS_FILE schedules $current as current version, newer than" \
    "$NEW_SHORT_VERSION" >&2
  exit 1
fi

# Escape dots so that e.g. 134.0 does not match 13410
re() { printf '%s' "${1//./\\.}"; }

current_count=$(grep -c "# current=$(re "$current")\s*$" "$CRONS_FILE")
old_count=$(grep -c "# old=$(re "$old")\s*$" "$CRONS_FILE")

# Drop the overrides of the old entries and the comments describing them
if ! awk '
  /^[[:space:]]*include:/ { in_matrix = 1 }
  /^[[:space:]]*steps:/ { in_matrix = 0 }
  /^[[:space:]]*#/ { buf = buf $0 "\n"; next }
  in_matrix && /^[[:space:]]*- name:/ {
    name = $0; sub(/^[[:space:]]*- name: */, "", name)
    old_entry = buf ~ /#[[:space:]]*old=/
  }
  in_matrix && /^[[:space:]]*step-name:/ {
    sub(/^[[:space:]]*/, "")
    if (!old_entry) {
      printf "Cannot rotate the override of %s (%s), move it by hand\n", name, $0 > "/dev/stderr"
      failed = 1; exit 1
    }
    printf "Dropping override for %s: %s\n", name, $0 > "/dev/stderr"
    buf = ""; next
  }
  { printf "%s", buf; buf = ""; print }
  END { if (!failed) printf "%s", buf }
' "$CRONS_FILE" > "$CRONS_FILE.tmp"; then
  rm -f "$CRONS_FILE.tmp"
  exit 1
fi
mv "$CRONS_FILE.tmp" "$CRONS_FILE"

sed -i -E "s/\b$(re "$current")\b/$NEW_SHORT_VERSION/g" "$CRONS_FILE"
sed -i -E "s/\b$(re "$old")\b/$current/g" "$CRONS_FILE"

# Sanity checks
if [ "$(grep -c "# current=$(re "$NEW_SHORT_VERSION")\s*$" "$CRONS_FILE")" -ne "$current_count" ] ||
  [ "$(grep -c "# old=$(re "$current")\s*$" "$CRONS_FILE")" -ne "$old_count" ] ||
  grep -qE "\b$(re "$old")\b" "$CRONS_FILE"; then
  echo "Failed to rotate versions in $CRONS_FILE" >&2
  exit 1
fi

echo "$CRONS_FILE now schedules $NEW_SHORT_VERSION (current) and $current (old)"
