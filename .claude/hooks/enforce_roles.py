#!/usr/bin/env python3
"""PreToolUse hook: keeps each agent role inside the write scope declared in .claude/roles.yaml.

The role comes from the agent_type field Claude Code sends when the hook runs in a subagent or in a
session started with --agent (the orchestrator always runs claude -p --agent <role>). The environment variable
CPK_ROLE is used when there is no agent_type.

- No role (main session, a person is there): no role limits; protected paths are still blocked
  (here and in block_protected.py). Change with "enforce": {"main_session": "read_only"} in roles.yaml.
- A role in roles.yaml: may write only to the role's "write" paths and the shared "shared_write".
- A read_only role: may write nothing.
- A role not in roles.yaml (e.g. general-purpose): treated as read-only; change with
  "enforce": {"unknown_role": "allow"}.

Blocks Edit, Write, MultiEdit, NotebookEdit by file path, and works out where a Bash command writes:
> >> tee cp mv rm touch mkdir rmdir ln install truncate dd of= sed -i, following cd.
Writes through other programs (python -c, npm run, make, your own scripts...) cannot be seen here:
those commands must still be in the role's allow list, GT-SCOPE checks the branch, and the reviewer reads the diff.
A role with "targets_file" (e.g. pentester): every http(s) address in a Bash command must be a target in that file,
and production targets must have a valid approval.
Exit code 2 with a message on stderr blocks the call; Claude reads the reason.
"""
import json
import os
import pathlib
import re
import shlex
import sys
import tempfile

WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
HERE = pathlib.Path(__file__).resolve().parents[1]  # the .claude folder


def block(msg: str) -> None:
    print(f"Blocked by role: {msg} If a change outside the scope is needed, write a proposal in OPEN.md.", file=sys.stderr)
    sys.exit(2)


def load_roles(root: pathlib.Path) -> dict:
    for p in (root / ".claude/roles.yaml", HERE / "roles.yaml"):
        if p.exists():
            text = p.read_text(encoding="utf-8")
            try:
                import yaml  # type: ignore
                return yaml.safe_load(text) or {}
            except ImportError:
                return json.loads("\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#")))
    return {}


def glob_re(pattern: str) -> re.Pattern:
    """gitignore-style glob: ** matches several folder levels, * and ? never cross /."""
    out, i = "", 0
    while i < len(pattern):
        c = pattern[i]
        if pattern.startswith("**/", i):
            out += "(?:.*/)?"; i += 3; continue
        if pattern.startswith("**", i):
            out += ".*"; i += 2; continue
        out += "[^/]*" if c == "*" else "[^/]" if c == "?" else re.escape(c)
        i += 1
    return re.compile(out + r"\Z")


def repo_root(start: pathlib.Path) -> pathlib.Path | None:
    for d in [start, *start.parents]:
        if (d / ".git").exists():  # a worktree has a .git file, the main repo a .git folder
            return d
    return None


def rel_in_repo(path: str, cwd: pathlib.Path, root: pathlib.Path) -> str | None:
    p = pathlib.Path(os.path.expanduser(path))
    p = (p if p.is_absolute() else cwd / p).resolve()
    try:
        return p.relative_to(root).as_posix()
    except ValueError:
        return None


