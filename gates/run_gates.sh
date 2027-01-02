#!/usr/bin/env bash
# Runs the gates and stores evidence in evidence/<task>/. Kit layer: generated from .claude/roles.yaml by cpk_init on 2027-01-02.
# The machine, pre-commit and CI all call this file, so the commands have one source.
# Usage: bash gates/run_gates.sh [--quick] [--all] [--task T###] [--require GT-SEC,GT-PERF]
#                               [--only GT-BUILD,GT-CLEAN] [--stacks python,common]
#   --quick: skip slow gates; --require: gates the task brief requires. With --require, only those gates and GT-GUARD
#   make the run fail (other failures are still recorded as FAIL); a required gate whose tool is missing (NOT_RUN) fails;
#   --all: also run gates that run only when a task asks (e.g. GT-PENTEST); --only: only these gates;
#   --stacks: only commands of these stacks ("common" = shared commands); CI uses it to run only changed stacks.
# BASE_REF: branch to compare for GT-GUARD and GT-COMMIT (default main).
set -u
QUICK=0; ALL=0; TASK="${TASK:-adhoc}"; REQUIRE=""; ONLY=""; STACKS=""
while [ $# -gt 0 ]; do
  case "$1" in --quick) QUICK=1 ;; --all) ALL=1 ;; --task) TASK="$2"; shift ;; --require) REQUIRE="$2"; shift ;;
    --only) ONLY="$2"; shift ;; --stacks) STACKS="$2"; shift ;; esac
  shift
done
OUT="evidence/$TASK"; mkdir -p "$OUT"; export OUT STACKS
# Use the checkout's own environment when it has one, and never test the packages of another checkout (worktree_paths.py).
if [ -d .venv/bin ]; then PATH="$PWD/.venv/bin:$PATH"; elif [ -d .venv/Scripts ]; then PATH="$PWD/.venv/Scripts:$PATH"; fi
export PATH
# Find a Python that runs (on Windows "python3" is often a Microsoft Store shortcut that does not run).
if [ -z "${PYTHON:-}" ]; then for p in python3 python; do
  if "$p" -c "import sys; sys.exit(sys.version_info < (3, 9))" >/dev/null 2>&1; then PYTHON="$p"; break; fi; done; fi
export PYTHON="${PYTHON:-python3}" COV_MIN="${COV_MIN:-80}" BASE_REF="${BASE_REF:-main}"
KNOWN_BASE=""  # roles.yaml project.known_findings
if [ -f .git ]; then  # a linked worktree
  for p in python "$PYTHON"; do if "$p" -c "" >/dev/null 2>&1; then
    OWN=$("$p" tools/cpk/worktree_paths.py) || { echo "cannot tell which checkout the Python packages come from" >&2; exit 1; }
    if [ -n "$OWN" ]; then PYTHONPATH="$OWN${PYTHONPATH:+$("$p" -c 'import os; print(os.pathsep)')$PYTHONPATH}"; export PYTHONPATH; fi
    break; fi; done
