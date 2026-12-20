# PDAM Water Network Web GIS

Internal Web GIS for one PDAM. The repo layout is described in `docs/spec/architecture.md § Repo layout`.

## Before you build

- Read `docs/spec/README.md` first. It gives the reading order for the spec and the working rules (one slice per session, and what to do when the spec is silent).
- Use the domain terms in `GLOSSARY.md` and avoid the alternatives it lists.
- Network logic lives in `db/`, not in `api/` or `web/` (ADR 0003). If a task seems to need it elsewhere, stop and raise it.

## Before you open a PR or review one

- Check the change against `CODING_STANDARDS.md`.
- Run `just lint` and `just test`. Both must be green.

## Agent skills

### Issue tracker

Slices and bugs are tracked as local markdown in `.scratch/pdam-mvp/issues/`. See `docs/agents/issue-tracker.md`.

### Triage labels

The `**Status:**` line in each issue uses the five canonical triage roles plus `in-progress` and `done`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the root. See `docs/agents/domain.md`.
