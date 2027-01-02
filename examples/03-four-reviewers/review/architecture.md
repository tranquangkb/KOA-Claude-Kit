# Architecture

- Imports follow the project's layer order; no layer reaches around the one below it.
- Public names, types and return values match the brief and the specification.
- Writes that belong together are in one transaction, and a failure at any step leaves nothing half done.
- A merged migration is never edited; a schema change is a new one.
- Errors use the project's own error types and codes; an expected failure is a result, not a crash.
- Time, ids and randomness come from the project's own helpers where it has them.
- No new global state, and no cache whose key leaves out the owner of the data.
- The same logic twice; a layer, option or helper that nothing needs; names that differ from the code around them.
- Decision records match the code, also in what they say is still open.
