# Software Engineering Cognition

Closed-loop audit of engineering artifacts and multi-agent correction: record "why it was wrong this time, at which layer" and turn it into rules that can be automatically checked next time (E1–E5 contracts, reconciled by the cognition_gate gate).

## What is inside

- **13 conversational tools**: gate, executive_brief, cognition_map, harvest / harvest_promote, criteria_list / disposition_list, rulings_pending, consume_candidates, jr_latest, route_task, practice, selftest.
- **Cognition workbench**: sidebar entry "Engineering Cognition" → six views (loops overview, direction, practice, cognition, governance, capabilities). Long lists are paginated and searchable; counts drill down to the matching view; insight/lesson fields render minimal markdown. Read-only; never fakes green when data is missing (cached fallback shows an honest banner).
- **Runtime skill**: the packaged SKILL.md (methodology and criteria library) is registered as a DSH skill at install time.

## How to use

- In chat, ask for a health check (run the gate), a brief (one-screen summary), a retrospective (distill cognition), or list criteria / pending rulings.
- The workbench is read-only: it never mutates state or replaces gate rulings; when data is unavailable it shows guidance, never a fake green.

## Known limitations

- The workbench endpoint depends on the host webServer; when missing the panel degrades to guidance (fail-closed). After restart, a root-hint file and a disk cache provide stale-while-revalidate fallbacks, honestly labeled.
- The workbench shows the most recently active workspace root; it does not follow session switching.
- The skill is a static snapshot of the packaged SKILL.md at install time; engine updates ship with plugin versions.