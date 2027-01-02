---
id: T###
title: <the work, one line>
status: draft        # draft | approved | doing | done | dropped. Only the approver sets approved.
owner: <role>        # a role name in .claude/roles.yaml, e.g. backend-python
created: YYYY-MM-DD
milestone: M1        # from PLAN.md
contract: COMPACT_V3 # the 7 required fields of KOA's prompt contract
# workflow: off      # only when this task differs from the project: on | off (the delivery workflow)
---

<!-- 7 required fields: objective, lifecycle phases, scope, evidence, workflow, deliverables, acceptance.
     "When needed" (authority, rollback, unknowns) is filled when the work touches authority, may need rolling back,
     or has open questions. Keep the headings: the orchestrator reads by heading name (English or Vietnamese). -->

## Objective
<a visible result when done>

## Lifecycle phases
<the project phase or milestone this belongs to, e.g. M1>

## Scope
- Allowed: <paths>
- Forbidden: <paths>, plus the protected paths in .claude/protected-paths.txt
- Version: <commit, release or baseline it applies to>

## Evidence
- Knowledge: <REQ-001 (title), CON-002 ... from kb/>
- <measurements in state/RESULTS/, decisions D###>
- Tried (state/TRIED.md): <related ideas, or "nothing yet">

## Workflow
1. <step>
2. <step>

## Deliverables
- <files, branch, report to deliver>

## Acceptance
### Required gates
<!-- Only gates listed here make the task fail; other failures are still recorded. List: gates/gates.yaml -->
- GT-BUILD
- GT-CLEAN
- GT-SEC
- GT-REVIEW
### Pass conditions
- <metric and threshold, against which baseline>

## When needed (authority, rollback, unknowns)
- Who decides: <the approver, or an existing decision D###>
- Rollback: <revert the branch, where the old version is kept>
- Unknowns: <open questions; move to OPEN.md if the approver must decide>
- Depends on: <ids of the tasks that must be merged first, or nothing>
