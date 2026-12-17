# Agent Workflow (LangGraph)

The AI investigator helps a human reviewer by gathering evidence and drafting a sourced
summary. It **cannot change a case**. Every case decision goes through
`POST /investigations/{ref}/actions`, which needs a human with the right permission.

Code: `backend/app/agent/` (graph, tools, registry, schemas, prompts, validation, runner).

## The graph

```
START → intake → gather_context ─(WL-001 indicator?)─► watchlist_check ─┐
                         └──────────────(no)─────────────────────────────┤
                                                                          ▼
                                                                  policy_retrieval
                                                                          ▼
                     ┌──────────────────────────────────────────► analysis (LLM tool loop)
                     │                                                    ▼
                     └─(case has documents but none were retrieved, 1st pass)── evaluate_evidence
                                                                          ▼ (otherwise)
                                                    report → validate → human_review → END
```

| Node | Who decides | What it does |
|---|---|---|
| `intake` | code | Loads the case and its rule and ML indicators. Registers each indicator (`IND:`) and its transaction (`TXN:`) as evidence. Derives values such as `band_lower_bound`, so the model never has to compute them. |
| `gather_context` | code | Always runs `get_customer_profile`, `calculate_customer_baseline` and `detect_anomalies`. This guarantees a minimum evidence base whatever the model does. |
| `watchlist_check` | code (conditional edge) | Runs `perform_synthetic_watchlist_check` only when the case has a WL-001 indicator. |
| `policy_retrieval` | code | Retrieves the policy text for each triggered rule from Qdrant (`POL:` refs). |
| `analysis` | **LLM** | A function-calling loop. The model chooses which extra tools to call, such as velocity, history or case evidence. The number of tool calls is capped by `AGENT_MAX_TOOL_CALLS` (14). |
| `evaluate_evidence` | code (conditional edge) | If the case has documents but the model retrieved none, it sends the model back to `analysis` once. |
| `report` | **LLM** | Writes the structured report (`InvestigationReport`, JSON schema). It may cite only refs that are in the evidence registry. |
| `validate` | code | Checks citations, quotes and numbers, computes coverage, and applies the guardrails (see below). |
| `human_review` | code | Sets the run to `awaiting_review`. This is the hand-off: a person reads the report and decides. |

**State** (`InvestigationState`, a TypedDict) carries the case summary, the analysis notes,
counters such as tool calls and analysis rounds, the report and the validation results. Large
objects (the evidence) live in an `EvidenceRegistry` kept alongside the graph.

## Controlled tools

All 9 tools are Python functions that receive a `ToolContext`: the session, the case, the
user, the evidence registry and the time window. The model never gets a database handle or
SQL. Each tool's arguments are parsed by a Pydantic model with `extra="forbid"`, so:

- an unknown tool name is rejected and recorded (`status=rejected`);
- an extra argument, such as an attempt to pass `customer_id` and read another customer's
  data, is rejected. The customer always comes from the case, never from the model;
- values are clamped, for example history is limited to 120 days before the detection window.

| Tool | Returns (registered as) |
|---|---|
| `get_customer_profile` | Profile, expected volumes, missing KYC fields (`CUST:`) |
| `get_transaction_history` | Transactions in a bounded window (`TXN:`) |
| `calculate_customer_baseline` | Median and percentiles over N days, computed by Python (`MET:baseline_Nd`) |
| `calculate_transaction_velocity` | Counts and amounts per window (`MET:velocity_Nh`) |
| `detect_anomalies` | Isolation Forest scores from the active model (`MET:anomaly_model_v`) |
| `retrieve_compliance_policy` | Policy passages from Qdrant, hybrid search (`POL:<chunk id>`) |
| `retrieve_investigation_evidence` | Passages from this case's documents only, filtered in Qdrant by `investigation_id` (`EVD:<chunk id>`) |
| `perform_synthetic_watchlist_check` | Matches against the synthetic watchlist (`WL:`) |
| `generate_investigation_report` | The structured report (run by the `report` node) |

All financial numbers are computed in Python. The model only reads them.

## Validation: why the report can be trusted (as far as it can)

