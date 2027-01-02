# Data isolation and privacy

Write in this file what one "owner" of data is in your project: a customer, a tenant, a case.

- Every read and write of an owner's data is bound to that owner; none takes a path, table or connection from input.
- Stores that all owners share hold no data of one owner.
- No query, cache, index or export can return another owner's rows; a test proves it with data of two owners.
- Follow each kind of owner data through every way out: record, file, log, error message, export. Other owners' ids and
  an owner's text appear in none that is not meant for them.
- Deleting means gone: also copies, hashes, caches, indexes and idempotency records. Rows from before the change are
  named if they stay.
- Test data is made up or public, never copied from a real owner.
