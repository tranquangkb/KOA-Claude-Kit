## Module structure
- Packages by feature: `com.example.app.order`, with `api` (controllers, DTOs), `domain` (entities, logic),
  `infra` (repositories, clients).
- `domain` does not depend on frameworks or `infra`; enforce it with an ArchUnit test (layeredArchitecture) that runs
  with the normal tests.
- Constructor injection; `final` fields.

## Style (Google Java Style)
- 2-space indent, lines ≤ 100 characters, no wildcard imports, one top-level class per file.
- Classes `UpperCamelCase`, methods and variables `lowerCamelCase`, constants `UPPER_SNAKE_CASE`, packages all lower case.
- Format with google-java-format or Spotless.

## Data and null
- Value objects are immutable `record`s; collections are returned empty, never `null`.
- `Optional` only as a return type, never as a field or parameter.

## Errors and logging
- No catch-all `catch (Exception e)`, no empty catch; project exceptions are unchecked and keep the cause.
- Log with SLF4J parameters `log.info("Order {} done", id)`, not string concatenation; never log personal data.

## Tests
- JUnit 5; test names state behaviour; AssertJ for readable assertions; integration tests separate from unit tests.

## Limits (GT-CLEAN runs PMD and CPD)
- Complexity ≤ 10, methods ≤ 50 lines, classes ≤ 500 lines; CPD reports no duplication.

## Avoid
- Mutable `static` state; inheritance deeper than 2 levels (prefer composition); "God" services spanning domains.

## Sources
- https://google.github.io/styleguide/javaguide.html
- https://www.archunit.org/userguide/html/000_Index.html
- https://pmd.github.io/
- https://maven.apache.org/plugins/maven-pmd-plugin/
