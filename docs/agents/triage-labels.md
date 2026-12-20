# Triage labels

The skills use five canonical triage roles. In this repo's local tracker a "label" is the value of the `**Status:**` line near the top of an issue file (see `issue-tracker.md`). Each issue has exactly one status at a time.

| Label in mattpocock/skills | Label in our tracker | Meaning                                  |
| -------------------------- | -------------------- | ---------------------------------------- |
| `needs-triage`             | `needs-triage`       | Maintainer needs to evaluate this issue  |
| `needs-info`               | `needs-info`         | Waiting on reporter for more information |
| `ready-for-agent`          | `ready-for-agent`    | Fully specified, ready for an AFK agent  |
| `ready-for-human`          | `ready-for-human`    | Requires human implementation            |
| `wontfix`                  | `wontfix`            | Will not be actioned                     |

Two progress labels follow `ready-for-agent` / `ready-for-human`:

| Label         | Meaning                                                                 |
| ------------- | ----------------------------------------------------------------------- |
| `in-progress` | An agent or human has started; set before any work begins              |
| `done`        | Acceptance lines and the Definition of Done pass; unblocks dependants  |

When a skill mentions a role (for example, "apply the AFK-ready triage label"), set `**Status:**` to the matching string from the first table.
