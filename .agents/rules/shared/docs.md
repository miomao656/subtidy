# Rule: documentation is part of done

A change is unfinished until the docs match it.

- New or changed CLI command/flag → `README.md` command table **and** the matching
  `.agents/skills/<skill>/SKILL.md` if the skill describes the flow.
- New pathology pattern → `README.md` pattern list + `audit.py` docstring.
- New design rule → `README.md` “Design rules”, with the incident that earned it.
- Changed invariant → `.agents/profile.md`.
- Update `AGENTS.md` only when the *entry points* for agents change (where things go, read-first order).
- Prefer examples that are copy-pasteable; every command shown must be one that works in this repo.
