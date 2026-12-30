// Multi-agent workflow as a script (dynamic workflow).
// An illustration following the shape in the Claude Code docs (meta + agent() + pipeline()).
// Check the "Dynamic workflows" documentation before using it. Each run needs the approver's OK;
// the script does not ask the user anything midway.

export const meta = {
  name: 'fix-failing-tests',
  description: 'Find failing tests, give each to an agent to fix in its own worktree, then review',
}

const found = await agent(
  'Run `pytest -q --co` and `pytest -q`, list the ids of failing tests. Change nothing.',
  { schema: { type: 'object', required: ['tests'], properties: { tests: { type: 'array', items: { type: 'string' } } } } },
)

const fixes = await pipeline(found.tests.slice(0, 5), test =>
  agent(
    `Use the coder agent. Fix the code so test ${test} passes, without editing tests or protected paths. ` +
    'Run gates/run_gates.sh --quick, at most 3 times. Return the branch, files changed and gate results.',
    { label: test },
  ),
)

const review = await agent(
  'Use the reviewer agent. Review these branches and return PASS/FAIL for each:\n' +
  JSON.stringify(fixes.filter(Boolean)),
)

return { fixes: fixes.filter(Boolean), review }
