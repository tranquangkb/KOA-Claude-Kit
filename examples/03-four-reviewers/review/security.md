# Security

- Processes start from a list of arguments, never through a shell, with a time limit and a filtered environment.
- A path that comes from input is resolved and checked to be inside its allowed folder; links out of it are refused.
- Queries use bound parameters only.
- Input from outside has a limit on size, count, depth and time, checked before the work starts.
- Passwords, tokens, keys and confidential text never reach a log, an error message, a URL or a test file. A hash of a
  value that is easy to guess counts as the value.
- Every route checks who calls it and what they may see; what is not allowed is refused by default.
- Text that came from outside is shown as text, never as HTML or code.
- New dependencies are pinned, needed, and have a license the project accepts.
- No new network call, open port or download that the brief does not name.
