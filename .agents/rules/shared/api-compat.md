# Rule: public surface compatibility

Consumers depend on specifics. Changing them is a breaking change, not a refactor.

- **Exit codes**: `0` clean, `1` audit threshold / lock held, `3` verify content problems,
  `4` verify structural problems. Never reuse or reorder them.
- **Pattern names** (`markup`, `ass-override`, `multilingual-cue`, …) appear in JSON reports and in
  downstream logs. Adding one is fine; renaming or removing one breaks dashboards.
- **JSON report shape**: top-level `files`, `files_with_issues`, `issue_counts`, and per-file
  `path`/`cues`/`lang`/`issues`. New keys may be added, existing ones may not change meaning.
- **CLI flags**: long-form flags are stable; positional order is stable.
- **HTTP endpoints**: `/health`, `/audit`, `/normalize`, `/verify`, `/split` — request/response shapes
  are additive-only. `/normalize` stays dry-by-default.
- Deprecations get one release of a warning before removal.
