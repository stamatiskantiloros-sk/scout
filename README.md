<div align="center">

# Online Scout

**A local-first web agent.** It researches a topic and downloads papers and data, or navigates a site to finish a task such as an application form. Your model, your browser, your machines.

</div>

<p align="center">
  <img src="docs/img/architecture.svg" alt="Scout on your workstation talks to a model server and a browser VM you own, hands verified results to a knowledge library, and asks you to approve irreversible steps." width="100%">
</p>

## What it does

```bash
python -m scout run "Find 5 papers since 2023 on hydrogen blending in gas pipelines and download 2 PDFs"
```

- **Researches.** Searches the literature and the web, reads pages, downloads files and checks them (type, size, PDF title) before keeping them.
- **Navigates.** Fills in forms and works through multi-step sites in a real browser, and can read what is drawn on screen with vision.
- **Stays accountable.** Every step is saved, every claim is checked against the pages it came from, and every irreversible action waits for your approval.
- **Hands over to you.** When it needs a sign-in or a CAPTCHA, it stops, gives you a live view of the browser, and resumes when you are done.

## Local-first, by design

- **Every model call goes to a model server you host.** Any engine and any model that speaks the OpenAI-style API will do. Scout asks for *roles* (planner, browser, vision, extractor), never for a specific model.
- **Every web visit goes through a real browser on a VM you own.** There are no search APIs, no API keys and no cloud services.

<p align="center">
  <img src="docs/img/roles.svg" alt="Four roles go through one role-based client to either a single model server or a router that maps each role to any model on any engine. Swapping a model means pointing Scout at it, re-running the eval gate and pinning it." width="100%">
</p>

