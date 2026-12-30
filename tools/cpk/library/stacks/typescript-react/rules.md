## Module structure
- By feature: `src/features/<name>/{components,hooks,api,types.ts,index.ts}`; shared code in `src/shared/`.
- Other features import only through the feature's `index.ts`; no cycles. Enforce with dependency-cruiser
  (`npx depcruise --init`); GT-CLEAN runs it when configured.
- Display components are separate from API calls: calls live in `api/`, state comes through hooks.

## React
- Components and hooks are pure functions; call hooks at the top level, never in conditions or loops (Rules of React).
- Lists have stable `key`s, never the index when the order can change.
- Do not copy props into state; derive values during render.
- `useEffect` only to sync with external systems; never to compute data (You Might Not Need an Effect).

## TypeScript
- `strict: true`; no `any` (use `unknown` and narrow); no non-null `!` without proof.
- No `@ts-ignore`; if needed, `@ts-expect-error` with a reason.
- Validate API data at the boundary (e.g. zod) before use.

## Naming
- Components `PascalCase` in files of the same name; hooks start with `use`; variables and functions `camelCase`;
  constants `UPPER_SNAKE_CASE`; named exports only.

## Errors
- Each route has an Error Boundary; API errors have explicit types and show a message to the user.
- No floating promises (`@typescript-eslint/no-floating-promises`).

## Tests
- Testing Library, testing user behaviour (roles, labels), not implementation details.
- `*.test.tsx` next to the component; main flows have Playwright tests.

## Limits (ESLint config; GT-BUILD runs `npm run lint`)
```js
rules: { complexity: ["error", 10], "max-lines-per-function": ["error", 60], "max-lines": ["error", 300],
         "max-params": ["error", 4], "max-depth": ["error", 3] }
```
- Unused exports, files and dependencies: knip must be clean (GT-CLEAN).

## Avoid
- `dangerouslySetInnerHTML` with outside data; domain logic in components; prop drilling deeper than 3 levels
  (use context or lift state).

## Sources
- https://react.dev/reference/rules
- https://react.dev/learn/you-might-not-need-an-effect
- https://www.typescriptlang.org/tsconfig/strict
- https://eslint.org/docs/latest/rules/complexity
- https://github.com/sverweij/dependency-cruiser
- https://knip.dev/
- https://testing-library.com/docs/guiding-principles
