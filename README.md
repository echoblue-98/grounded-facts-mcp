# Grounded Facts MCP

A local, read-only MCP server that exposes computed facts and the rows behind them, built for clients who need their data kept on-site.

Code computes every number. The server only hands those facts out, with the rule that produced each one and the masked rows anyone can use to check it. The data is fully synthetic.

## Design

| Guardrail | How it's enforced |
|---|---|
| Local only | Runs over stdio. Opens no network port. |
| Read-only | Three tools, all marked read-only. Nothing writes, deletes or sends. |
| Least privilege | Tools return computed facts and selected columns, never the raw file. |
| Masking at the boundary | Employee names are dropped before anything leaves the process. |
| Every call logged | Append-only `logs/calls.jsonl`: time, tool, arguments, SHA-256 of the result. |
| Facts trace to rows | Each fact carries its rule, as-of date, counted row IDs and excluded rows with a reason. |

## Tools

| Tool | Returns |
|---|---|
| `list_facts(kind)` | Fact IDs with a one-line summary. Kinds: overall, channel, competitor, role, region. |
| `get_fact(fact_id)` | Value, rule, as-of date, rows counted and excluded. Unknown IDs are refused. |
| `get_rows_for_fact(fact_id, limit)` | The masked rows behind a fact, capped at 50, plus excluded rows and why. |

**Rule:** a hire counts as retained if still employed 90 days after hire, as of 2026-09-30. Hires under 90 days old are too new to judge. Records with a termination date before the hire date are undatable. Both are excluded.

## Run it

```
pip install -r requirements.txt
python client_test.py
```

`client_test.py` starts the server, calls every tool, and checks 12 things, including:

- the Referral fact recounts exactly from the rows the server returned
- no employee name appears anywhere in the output
- a planted bad record (termination before hire) is excluded as undatable
- unknown fact IDs are refused, not invented
- **negative control:** a planted fact that is off by one is rejected by the same traceability check, so a passing result means something
- every call is logged

Expected output ends with `12 of 12 checks passed`.

## Files

- `facts.py`: deterministic fact engine (no model involved)
- `server.py`: the MCP server
- `client_test.py`: end-to-end test
- `make_data.py`: regenerates the synthetic dataset
- `data/hires_SYNTHETIC.csv`: 140 synthetic hires, one planted bad record

## Next

1. A write tool (export a report) behind a human approval gate
2. A local model as the client, so questions are answered only from these facts