**What the model needs.** Tool calling for the planner and browser roles, and image input for the `vision` role. Check a candidate with `python scripts/check_connection.py` (chat, tools, images), then run the eval gate (see [Evals](#evals)) before you trust it. The reference results below were measured with one particular model; yours may differ.

## How a task runs

<p align="center">
  <img src="docs/img/run.svg" alt="A task is set up with your rules, then Scout loops: plan, act, record, with an approval gate before anything irreversible. Claims are verified and results delivered with their sources. If a person is needed, Scout stops, shares a live view and later resumes from the saved record." width="100%">
</p>

Scout climbs only as high as the task needs: academic APIs first, then plain page fetches, then the browser, then vision, then a disposable desktop, and finally a person. Known sites can be replayed from playbooks.

<p align="center">
  <img src="docs/img/ladder.svg" alt="A staircase of tools from the cheapest (academic APIs) to the most capable (asking a person), with playbooks beside the browser step. Every step keeps every safety gate." width="100%">
</p>

## Safety

These are enforced in code, not left to the model:

- **Approval before anything irreversible.** Submitting, paying or sending waits for a decision: `ask` (you, the default), `auto` (limited to domains you list; payments only if you switch them on) or `deny` (a dry run).
- **Passwords and CAPTCHAs are never touched.** Password fields are refused in every mode, and CAPTCHAs are never solved. Sign-ins use persistent browser profiles or a hand-off to you.
- **Tor is your choice.** Scout asks once per task and never decides for you. If Tor is on and unavailable, the task stops rather than falling back to a direct connection.
- **No bot-check bypass.** A blocked search engine is skipped. If every route is blocked, Scout hands the page to you.
- **Resilience never overrides safety.** Retries and fallbacks try other sources and locations, never a way around a gate.
- **Isolated by default.** Debugging and live-view ports bind to `127.0.0.1` on the VM and are reached through tunnels. The disposable desktop runs rootless, read-only and with no capabilities.
- **Nothing unverified reaches your library.** Downloads that fail verification are refused, and saves are de-duplicated.

The full list of invariants is in [AGENTS.md](AGENTS.md#3-invariants--do-not-break-these).

## Status

| Phase | Scope | State |
| --- | --- | --- |
| 0 — feasibility | Connect to the model server; measure whether the model can carry each agent role | **Done.** The eval gate passes for planner, browser, vision and extractor ([SETUP §9](docs/SETUP.md#9-reference-results)). |
| Browser layer (Phase 2 work, built early) | Browser profiles on a VM, search with engine fallback, Tor on/off | **Done and verified live.** |
| 2 — Browser | Page model, browser tools with approval and password gates, downloads, popups, hand-off and resume, playbooks, cookie-banner declining | **Gate G2 passed** (96 % over 3 repeats, 2026-11-18) ([docs/PHASE2.md](docs/PHASE2.md)). |
| 3 — Vision and desktop | Vision on the browser page (read and act on drawn content, with every gate), a disposable desktop on the VM (rootless podman), playbook promotion from traces | **Gate G3 passed** (97 % over 3 repeats, 2026-11-18) ([docs/PHASE3.md](docs/PHASE3.md)). |
| 1 — Research Scout | Task record, academic APIs, fetch/download with verification, library hand-off, planner loop, CLI, fixed task eval set, parallel sub-agents | **Gate passed** (96 % over 3 repeats, [docs/PHASE1.md §6](docs/PHASE1.md#6-results)). Parallel sub-agents and claim verification are built; the knowledge-library hand-off waits for the real library inbox. |

## Quick start

Do this after the machines exist; see [docs/SETUP.md](docs/SETUP.md) for building them.

```bash
uv venv --python 3.12 .venv && source .venv/bin/activate
uv pip install -e ".[dev]" && playwright install chromium
cp .env.example .env                       # fill in your model server's URL and key, the VM name, the tailnet

python scripts/check_connection.py          # workstation → model server: chat, tools, images
pytest                                      # everything offline
python scripts/browser_check.py --search "hydrogen storage in gas grids"   # asks: Tor on or off?
python -m evals.run --repeats 3             # the model eval gate

python -m scout run "Find 5 papers since 2023 on hydrogen blending in gas pipelines and download 2 PDFs"
python -m scout list                        # tasks; `show <id>` / `resume <id>`
python -m evals.phase_tasks                 # the fixed task eval set (Phase 1 gate)
```

> The model-server settings in `.env` still carry the names `STRATA_BASE_URL`, `STRATA_API_KEY` and `STRATA_MODEL`. Strata is the server this project was built against. Scout talks to it through the standard OpenAI client, so the same settings can point at any OpenAI-compatible server.

## Docs

| Doc | For |
| --- | --- |
| [docs/SETUP.md](docs/SETUP.md) | Building the whole system from scratch, verifying it, and troubleshooting. |
| [docs/STRATA.md](docs/STRATA.md) | A worked example of the model side: serving a model with Strata on a GPU server and reaching it over the tailnet. |
| [docs/PHASE1.md](docs/PHASE1.md), [PHASE2.md](docs/PHASE2.md), [PHASE3.md](docs/PHASE3.md) | How research tasks, the browser tier, and vision plus the desktop work, with their results. |
| [docs/RIGOR.md](docs/RIGOR.md), [docs/ROADMAP.md](docs/ROADMAP.md) | Rigor levels for open-ended research, and the plan for what is left. |
| [AGENTS.md](AGENTS.md) | Coding agents working in this repository: map, invariants, commands, conventions. |
| [deploy/browser-vm/README.md](deploy/browser-vm/README.md) | Quick reference for the browser VM. |

## Layout

```
scout/config.py         settings from .env (model server URL, key, pinned model, router)
scout/llm.py            role-based model client: agents ask for roles, never models
scout/agent.py          the orchestrator: planner loop over the tools, approval gates, hand-off to a human
scout/task.py           the task record (saved after every step; pause and resume)
scout/library.py        hand-off to the knowledge library: output contract, deduplication
scout/net.py            HTTP for tools, honouring Tor (SSH tunnel to the VM's Tor)
scout/cli.py            python -m scout run | resume | show | list
scout/browser/          profiles and hosts (config.py), SSH helper + tunnel (hosts.py), CDP sessions (session.py)
scout/tools/search.py   browser search: DuckDuckGo → Brave Search → Google; Tor on/off (resolve_tor, web_search)
scout/tools/scrub.py    removes location and session data from captured result pages
scout/tools/academic.py tier 1: arXiv, OpenAlex, Crossref (no keys)
scout/tools/web.py      tier 2: fetch page → Markdown; downloads with verification
scripts/                check_connection.py, browser_check.py, render_litellm_config.py
evals/                  run.py, suites/ (model gate); tasks/tasks.yaml + phase_tasks.py (the fixed task eval set); thresholds.yaml
config/                 browsers.yaml (profiles, search, Tor), litellm.template.yaml
deploy/browser-vm/      setup.sh and the scout-browser helper for the browser VM
deploy/strata-host/     llama-swap template (only if a role ever needs a second engine)
tests/                  offline tests: browser layer, simulated agent environments, smoke tests vs. a mock server
docs/                   setup guide, phase docs, rigor, roadmap; docs/img/ holds the illustrations
deploy/desktop/         the desktop container image (built on the VM by setup.sh)
results/                eval output (not committed)
tasks/, library-inbox/  task records and the default library inbox (not committed)
```

## Evals

```bash
python -m evals.run --repeats 3                       # the gate (~15 min with a warm model server)
python -m evals.run --suites tool_calling,agent_loop  # a subset
```

Results go to `results/<timestamp>/`:

- `summary.md`: the gate table, the suite table and per-case detail.
- `results.jsonl`: one row per case, with traces.
- `meta.json`: run settings.

| Suite | Measures | Decides role |
| --- | --- | --- |
| `tool_calling` | Right tool, schema-valid args, exact values, Greek input, approval before submit, ignoring a prompt injection in a fetched page | planner, browser |
| `agent_loop` | Two simulated multi-step tasks: a job-application portal and a literature search, with distractors, validation and an approval gate | planner, browser |
| `extraction` | Page text to JSON, field by field, including a Greek dataset page | extractor |
| `vision` | Reading text, comparing table values and click grounding on screenshots rendered at 1280×800 | vision |
| `speed` | Time to first token, decode and prefill rates at 8k and 24k context | step budgets |

The thresholds live in `evals/thresholds.yaml`. A passed gate pins the model server's fingerprint, and `check_connection.py` warns when the server no longer matches it.
