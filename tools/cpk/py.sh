#!/usr/bin/env bash
# Run a Python script with the first working Python 3.9+: $PYTHON, python3, python.
# On Windows "python3" is often a Microsoft Store shortcut that does not run, so never call python3 directly.
for p in "${PYTHON:-}" python3 python; do
  if [ -n "$p" ] && "$p" -c "import sys; sys.exit(sys.version_info < (3, 9))" >/dev/null 2>&1; then exec "$p" "$@"; fi
done
echo "No Python 3.9 or newer found (set PYTHON to the path of python.exe)" >&2
exit 1