fi
STAMP=$(date +%Y%m%d-%H%M%S); FAIL=0; LOG="$OUT/$STAMP.log"
need() { for t in "$@"; do command -v "$t" >/dev/null 2>&1 || { echo "NOT_RUN: $t is not installed"; exit 99; }; done; }
need_py() { for m in "$@"; do "$PYTHON" -c "import $m" 2>/dev/null || { echo "NOT_RUN: Python package $m is not installed"; exit 99; }; done; }
for_stack() { [ -z "$STACKS" ] && return 0; case ",$STACKS," in *",$1,"*) return 0 ;; esac; exit 0; }
need_history() {
  [ "$(git rev-parse --is-shallow-repository 2>/dev/null)" = "true" ] && { echo "the git history is not complete (shallow clone), so secrets in older commits would be missed: run git fetch --unshallow"; exit 1; }
  git rev-list --objects --all >/dev/null 2>&1 || { echo "git cannot read the whole history, so secrets in it would be missed: run git fsck"; exit 1; }
}
export -f need need_py need_history for_stack
selected() { [ -z "$ONLY" ] || case ",$ONLY," in *",$1,"*) true ;; *) false ;; esac; }
blocking() { [ -z "$REQUIRE" ] || [ "$1" = GT-GUARD ] || case ",$REQUIRE," in *",$1,"*) true ;; *) false ;; esac; }
wanted() { [ "$ALL" -eq 1 ] || case ",$REQUIRE," in *",$1,"*) true ;; *) false ;; esac; }
named() { [ "$QUICK" -eq 0 ] && [ -n "$ONLY" ]; }  # --only names it: that is asking for it
skip() { echo "$1 NOT_RUN ($2)" | tee -a "$OUT/summary.md"; if case ",$REQUIRE," in *",$1,"*) true ;; *) false ;; esac; then FAIL=1; fi; }
# run NAME cmd1 cmd2 ...: runs each command; any failure -> FAIL, else a missing tool -> NOT_RUN, else PASS.
run() {
  name="$1"; shift; bad=0; missing=""; failed=""; old=""
  for c in "$@"; do
    echo "== $name: $c" >>"$LOG"
    cmp=""; t0=$(date +%s); res=$(bash -c "$c" 2>&1); rc=$?
    # The log is committed as evidence: secrets hidden, long output shortened. Without the filter nothing is written.
    out=$(printf '%s\n' "$res" | "$PYTHON" tools/cpk/log_filter.py) || out="(output withheld: tools/cpk/log_filter.py did not run)"
    printf '%s\n' "$out" >>"$LOG"
    echo "-- exit $rc in $(( $(date +%s) - t0 ))s" >>"$LOG"  # read by the progress page (tools/status/serve.py)
    if [ $rc -eq 99 ]; then missing="$missing; $(printf '%s' "$res" | grep -o 'NOT_RUN: .*' | tail -1 | cut -c10-)"
    elif [ $rc -ne 0 ] && [ -n "$KNOWN_BASE" ] && case "$name" in GT-CLEAN|GT-SEC) true ;; *) false ;; esac &&
      { t0=$(date +%s); cmp=$("$PYTHON" tools/cpk/known.py "$c" 2>&1); krc=$?
        cmp=$(printf '%s\n' "$cmp" | "$PYTHON" tools/cpk/log_filter.py) || cmp="(output withheld)"
        printf '== %s: compared with %s (tools/cpk/known.py)\n%s\n-- exit %s in %ss\n' "$name" "$BASE_REF" "$cmp" "$krc" "$(( $(date +%s) - t0 ))" >>"$LOG"
        [ $krc -eq 0 ]; }; then old=1
    elif [ $rc -ne 0 ]; then bad=1; [ -n "$KNOWN_BASE" ] && [ -n "${cmp:-}" ] && out="$cmp"; failed="$failed
