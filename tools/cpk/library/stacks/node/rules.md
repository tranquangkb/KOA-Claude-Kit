## Module structure
- Layers: `routes/` (HTTP, input validation) → `services/` (domain) → `repositories/` (DB) and `clients/` (external APIs).
  Routes never call the DB directly; services know nothing about HTTP. Enforce with dependency-cruiser if configured.
- By domain when it grows: `src/modules/<domain>/{routes,service,repository}.ts`.
- Configuration is read once from the environment in `src/config.ts` and validated by a schema; missing values stop startup.

## TypeScript and naming
- `strict: true`, no `any`; variables and functions `camelCase`, classes and types `PascalCase`, constants
  `UPPER_SNAKE_CASE`; ESM modules.

## Errors and logging
- Validate input in routes with a schema (e.g. zod); return clear 4xx errors, never a stack trace.
- One shared error middleware; no floating promises; handle `unhandledRejection` by logging and exiting.
- Structured JSON logs (e.g. pino) with a request id; never log bodies that contain personal data.

## Basic performance
- No `*Sync` functions on the request path; independent I/O in parallel with `Promise.all`.
- Every network call has a timeout.

## Tests
- Unit tests for services with fake repositories; integration tests for routes (e.g. supertest).

## Limits
- ESLint: complexity 10, max-lines-per-function 60, max-lines 300, max-params 4, max-depth 3.
- knip clean (GT-CLEAN).

## Sources
- https://nodejs.org/en/learn/getting-started/security-best-practices
- https://www.typescriptlang.org/tsconfig/strict
- https://eslint.org/docs/latest/rules/
- https://knip.dev/
