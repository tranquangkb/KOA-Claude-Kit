# Rules for every reviewer

1. Go through every item of your checklist and every rule of the task brief. An item that does not apply needs no issue.
2. Try to break each rule: a value just beyond a limit or a list, the same data on another route or in another form
   (nested, encoded, cut off), and normal input that the rule would stop by mistake.
3. Problems with one cause are one issue. Report nothing that a formatter or linter reports, and no matters of taste.
4. Severity: **high** = a must-rule of the project is broken, the brief is not met, or a likely bug; **medium** = it
   works but will cause trouble; **low** = the rest. Any high issue means FAIL.
5. A known limit that the project's decisions already leave to a person is a low issue that starts with
   `For a person:`. A limit that this change itself writes down excuses nothing: rate it like any other problem.
6. Never ask for a gate, a threshold or a test to be relaxed. If one looks wrong, say so as `For a person:`.
7. Do not soften an issue to reach PASS. A person decides; your answer is advice.
