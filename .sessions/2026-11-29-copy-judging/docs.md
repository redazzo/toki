# Docs ledger

Every change a durable doc must reflect, logged by the session that made it. Close-out
works through this file; nothing here may be left `open` when the folder is deleted.

Status values: `done` (the doc was changed in that session), `open` (still to do; say who
does it), `none` (checked; no doc needs it, and why).

## Changes

| Session | What changed | Doc that owns it | Status |
|---|---|---|---|
| S1 | Verdict cache keyed by `Config.verdict_cache_version` (version + prompt, backend, model, effort, ranges source) | `docs/reference/configuration.md` "Versions"; pipeline reference (stage 5, stage 7, `Store` port, `verdicts` table) | done |
| S1 | N4 and stage 5 of the spec amended: the cache key includes the judge's identity | the spec (N4, stage 5) | done |
| S1 | Backlog: "Cached verdicts are never evicted" states the new key; "The index does not record the settings that shaped it" gains the full-config digest (Q1 (b)); "Phase 0 experiment scripts no longer find their judged stores" notes old stores are keyed by plain version | `docs/backlog.md` | done |
| S1 | Upgrading drops every cached verdict once (old rows miss and are re-judged; a check may hit the time budget) | `docs/guides/upgrading-yotadiff.md` step 5 (PR #30 review) | done |
| S1 | What the judge identity leaves out (request text, schema, allowed verdicts ride on `prompt_version`; aliases, snapshots); key is a JSON list | `docs/reference/configuration.md` "Versions" | done |
| S1 | Verdict cache keyed by name and judge settings | `docs/guides/changing-the-configuration.md` step 1 | done |

## Renames and removals

Old names that docs may still use. Close-out greps `docs/` and CLAUDE.md for each one.

| Session | Old name | New name, or "removed" |
|---|---|---|
| S1 | `Store.put_verdict`/`get_verdict` parameters `pair_fingerprint`, `config_version` | `verdict_key`, `cache_version` (the table's columns keep their names) |
| S1 | `cached_judged_check.attach(pairs, verdicts, version)` | `attach(pairs, verdicts, config)` |

## For close-out

- **Record:** S1: the verdict cache now keys on the judge's identity (Q1 (a)); existing cached verdicts are re-judged once after the upgrade. Three suppress tests had looked verdicts up by the pair fingerprint rather than the verdict key, so they passed without testing the cache; fixed.
- **Backlog:**
- **ADR candidates:** S8 (Q8 windows, Q11 hashing). S1 amended N4's key, but under the rule N4 already stated; no ADR needed (a guard, not a new decision).