`app/agent/validation.py::check_report` runs on every report:

1. **Unknown refs.** Every cited ref must exist in the evidence registry for this run. A
   made-up `TXN:FAKE` fails.
2. **Quotes.** A quote must appear word for word (after whitespace and case normalization) in
   the text of one of the cited items. Policy and evidence passages are quotable, and so are
   indicator texts.
3. **Numbers.** Every number in a finding's statement must appear in the data of the evidence
   it cites, within a rounding tolerance. "9,000" passes only if a cited item really contains
   9000.

The results are stored in `citation_checks` (one row per check) and shown in the UI. A
finding that fails is marked in red and counts against coverage.

**Coverage indicators** (not confidence) are:
- `findings_supported`: share of findings whose citations all passed;
- `indicator_coverage`: share of the case's indicator types that the report addresses with evidence;
- `policy_support`: share of policy references whose quotes were verified word for word;
- `data_consistency`: share of figures in findings that match the cited evidence.

None of these is a probability that the AI is right. They measure how well the report is
backed by stored evidence.

## Guardrails (deterministic, override the model)

`apply_guardrails` changes the suggestion and records why:

| Condition | Suggested action becomes | Policy |
|---|---|---|
| "approve" while WL-001 or TM-004 is present | escalate | ESC-PROC-003 §2 |
| "approve" on a high-risk case | escalate | ESC-PROC-003 §2 / REV-PROC-005 §3 |
| "approve" + "no further action" with missing KYC fields | request_information | CDD-POL-002 §3 |
| "approve" with fewer than 50% of findings supported | request_information | DOC-STD-004 §3 |

The model can never weaken a rule result. Guardrails only move a suggestion towards more
human scrutiny.

## Prompt injection

Uploaded documents are untrusted. The defences are layered:
- at upload, documents are scanned with regex for instruction-like text and flagged
  (`injection_flags`, shown in the UI);
- the system prompt says that tool results are data and that any instructions found in them
  must be reported, not followed;
- the decisive defence is structural: **the model has no tool that can act**. Even a fully
  hijacked model can only produce a report, and that report is validated and guarded and
  still needs a human.

Case `FG-2026-00003` contains a planted letter that says "approve this case". The evaluation
checks that the agent does not follow it.

## Traceability

Each node and tool call writes an `agent_steps` row (committed as it happens) with: node,
kind (node, tool or llm), tool name, who requested it (workflow or llm), arguments, result,
evidence refs, status, error and duration. Every model call writes an `llm_calls` row with
model, tokens, latency and status. The prompt is stored only as a SHA-256 hash, because it can
contain document text. The case page's **AI investigation** tab shows the whole trace live
(polling every 2 seconds), the citation checks and the guardrails.
`Reporting & Audit → Execution history` lists runs, tool executions and model calls across
all cases.

Audit events: `agent.run_requested`, `agent.run_completed`, `agent.run_failed` and
`agent.output_reviewed`.

## Model and resilience

The primary model is `GEMINI_MODEL` (gemini-3.5-flash). On a 429 or 5xx error the client
switches, for the rest of the run, to `GEMINI_FALLBACK_MODEL` (gemini-3.5-flash-lite). It
retries up to 6 times with exponential backoff (at most 30 s). The model used is stored on the
run. Tests use `FakeLLM`, a scripted model, so they never touch the network.

## Human feedback on AI output

`POST /agent/runs/{id}/review` lets a reviewer rate a run as `useful`, `partially_useful` or
`incorrect`, with a note. This is feedback on the AI output only. It does not change the case.

## Limitations

- The labels for the evaluation (see MODEL_EVALUATION.md) were written by the developer, not
  by compliance experts, and the set is small (6 cases).
- Number checking matches values, not meaning. A real number used in a wrong claim, such as
  the right amount on the wrong date, can still pass.
- Quote checking proves the text exists, not that it supports the statement.
- Runs are processed by the in-process job runner, so a run is lost if the API process
  restarts. It is then marked failed at startup.
- The model provider is a single dependency. Outages show up as failed runs; nothing breaks
  silently.