== $c
$(printf '%s\n' "$out" | tail -n 40)"; fi
  done
  # In CI, show why a gate failed in the job log too (the full log is in the evidence artifact).
  if [ $bad -eq 1 ] && [ -n "${CI:-}" ]; then echo "::group::$name output"; printf '%s\n' "$failed"; echo "::endgroup::"; fi
  if [ $bad -eq 1 ]; then
    if blocking "$name"; then echo "$name FAIL (see $LOG)" | tee -a "$OUT/summary.md"; FAIL=1
    else echo "$name FAIL (not required by this task; see $LOG)" | tee -a "$OUT/summary.md"; fi
  elif [ -n "$missing" ]; then skip "$name" "${missing#; }"
  elif [ -n "$old" ]; then echo "$name PASS (nothing new; $BASE_REF has findings already, see $LOG)" | tee -a "$OUT/summary.md"
  else echo "$name PASS" | tee -a "$OUT/summary.md"; fi
}
SHA=$(git log -1 --format=%H -- . ':(exclude)evidence' 2>/dev/null || echo unknown)
echo "## $STAMP sha=$SHA" >> "$OUT/summary.md"
if selected GT-BUILD; then run GT-BUILD 'for_stack python && ruff format --check --extend-exclude .claude,tools/cpk,tools/orchestrator,tools/status,tools/delivery,tools/kb,tools/koa,examples . && ruff check --extend-exclude .claude,tools/cpk,tools/orchestrator,tools/status,tools/delivery,tools/kb,tools/koa,examples . && python3 tools/cpk/selftest.py'; fi
if selected GT-CLEAN; then run GT-CLEAN 'for_stack python && ruff check --select C90,PLR0911,PLR0912,PLR0913,PLR0915,BLE,T20,B006,F403 --config '"'"'lint.mccabe.max-complexity = 10'"'"' --extend-exclude .claude,tools/cpk,tools/orchestrator,tools/status,tools/delivery,tools/kb,tools/koa,examples .' 'for_stack python && need vulture && vulture . --min-confidence 80 --exclude .venv,venv,tests,build,dist,.claude,tools,examples' 'for_stack python && if grep -qs importlinter pyproject.toml setup.cfg .importlinter; then need lint-imports && lint-imports; fi' 'for_stack common && need npx && npx --yes jscpd@5 --threshold 3 --min-lines 10 --ignore '"'"'**/node_modules/**,**/evidence/**,**/kb/**,**/dist/**,**/build/**,**/.claude/**,**/tools/cpk/**,**/tools/orchestrator/**,**/tools/status/**,**/tools/delivery/**,**/tools/kb/**,**/tools/koa/**,**/examples/**,**/templates/koa-output/**,**/templates/workflows/**'"'"' .'; fi
if selected GT-COMMIT; then run GT-COMMIT 'for_stack common && "${PYTHON:-python3}" tools/cpk/check_commit_msg.py --range "${BASE_REF:-main}..HEAD"'; fi
if selected GT-KB; then run GT-KB 'for_stack common && "${PYTHON:-python3}" tools/koa/koa.py check' 'for_stack common && "${PYTHON:-python3}" tools/delivery/delivery_flow.py verify'; fi
if selected GT-MEASURE; then if [ "$QUICK" -eq 0 ] || wanted GT-MEASURE; then run GT-MEASURE 'for_stack common && python -m invoice_reader.eval --set data/golden --out evidence/${TASK:-adhoc}/measure.json'; else skip GT-MEASURE '--quick'; fi; fi
if selected GT-CONTEXT; then run GT-CONTEXT 'for_stack common && "${PYTHON:-python3}" tools/cpk/context_budget.py'; fi
if selected GT-SEC; then if [ "$QUICK" -eq 0 ] || wanted GT-SEC; then run GT-SEC 'for_stack common && need gitleaks && need_history && gitleaks git --redact --no-banner .' 'for_stack common && need semgrep && semgrep scan --config p/default --error --metrics=off --quiet --exclude=.claude --exclude=tools/cpk --exclude=tools/orchestrator --exclude=tools/status --exclude=tools/delivery --exclude=tools/kb --exclude=tools/koa --exclude=examples' 'for_stack common && need trivy && trivy fs --scanners vuln,misconfig --severity HIGH,CRITICAL --exit-code 1 --skip-dirs node_modules --quiet .' 'for_stack common && need trivy && trivy fs --format cyclonedx --output "$OUT/sbom.cdx.json" --quiet .' 'for_stack python && need bandit && bandit -r . -q -ll -x ./tests,./.venv,./venv,./.claude,./tools/cpk,./tools/orchestrator,./tools/status,./tools/delivery,./tools/kb,./tools/koa,./examples' 'for_stack python && need pip-audit && if [ -f requirements.txt ]; then pip-audit -r requirements.txt; elif [ -f uv.lock ] && command -v uv >/dev/null; then L=$(mktemp) && uv export --frozen --all-packages --no-emit-workspace --no-hashes -q -o "$L" && pip-audit --no-deps --disable-pip -r "$L"; elif [ -f pyproject.toml ] || [ -f setup.py ]; then pip-audit .; else echo "no requirements.txt, pyproject.toml or setup.py here: nothing to audit"; fi'; else skip GT-SEC '--quick'; fi; fi
if selected GT-GUARD; then run GT-GUARD "for_stack common && if [ \"${GUARD_APPROVED:-}\" = true ]; then echo 'protected paths may change: a person approved this PR with the protected-change-approved label'; else base=\$(git merge-base \"\$BASE_REF\" HEAD) || { echo \"cannot compare with BASE_REF '\$BASE_REF' (no such branch, or no common commit): set BASE_REF to the base branch\"; exit 1; }; files=\$(git -c core.quotepath=off diff --no-renames --name-only \"\$base\" HEAD) || exit 1; ! printf '%s\\n' \"\$files\" | grep -qE '^(data/golden|tests/fixtures|gates|\.claude/rules|\.claude/settings\.json|\.claude/protected-paths\.txt|\.github/workflows|\.cpk|\.claude/hooks|\.claude|tools|templates/prompts|CLAUDE\.md|\.mcp\.json|\.pre-commit-config\.yaml|\.gitattributes|\.claude/roles\.yaml|kb/knowledge\.json|kb/sources|kb/10_KOA_Standard_Knowledge/00_Project_Profile/WORKFLOW\.bpmn)(/|$)'; fi"; fi
# A gate the task requires that this file has no command for: NOT_RUN and fail (GT-IN, GT-SCOPE, GT-REVIEW, GT-HUMAN are the orchestrator's).
KNOWN=",GT-BUILD,GT-CLEAN,GT-COMMIT,GT-KB,GT-MEASURE,GT-CONTEXT,GT-SEC,GT-GUARD,GT-IN,GT-SCOPE,GT-REVIEW,GT-HUMAN,"
for g in $(printf '%s' "$REQUIRE" | tr ',' ' '); do
  case "$KNOWN" in *",$g,"*) ;; *) echo "$g NOT_RUN (no command in gates/run_gates.sh)" | tee -a "$OUT/summary.md"; FAIL=1 ;; esac
done
exit $FAIL
