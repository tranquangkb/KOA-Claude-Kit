## WCAG 2.2 level AA
- Every function works with the keyboard, has a visible focus outline and a sensible tab order.
- Images have `alt`; buttons and inputs have readable labels; prefer semantic HTML elements over ARIA.
- Text contrast at least 4.5:1; never use colour alone to carry information.
- Form errors say which field is wrong and how to fix it.

## Checks
- ESLint with `eslint-plugin-jsx-a11y`; main flows have Playwright tests tagged `@a11y` using `@axe-core/playwright` (GT-A11Y).

## Sources
- https://www.w3.org/TR/WCAG22/
- https://github.com/jsx-eslint/eslint-plugin-jsx-a11y
- https://playwright.dev/docs/accessibility-testing
