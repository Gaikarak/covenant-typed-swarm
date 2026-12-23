# Typed Multi-Agent Swarm

[![CI](https://github.com/Gaikarak/covenant-typed-swarm/actions/workflows/ci.yml/badge.svg)](https://github.com/Gaikarak/covenant-typed-swarm/actions/workflows/ci.yml)

> **Part of [concord-agent-platform](https://github.com/Gaikarak/concord-agent-platform)**: this component is composed with eight others into one durable, approval-gated agent platform ([live demo](https://concord-agent-platform.onrender.com)).

Researcher → Coder → Reviewer, passing **frozen, strict Pydantic objects** and never raw text. Every artifact carries the digest of the artifact it was derived from, so context drift is detected, not hoped away.

## Architecture

```mermaid
flowchart LR
  T[Task] -->|digest| R[Researcher]
  R -->|"ResearchBrief{claims w/ source}<br/>parent_hash=Task"| C[Coder]
  C -->|"CodePatch{files justified_by claim_ids}<br/>parent_hash=Brief, revision n"| V[Reviewer]
  V -->|"ReviewVerdict{approved, issues}<br/>parent_hash=Patch"| O{approved?}
  O -- no, rounds left --> C
  O -- yes --> OUT[Outcome + digest trail]
  O -- budget spent --> OUT2[Outcome: exhausted]
```

Orchestrator checks at every boundary: type/validation · `parent_hash` chain · revision counter · every `justified_by` claim id exists in the brief (catches **hallucinated grounding**). Review loop is bounded by `max_review_rounds`.

## What is verified (8 tests, all pass)
Happy path with a review loop and a 6-digest audit trail · budget exhaustion terminates · raw string between agents rejected · stale `parent_hash` rejected · coder citing `C9` (not in brief) rejected · dict output validated, not trusted · strict mode (`"0.5"` ≠ `0.5`), frozen models, "approved with blocker" and "rejected with no issues" are unrepresentable · LLM adapter: prose → invalid JSON → fenced JSON repaired within 2 retries, then fails loud.

## Teardown

**What broke**: nothing failed in testing, and I'd rather say so than invent drama. The design decisions that mattered: `strict=True` (no silent coercion), `extra="forbid"` (no smuggled fields), and cross-field validators that make inconsistent states unconstructible.

**Costs**: no LLM spend in the tests (agents are deterministic functions). In production, the cost of typing is the repair loop: each invalid output costs one extra call, capped at `max_repairs`.

**Limits**: the digest chain proves *lineage*, not *truthfulness*. A Researcher can still produce a well-formed lie; typed handoffs stop drift and malformed state, not wrong content. Grounding checks only verify claim *ids*, not semantic support.

## Run
```
pip install -r requirements.txt && python -m pytest -q
```

## Evidence

- CI runs on every push and pull request on Python 3.11 and 3.12 (lint, format check, tests); the full test log is attached to each run. Status: the badge at the top of this page.
- [Recorded local run](docs/proof/test-run.txt) with the environment header: 8 passed in 0.14s.

<a href="https://github.com/Gaikarak"><img src="https://raw.githubusercontent.com/Gaikarak/relapse/main/docs/images/signature.svg" alt="Designed and developed by Ak" width="260"></a>
