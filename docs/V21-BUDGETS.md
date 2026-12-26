# Action budgets and unfinished research

Scout checks the step and time budgets before each tool call in both standard and [team mode](V21.md).
A model can propose more work in one response than Scout is allowed to perform.

For example, if the planner requests five saves with two steps left, Scout can try the first two.
The other three get a `NOT RUN` reply each. If they contain usable identifiers, Scout keeps them as
**unfiled candidates**. They contribute nothing to verified results, campaign progress or library counts.

## Team worker budget

With `--team`, the parent can spend **six worker attempts over the entire task**.
The parent reserves one attempt for each assignment it accepts, including a request
from a worker to recruit a colleague. A retry needs another attempt. Scout saves the
reservation before work starts and keeps it if the worker fails or the run stops.
This keeps a restart from spending the same allowance twice.

Suppose a parent assigns four questions and has two attempts left.

| What happens next | Attempts left | What the parent can do |
| --- | ---: | --- |
| The parent assigns two more questions | 0 | Investigate directly and finish |
| One of the first four workers needs a retry | 1 | Allow one recruit or retry, or continue directly |
| A worker waits for a source or picks up an open question | 2 | Keep both attempts for later work |

Each row starts from the same four assignments. A new split requires at least two
independent questions. If the parent asks for five with two attempts left, Scout
takes the first two valid questions in order and reports which ones it declined.
With only one attempt left, Scout stops offering new splits. Active workers keep
their own remaining steps. A refused assignment costs no worker attempt. The tool
call requesting it still counts against the caller's step limit.

The allowance carries across resumes, job restarts and campaign sessions. It limits
delegated work. A task's elapsed time and token use still depend on the research,
model speed and retries. Standard mode keeps its existing splitting behavior.

## What a limit means

- A parent pays one step for `research_subtasks`. Each child has its own step limit and runs within the
  time the parent can spare. The parent reserves time to summarize. An eligible failed child can retry
  once if the applicable budget permits. Each started attempt has a separate record.
- Each recorded approval uses a step. An action needing an internal approval must have room for both
  that decision and the enclosing step. If an action uses the last available step and needs a person,
  Scout preserves the handoff without charging an extra step.
- A wall deadline stops admission of new work, including a queued call waiting for a worker.
  Scout checks again before browser and desktop input. An approval received after cancellation
  stays in the task audit trail and cannot authorize the action. Cleanup can still release held keys.
  A call already underway can take time to finish or clean up. Closing reports, session notes and
  verification can also take time. The configured minutes do not guarantee a process exit time.
- A stop or stall prevents new library publication. If a transaction has already begun, the result can
  be unknown until the library recovers. Inspect the inbox before retrying or claiming a file was saved.

Regular planner turns receive a transient remaining-step reminder near the end of the prompt.
It leaves the system prompt and saved conversation intact. Closing turns and finish-only retries omit it.

## Inspect and resume

Use the parent task ID from `python -m scout list`.

```bash
python -m scout show TASK_ID
python -m scout team TASK_ID --json
python -m scout library manifest --task TASK_ID --json
```

`show` lists candidates and the number dropped. The team snapshot reports the retained count.
The [library manifest](EXTENDING.md#inspect-the-library-inbox-offline) inventories filed items.
A deferred request for an attachment remains open after a metadata-only save.

When an operator resumes an eligible task, the planner gets candidates as quoted, untrusted data.
It must check the source again and decide whether to pursue each lead. Scout never automatically
replays skipped calls. Campaign compaction and child retries carry the candidates forward.
An old record with no candidates needs no migration.

## Record format and recovery

[deferred.py](../scout/deferred.py) owns the optional `state.deferred_candidates` field.
This example shows a skipped request for a file.

```json
{
  "items": [
    {
      "tool": "save_to_library",
      "reason": "step-cap",
      "status": "unfiled",
      "title": "Example article",
      "doi": "10.1234/example",
      "kind": "paper",
      "needs_file": true
    }
  ],
  "count": 1,
  "dropped": 0
}
```

- Only saves and downloads skipped for `step-cap` or `wall` qualify. Each needs a surviving title,
  DOI or arXiv identifier. Scout omits URL arguments, file paths, free-form notes and credentials.
  A merged candidate can carry a short source reference to a child.
- Scout checks identifiers before titles. Without strong identifiers, it uses normalized Unicode titles.
  A file request stays open if the attachment is missing, empty, a symlink or an invalid path.
  A sibling's filing frees a place before the 50-candidate limit applies. Scout keeps up to 50
  sets of short identifier hashes in `recent_drops` so repeated overflow within that window only increments `dropped` once.
- Scout records future call IDs and names with safe placeholders. Each skipped call gets an adjacent
  reply before any queued images or reminders. The record is saved before the closing model turn.
  Calls after a finish, handoff or route outage get replies without creating budget candidates.

## Offline verification

From the checkout with the virtual environment active, run the focused tests followed by the full suite.

```bash
python -m pytest -q tests/test_v21_*.py
python -m pytest -q
```

The [live comparison](V21-EVAL.md) measures model behavior separately.
