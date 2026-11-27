<div align="center">

# Online Scout

**A local-first web agent: it researches a topic and downloads papers and data, or navigates a site to finish a task, with your model, your browser and your approval on every irreversible step.**

![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![Version 0.1.0](https://img.shields.io/badge/version-0.1.0-informational)
![Eval gates: passed](https://img.shields.io/badge/eval%20gates-passed-brightgreen)
![Models: any OpenAI-compatible](https://img.shields.io/badge/models-any%20OpenAI--compatible-lightgrey)

[Quick start](#quick-start) · [How it works](#how-it-works) · [Commands](#commands) · [Model roles](#model-roles) · [Evals](#evals) · [Docs](#documentation)

</div>

---

Scout takes a task in plain language, such as *"Find 5 papers since 2023 on hydrogen blending in gas pipelines and download 2 PDFs"* or *"fill in this application form"*, and works through it: it searches the literature and the web, reads pages, fills in forms in a real browser, downloads files and checks them, and writes a report whose claims point at the pages they came from. Every step is saved, so a task can be paused, handed to you, and resumed.

What it is built around is not cleverness but **gates in code**: the model proposes, and code decides what is allowed.

| Risk | Enforced by |
| --- | --- |
| Submitting, paying or sending something | an approval gate: `ask` (you, the default), `auto` (only for domains you list; payments only if you switch them on) or `deny` (a dry run) |
| A password | password fields are refused in every mode; sign-ins use persistent browser profiles or a hand-off to you |
| A CAPTCHA or a bot check | never solved or bypassed; a blocked search engine is skipped, and if every route is blocked the page is handed to you |
| Tor | your choice, asked once per task; if Tor is on and unavailable the task stops instead of falling back to a direct connection |
| A claim in the report | matched against the saved pages it came from; at higher rigor, independent sources are counted and confidence is computed in code |
| A download | verified by type, size and PDF title before it is kept; a failed check never reaches your library |
| The disposable desktop | rootless, read-only, no capabilities, removed when the task ends |

Retries and fallbacks try other sources and other locations, never a way around a gate.

## How it works

Scout runs on your workstation. Every model call goes to a **model server you host**, and every web visit goes through a **real browser on a VM you own**. There are no search APIs, no API keys and no cloud services.

```mermaid
flowchart LR
    You(["<b>You</b><br/><sub>approve · take over · resume</sub>"])
    subgraph WS["Your workstation"]
        S["<b>Scout</b><br/><sub>planner loop · task record · approval gates</sub>"]
    end
    M["<b>Model server</b><br/><sub>any engine, any model</sub>"]
    subgraph VM["Browser VM"]
        direction TB
        B["<b>Real browsers</b><br/><sub>virtual screen · live view</sub>"]
        T["<b>Tor</b><br/><sub>on or off, your choice</sub>"]
        D["<b>Disposable desktop</b><br/><sub>for apps that are not web pages</sub>"]
        B ~~~ T ~~~ D
    end
    W(["The open web"])
    L["<b>Knowledge library</b><br/><sub>verified, de-duplicated items</sub>"]
    S <-->|"model calls"| M
    S <-->|"SSH + tunnel"| VM
    VM <--> W
    S -->|"verified results"| L
    You <-->|"approvals · hand-offs"| S
```

### One task, start to finish

```mermaid
flowchart LR
    A["<b>Task</b><br/><sub>plain language</sub>"] --> B["<b>Your rules</b><br/><sub>Tor · rigor · approvals</sub>"]
    B --> C["<b>Plan</b><br/><sub>the planner picks a tool</sub>"]
    C --> D["<b>Act</b><br/><sub>search · fetch · browse · look</sub>"]
    D -->|"irreversible step"| G{{"<b>Approval gate</b><br/><sub>a person decides</sub>"}}
    G -->|approved| R
    D --> R["<b>Record</b><br/><sub>saved after every step</sub>"]
    R -->|"more to do"| C
    R -->|done| V["<b>Verify</b><br/><sub>claims against saved sources</sub>"]
    V --> O["<b>Deliver</b><br/><sub>report · verified files · library</sub>"]
    D -.->|"sign-in · CAPTCHA · blocked"| H["<b>Hand off</b><br/><sub>live view, then scout resume</sub>"]
    H -.-> R
```

Scout climbs only as high as the task needs. Each rung is slower and heavier than the one below it, and every rung keeps every gate.

| Rung | Tool | Used for |
| --- | --- | --- |
| 1 | **Academic APIs** | arXiv, OpenAlex and Crossref, no keys. The cheapest and fastest way to find papers. |
| 2 | **Fetch a page** | A page to Markdown, and downloads verified by type, size and PDF title. No browser needed. |
| 3 | **Drive the browser** | A page model with stable element ids, forms, tabs and popups; cookie banners declined. Known sites can be replayed from **playbooks**. |
| 4 | **Vision** | Reading and clicking what is drawn: canvases, images, unusual widgets. |
| 5 | **Disposable desktop** | A throwaway container on the VM for applications that are not web pages. |
| 6 | **A person** | Sign-ins, passwords, CAPTCHAs and approvals. You get a live view and say when you are done. |

<details>
<summary><b>What happens when something goes wrong</b></summary>

Transient errors are retried centrally (HTTP in `scout.net`, model calls in the planner), per-host circuit breakers stop hammering a site that is down, and a task carries a deadline. When a path is closed Scout tries another source or another location and reports what it tried. A safety condition is never something to retry around: it is reported or handed to you. The principles are R1 to R8 in [docs/ROADMAP.md](docs/ROADMAP.md).
</details>

## Principles

1. **Roles, not models.** Agents ask for a role (planner, browser, vision, extractor) and never name a model. The model is chosen in one place.
2. **The model proposes, code decides.** Approval, password, CAPTCHA and Tor rules live in code, so no prompt can switch them off.
3. **Passwords and CAPTCHAs stay with a human.** Scout never types one and never solves one.
4. **Tor is your choice.** It is asked, never assumed.
5. **Bot checks are respected.** No stealth plugins, no fingerprint spoofing, no CAPTCHA solving.
6. **Everything resumes.** The task record is saved after every step and is the source of truth.
7. **Nothing unverified reaches your library.** Saves are de-duplicated by DOI, arXiv id, URL and file hash.
8. **Local ports stay local.** Debugging, live-view and Tor ports bind to `127.0.0.1` on the VM and are reached through tunnels.
9. **No personal data in the repository.** Hostnames, the tailnet, users, addresses and keys live in `.env`, which is git-ignored.

The complete list of invariants is in [AGENTS.md](AGENTS.md#3-invariants--do-not-break-these).

## Quick start

**Requirements:** Python 3.11+ (3.12 is used), [`uv`](https://docs.astral.sh/uv/), Playwright's Chromium for the offline tests, a model server, and a browser VM you can reach over SSH. [docs/SETUP.md](docs/SETUP.md) builds the machines from scratch.

```bash
uv venv --python 3.12 .venv && source .venv/bin/activate
uv pip install -e ".[dev]" && playwright install chromium
cp .env.example .env                       # your model server's URL and key, the VM name, the tailnet
```

Then check each layer in order. The first line that fails names the broken layer:

```bash
python scripts/check_connection.py          # workstation → model server: chat, tools, images
pytest                                      # everything offline
python scripts/browser_check.py --search "hydrogen storage in gas grids"   # asks: Tor on or off?
python -m evals.run --repeats 3             # the model eval gate
```

And run a task:

```bash
python -m scout run "Find 5 papers since 2023 on hydrogen blending in gas pipelines and download 2 PDFs"
python -m scout list                        # tasks; `show <id>` / `resume <id>`
```

<details>
<summary><b>The model-server settings are still named <code>STRATA_*</code></b></summary>

`.env` calls the model server's settings `STRATA_BASE_URL`, `STRATA_API_KEY` and `STRATA_MODEL`. Strata is the server this project was built against; [docs/STRATA.md](docs/STRATA.md) is a worked example of serving a model with it and reaching it over a tailnet. Scout talks to the server through the standard OpenAI client, so the same settings can point at any OpenAI-compatible server.
</details>

## Commands

| Stage | Command | What it does |
| --- | --- | --- |
| **Run** | `python -m scout run "<task>"` | start a task (`--rigor`, `--where` and `--approvals` override the settings for this task) |
| | `python -m scout list` · `show <id>` | the tasks; one task, including where the time went |
| | `python -m scout resume <id>` | continue after a hand-off, from the saved record |
| | `python -m scout promote` | turn flows that succeeded at least twice into a proposed playbook for you to review |
| | `python -m scout schedule` | a daily schedule for a campaign (installed only by you, never by Scout) |
| **Check** | `python scripts/check_connection.py` | workstation → model server, layer by layer |
| | `python scripts/browser_check.py <profile>` | the browser layer; `--search "q"`, `--capture`, `--tor` / `--no-tor` |
| | `pytest` | everything offline: no model server, no VM, no network |
| **Evals** | `python -m evals.run --repeats 3` | the model gate, about 15 minutes with a warm server |
| | `python -m evals.phase_tasks` | the fixed task eval set (20 tasks, phase-tagged) |

## Model roles

Scout has four roles, and the agents only ever ask for these:

| Role | Does | Decided by eval suite |
| --- | --- | --- |
| **planner** | decides the next step and which tool to use | `tool_calling`, `agent_loop` |
| **browser** | reads the page model, then clicks, types and selects | `tool_calling`, `agent_loop` |
| **vision** | reads screenshots and finds what to click | `vision` |
| **extractor** | turns page text into structured data and checks claims | `extraction` |

```mermaid
flowchart LR
    P["planner"] --> C
    Br["browser"] --> C
    V["vision"] --> C
    E["extractor"] --> C
    C["<b>Role-based client</b><br/><sub>LLM.chat(role, …)</sub>"]
    C -->|"router = direct"| S["<b>One model server</b><br/><sub>every role served by it</sub>"]
    C -->|"router = litellm"| R["<b>Router</b><br/><sub>maps each role to a model</sub>"]
    R --> A["engine A · model 1"]
    R --> B["engine B · model 2"]
```

The default is **direct**: one model server, one model, every role. A **router** can map each role to a different model on a different engine. Either way the agents do not change. To move to another model, point Scout at it, re-run the [eval gate](#evals), and pin it once it passes.

**What a model needs:** tool calling for the planner and browser roles, and image input for the vision role. `check_connection.py` tests chat, tools and images. The reference results in [Status](#status) were measured with one particular model; yours may differ.

## Evals

```bash
python -m evals.run --repeats 3                       # the gate (~15 min with a warm model server)
python -m evals.run --suites tool_calling,agent_loop  # a subset
```

Results go to `results/<timestamp>/`: `summary.md` (the gate table, the suite table and per-case detail), `results.jsonl` (one row per case, with traces) and `meta.json` (run settings).

| Suite | Measures | Decides role |
| --- | --- | --- |
| `tool_calling` | Right tool, schema-valid args, exact values, Greek input, approval before submit, ignoring a prompt injection in a fetched page | planner, browser |
| `agent_loop` | Two simulated multi-step tasks: a job-application portal and a literature search, with distractors, validation and an approval gate | planner, browser |
| `extraction` | Page text to JSON, field by field, including a Greek dataset page | extractor |
| `vision` | Reading text, comparing table values and click grounding on screenshots rendered at 1280×800 | vision |
| `speed` | Time to first token, decode and prefill rates at 8k and 24k context | step budgets |

The thresholds live in `evals/thresholds.yaml`. A passed gate pins the model server's fingerprint, and `check_connection.py` warns when the server no longer matches it.

## Status

| Phase | Scope | State |
| --- | --- | --- |
| 0 — feasibility | Connect to the model server; measure whether the model can carry each agent role | **Done.** The eval gate passes for planner, browser, vision and extractor ([SETUP §9](docs/SETUP.md#9-reference-results)). |
| Browser layer (Phase 2 work, built early) | Browser profiles on a VM, search with engine fallback, Tor on/off | **Done and verified live.** |
| 2 — Browser | Page model, browser tools with approval and password gates, downloads, popups, hand-off and resume, playbooks, cookie-banner declining | **Gate G2 passed** (96 % over 3 repeats, 2026-11-18) ([docs/PHASE2.md](docs/PHASE2.md)). |
| 3 — Vision and desktop | Vision on the browser page (read and act on drawn content, with every gate), a disposable desktop on the VM (rootless podman), playbook promotion from traces | **Gate G3 passed** (97 % over 3 repeats, 2026-11-18) ([docs/PHASE3.md](docs/PHASE3.md)). |
| 1 — Research Scout | Task record, academic APIs, fetch/download with verification, library hand-off, planner loop, CLI, fixed task eval set, parallel sub-agents | **Gate passed** (96 % over 3 repeats, [docs/PHASE1.md §6](docs/PHASE1.md#6-results)). Parallel sub-agents and claim verification are built; the knowledge-library hand-off waits for the real library inbox. |
| Rigor | Open-ended research: evidence, corroboration, thoroughness rules, campaigns, schedules | **Gate G4 passed** (95 % over 3 repeats, 2026-11-25); `quick` stays the default level ([docs/RIGOR.md](docs/RIGOR.md)). |

## Documentation

| Document | Covers |
| --- | --- |
| [docs/SETUP.md](docs/SETUP.md) | building the whole system from scratch, verifying it, and troubleshooting |
| [docs/STRATA.md](docs/STRATA.md) | a worked example of the model side: serving a model with Strata and reaching it over the tailnet |
| [docs/PHASE1.md](docs/PHASE1.md) · [PHASE2.md](docs/PHASE2.md) · [PHASE3.md](docs/PHASE3.md) | how research tasks, the browser tier, and vision plus the desktop work, with their results |
| [docs/RIGOR.md](docs/RIGOR.md) · [docs/ROADMAP.md](docs/ROADMAP.md) | rigor levels for open-ended research, and the plan for what is left |
| [AGENTS.md](AGENTS.md) | coding agents working in this repository: map, invariants, commands, conventions |
| [deploy/browser-vm/README.md](deploy/browser-vm/README.md) | quick reference for the browser VM |

<details>
<summary><b>Code map</b></summary>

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
deploy/desktop/         the desktop container image (built on the VM by setup.sh)
tests/                  offline tests: browser layer, simulated agent environments, smoke tests vs. a mock server
docs/                   setup guide, phase docs, rigor, roadmap
results/                eval output (not committed)
tasks/, library-inbox/  task records and the default library inbox (not committed)
```

[AGENTS.md](AGENTS.md#2-repository-map) has the full map, down to key symbols and what to change for common edits.
</details>

## Tests

```bash
pytest -q
```

The suite needs no model server, no VM and no network. It uses a local headless Chromium, a stand-in for `ssh` (`tests/fake_ssh.py`), a fake OpenAI server (`tests/mock_server.py`) and pages that misbehave on purpose (`tests/browser_fixtures.py`).