def bash_targets(cmd: str, cwd: pathlib.Path) -> list[tuple[str, pathlib.Path]]:
    """Work out the files a Bash command writes. Returns (path, working folder at that point).
    Redirect targets (> >> >| &> 2>) follow the folder after each cd. Raises ValueError when it cannot parse."""
    targets: list[tuple[str, pathlib.Path]] = []
    try:
        lex = shlex.shlex(cmd, posix=True, punctuation_chars=";&|()<>")
        lex.whitespace_split = True
        tokens = list(lex)
    except ValueError:
        raise ValueError("the command cannot be parsed")
    if "`" in cmd or "$(" in cmd or "<(" in cmd or ">(" in cmd:
        raise ValueError("the command uses command substitution ($(...), `...`, <(...))")
    # Split: ; && || | & ( ) end a command; > and < are redirects, the next token is a file.
    segs: list[list] = []
    cur: list = []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t and set(t) <= set(";&|()<>"):
            if ">" in t:
                nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
                if t.endswith("&") and (nxt.isdigit() or nxt == "-"):
                    i += 2; continue  # 2>&1: duplicates a stream, not a file
                if cur and cur[-1].isdigit():
                    cur.pop()  # stream number before > (2>file)
                cur.append(("REDIR", nxt))
                i += 2; continue
            if "<" in t:
                i += 2; continue  # reads from a file
            if cur:
                segs.append(cur)
            cur = []
        else:
            cur.append(t)
        i += 1
    if cur:
        segs.append(cur)
    here = cwd
    for seg in segs:
        targets += [(t[1], here) for t in seg if isinstance(t, tuple)]
        seg = [t for t in seg if not isinstance(t, tuple)]
        while seg and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", seg[0]):
            seg = seg[1:]
        if seg and seg[0] in ("sudo", "env", "command", "nohup", "time"):
            seg = seg[1:]
        if not seg:
            continue
        prog, args = pathlib.Path(seg[0]).name, seg[1:]
        files = [a for a in args if not a.startswith("-")]
        if prog in ("cd", "pushd") and files:
            if "$" in files[0]:
                raise ValueError("cd to a path with a variable")
            here = (here / os.path.expanduser(files[0])).resolve()
        elif prog in ("rm", "rmdir", "touch", "mkdir", "truncate", "shred", "unlink"):
            targets += [(f, here) for f in files]
        elif prog in ("cp", "mv", "ln", "install", "rsync") and files:
            t_flag = [args[i + 1] for i, a in enumerate(args[:-1]) if a in ("-t", "--target-directory")]
            targets += [(t_flag[0] if t_flag else files[-1], here)]
            if prog == "mv":
                targets += [(f, here) for f in files[:-1]]
        elif prog == "tee":
            targets += [(f, here) for f in files]
        elif prog == "dd":
            targets += [(a[3:], here) for a in args if a.startswith("of=")]
        elif prog in ("sed", "perl") and any(a == "-i" or a.startswith("-i") or a.startswith("--in-place") for a in args):
            # skip the expression (first non-flag argument, or after -e), the rest are files
            rest, skip = [], False
            for a in args:
                if skip:
                    skip = False; continue
                if a in ("-e", "--expression", "-f"):
                    skip = True; continue
                if not a.startswith("-"):
                    rest.append(a)
            has_e = any(a in ("-e", "--expression") for a in args)
            targets += [(f, here) for f in (rest if has_e else rest[1:])]
        elif prog == "git" and (any(a == "-c" or a.startswith(("--ext-diff", "--textconv", "--exec-path", "--git-dir",
                                                               "--work-tree")) for a in args)):
            targets.append(("*", here))  # changes git config or the programs git runs: counts as writing anywhere
        elif prog == "git" and any(a == "--output" or a.startswith("--output=") or a == "-o" for a in args):
            for j, a in enumerate(args):
                if a.startswith("--output="):
                    targets.append((a.split("=", 1)[1], here))
                elif a in ("--output", "-o") and j + 1 < len(args):
                    targets.append((args[j + 1], here))
        elif prog == "git" and args[:1] and args[0] in ("checkout", "restore", "rm", "mv", "clean", "reset", "stash"):
            if args[0] in ("clean", "reset", "stash"):
                targets.append(("*", here))  # touches many files: only an unrestricted role may
            else:
                after = args[args.index("--") + 1:] if "--" in args else [a for a in args[1:] if not a.startswith("-")]
                targets += [(f, here) for f in after]
    return targets


def check_targets(cmd: str, path: pathlib.Path, name: str) -> None:
    """Addresses in the command must be declared targets, with a valid approval for production."""
    import datetime as dt
    from urllib.parse import urlparse
    urls = re.findall(r"https?://[^\s'\"<>]+", cmd)
    if not urls:
        return
    try:
        allowed = load_roles_file(path).get("targets", [])
    except Exception:  # noqa: BLE001
        block(f"cannot read {path.name}, so role {name} may not call any address.")
    hosts = {}
    for t in allowed:
        ok = t.get("env") != "prod" or (t.get("approved_by") and t.get("expires", "") >= dt.date.today().isoformat())
        hosts[urlparse(t.get("url", "")).netloc.lower()] = ok
    for u in urls:
        h = urlparse(u).netloc.lower()
        if h not in hosts:
            block(f"{h} is not in {path.name}; role {name} may test declared targets only.")
        if not hosts[h]:
            block(f"{h} is production without a valid approval in {path.name}.")


def load_roles_file(p: pathlib.Path) -> dict:
    text = p.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore
        return yaml.safe_load(text) or {}
    except ImportError:
        return json.loads("\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#")))


def protected_list(root: pathlib.Path) -> list[str]:
    p = root / ".claude/protected-paths.txt"
    if not p.exists():
        p = HERE / "protected-paths.txt"
    if not p.exists():
        return []
    return [l.strip() for l in p.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]


def is_protected(rel: str, prot: list[str]) -> str:
    """The protected entry matching a path (relative to the repo root), or "" when none does."""
    import fnmatch
    for p in prot:
        if "*" in p:
            if fnmatch.fnmatch(rel, p) or fnmatch.fnmatch(rel.rsplit("/", 1)[-1], p):
                return p
        elif rel == p.rstrip("/") or rel.startswith(p if p.endswith("/") else p + "/") or rel == p:
            return p
    return ""


