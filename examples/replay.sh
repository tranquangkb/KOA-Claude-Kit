#!/usr/bin/env bash
# Replay an example offline: copy its input to a new folder and run `cpk_init.py start` with the example's
# recorded Claude answers (examples/fake_claude.py), so you see exactly what the Kit writes. No network, no cost.
#
#   bash examples/replay.sh 01-docs-only-clinic-booking /tmp/try
#   bash examples/replay.sh 02-existing-code-inventory-api /tmp/try
set -euo pipefail
name="${1:?example folder name, e.g. 01-docs-only-clinic-booking}"
out="${2:?an empty folder to create, e.g. /tmp/try}"
here="$(cd "$(dirname "$0")" && pwd)"
kit="$(cd "$here/.." && pwd)"
ex="$here/$name"
[ -d "$ex/input" ] || { echo "no example $name"; exit 1; }
[ ! -e "$out" ] || { echo "$out exists; give a new folder"; exit 1; }
mkdir -p "$out"
proj="$out/$(echo "$name" | sed -E 's/^[0-9]+-[a-z]+(-[a-z]+)?-//')"
cp -r "$ex/input" "$proj"
cd "$proj"
[ -f gitignore.txt ] && mv gitignore.txt .gitignore   # stored without the dot so it does not apply to the Kit
git init -q -b main
git config user.name "Sam Lee"
git config user.email "sam@example.com"
if [ -f pyproject.toml ]; then
  # an existing project: commit its code first, and add a secret file the Kit must never read or quote
  printf 'DB_PASSWORD=example-only\n' > .env
  git add -A && git commit -qm "feat: existing code"
  extra="--plan"
else
  extra=""
fi
py="${PYTHON:-python3}"
# a small launcher outside the project, so the replay works where files cannot be made executable
mkdir -p "$out/.replay"
printf '#!/usr/bin/env bash\nexec "%s" "%s" "$@"\n' "$(command -v "$py")" "$here/fake_claude.py" > "$out/.replay/claude"
chmod +x "$out/.replay/claude"
export CLAUDE_BIN="$out/.replay/claude" FAKE_DIR="$ex/claude-answers"
"$py" "$kit/tools/cpk/cpk_init.py" start --target . --preview
"$py" "$kit/tools/cpk/cpk_init.py" start --target . --yes --approver "Sam Lee" $extra
rm -rf "$out/.replay"
echo
echo "Done: the project is in $proj"
