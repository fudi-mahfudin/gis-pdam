# Domain docs

This file covers how agents use the repo's domain documentation. The repo is **single-context**: one glossary and one ADR folder.

## Before exploring, read these

- **`GLOSSARY.md`** at the repo root, which holds the domain language.
- **`docs/adr/`**: read the ADRs that touch the area you are about to work in. ADRs 0001–0004 lock in the stack and the split of logic between layers.
- **`docs/spec/`** for what to build. Its reading order is in `docs/spec/README.md`.

## Use the glossary's vocabulary

When your output names a domain concept, use the term exactly as `GLOSSARY.md` defines it. That covers issue titles, identifiers, test names, hypotheses and UI text. Don't drift to the synonyms the glossary lists under _Avoid_.

A concept the glossary lacks is a signal. Either you are inventing language the project doesn't use (reconsider), or there is a real gap. Note a gap for `/domain-modeling` instead of coining a term in code.

## Flag ADR conflicts

If your output contradicts an existing ADR, say so explicitly instead of silently overriding it:

> _Contradicts ADR 0003 (network logic in PostGIS), but worth reopening because…_