def main() -> None:
    try:
        _main()
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001  a failing hook blocks, never lets through
        block(f"hook enforce_roles failed ({type(e).__name__}: {e}); fix .claude/roles.yaml or the hook and try again.")


def _main() -> None:
    probe = os.environ.get("CPK_HOOK_PROBE")
    if probe:  # the orchestrator checks that the hook really ran in the claude -p call
        try:
            pathlib.Path(probe).touch()
        except OSError:
            pass
    try:
        data = json.load(sys.stdin)
    except Exception:  # noqa: BLE001
        block("cannot read the hook input.")
    tool = data.get("tool_name", "")
    inp = data.get("tool_input") or {}
    if tool not in WRITE_TOOLS and tool != "Bash":
        sys.exit(0)

    cwd = pathlib.Path(data.get("cwd") or os.getcwd()).resolve()
    root = repo_root(cwd) or pathlib.Path(os.environ.get("CLAUDE_PROJECT_DIR", cwd)).resolve()
    roles = load_roles(root)
    prot = protected_list(root)

    def guard_protected(paths: list[tuple[str, pathlib.Path]]) -> None:
        """Protected paths apply to every session, the main one too, and to writes through Bash."""
        for path, base in paths:
            if path in ("*", "/dev/null") or path.startswith("/dev/"):
                continue
            rel = rel_in_repo(path, base, root)
            hit = is_protected(rel, prot) if rel else ""
            if hit:
                block(f"{rel} is a protected path ({hit}).")

    if tool in WRITE_TOOLS:
        guard_protected([(inp.get("file_path") or inp.get("notebook_path") or "", cwd)])
    else:
        cmd = inp.get("command", "")
        try:
            guard_protected(bash_targets(cmd, cwd))
        except ValueError as e:
            # Cannot parse: if the command mentions a protected path, block (we cannot tell where it writes).
            names = [q.rstrip("/") for q in prot if "*" not in q]
            if any(n and n in cmd for n in names) and re.search(r">|\b(tee|cp|mv|rm|sed|dd|install|ln|truncate)\b", cmd):
                block(f"{e}, and the command mentions a protected path; write a simpler command.")
    if not roles:
        sys.exit(0)  # no roles.yaml yet: no role limits
    enforce = roles.get("enforce", {})
    role = (data.get("agent_type") or os.environ.get("CPK_ROLE") or "").split(":")[-1]
    agents = {a["name"]: a for a in roles.get("agents", [])}

    if not role:
        if enforce.get("main_session", "allow") != "read_only":
            sys.exit(0)
        ag = {"name": "main session", "read_only": True}
    elif role in agents:
        ag = agents[role]
    elif enforce.get("unknown_role", "read_only") == "allow":
        sys.exit(0)
    else:
        ag = {"name": role, "read_only": True}
        note = f"role '{role}' is not in .claude/roles.yaml, so it is read-only."
        if tool in WRITE_TOOLS:
            block(note)

    allowed = [] if ag.get("read_only") else list(dict.fromkeys(list(ag.get("write", [])) + list(roles.get("shared_write", []))))
    pats = [glob_re(p) for p in allowed]
    tmp = pathlib.Path(tempfile.gettempdir()).resolve()

    def check(path: str, base: pathlib.Path) -> None:
        if path == "*":
            if "**" not in allowed:
                block(f"role {ag['name']} may not run git commands that touch many files (clean, reset, stash).")
            return
        if path in ("/dev/null", "/dev/stdout", "/dev/stderr") or path.startswith("/dev/fd/"):
            return
        rel = rel_in_repo(path, base, root)
        if rel is None:
            full = pathlib.Path(os.path.expanduser(path))
            full = (full if full.is_absolute() else base / full).resolve()
            # Temp folders may be written, unless they are another repo (e.g. the main repo when in a worktree).
            if (full == tmp or tmp in full.parents) and repo_root(full.parent) is None:
                return
            block(f"{path} is outside the repo; role {ag['name']} may not write it.")
        if ag.get("read_only"):
            block(f"role {ag['name']} is read-only and may not write {rel}.")
        if not any(p.match(rel) for p in pats):
            block(f"role {ag['name']} may edit only {', '.join(allowed) or '(nothing)'}; {rel} is outside.")

    if tool in WRITE_TOOLS:
        path = inp.get("file_path") or inp.get("notebook_path") or ""
        if path:
            check(path, cwd)
        sys.exit(0)

    if ag.get("targets_file"):
        check_targets(inp.get("command", ""), root / ag["targets_file"], ag["name"])
    try:
        targets = bash_targets(inp.get("command", ""), cwd)
    except ValueError as e:
        block(f"{e}; write a simpler command.")
    for path, base in targets:
        check(path, base)
    sys.exit(0)


if __name__ == "__main__":
    main()
