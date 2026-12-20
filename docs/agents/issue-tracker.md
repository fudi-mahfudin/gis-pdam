# Issue tracker: local markdown

Issues and specs for this repo live as markdown files in `.scratch/`. **`.scratch/` is not committed.** It exists only in the main checkout on the maintainer's machine. A fresh worktree, CI or another machine will not have it. In that case, take scope from `docs/spec/slices.md` and say that issue status could not be updated.

## Layout

- `.scratch/pdam-mvp/`: the MVP build.
  - `spec.md`: a tracker summary of the spec. **`docs/spec/` wins wherever they differ.**
  - `issues/NN-<slug>.md`: one file per slice.
- `.scratch/pdam-webgis/`: planning history (the `map.md` and closed decision tickets). Read-only; it is not needed to build.

## Issue numbers are not slice IDs

Issue files are numbered `01`–`19` in build order. Slice IDs come from `docs/spec/slices.md` and include `S5a`/`S5b`, so the two numbers drift apart from S5 onward. For example, issue `05` is S5a, `06` is S5b and `07` is S6. Each issue file names its slice in the body ("Slice **S7** of the MVP spec"). Trust that line, not the file number.

## Conventions

- One feature per directory: `.scratch/<feature-slug>/`.
- Each feature has one spec, `.scratch/<feature-slug>/spec.md`.
- Implementation issues get one file per ticket, `.scratch/<feature-slug>/issues/<NN>-<slug>.md`, numbered from `01`. Never put several tickets in one combined file.
- Near the top of each issue:
  - `**Blocked by:** NN, NN` (or `None`). An issue is unblocked when every issue it lists is `done`.
  - `**Status:** <label>`, using a label from `triage-labels.md`.
- Acceptance criteria are a checklist (`- [ ]`). Tick each line when its test is green.
- Comments and conversation history are appended at the bottom of the file under a `## Comments` heading.
- Bugs and spec questions found while building get their own new issue in the same feature directory, with the next free number.

## When a skill says "publish to the issue tracker"

Create a new file under `.scratch/<feature-slug>/issues/`, creating the directory if needed.

## When a skill says "fetch the relevant ticket"

Read the file at the referenced path. The user will normally pass the path or the issue number directly.

## Picking up work

1. Scan `.scratch/pdam-mvp/issues/` for issues that are `ready-for-agent` and unblocked. The lowest number wins.
2. Set `**Status:** in-progress` and save before starting.
3. When the slice's acceptance lines and the Definition of Done pass, tick the checklist and set `**Status:** done`.

## Wayfinding operations

These are used by `/wayfinder`. The **map** is a file with one **child** file per ticket.

- **Map**: `.scratch/<effort>/map.md`, holding the Notes / Decisions-so-far / Fog body.
- **Child ticket**: `.scratch/<effort>/issues/NN-<slug>.md`, numbered from `01`, with the question in the body. A `Type:` line records the ticket type (`research`/`prototype`/`grilling`/`task`), and a `Status:` line records `claimed`/`resolved`.
- **Blocking**: a `Blocked by: NN, NN` line near the top. A ticket is unblocked when every file it lists is `resolved`.
- **Frontier**: scan `.scratch/<effort>/issues/` for files that are open, unblocked and unclaimed. The lowest number wins.
- **Claim**: set `Status: claimed` and save before any work.
- **Resolve**: append the answer under an `## Answer` heading and set `Status: resolved`. Then append a context pointer (gist + link) to Decisions-so-far in `map.md`.
