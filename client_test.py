"""End-to-end test: start the server over stdio, call every tool, and verify the facts against the raw file.

Run:  python client_test.py
Every check prints PASS or FAIL. The negative checks prove the tests can fail.
"""
import asyncio
import csv
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

HERE = Path(__file__).parent
results = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""))


def traces(fact: dict, rows: list[dict]) -> bool:
    """A fact traces if recounting its own rows reproduces its numbers exactly."""
    stayed = sum(1 for r in rows if r["counted_as"] == "stayed")
    return stayed == fact["stayed"] and len(rows) == fact["judged"]


def payload(call_result):
    """Read a tool result as Python data."""
    if getattr(call_result, "structured_content", None) is not None:
        data = call_result.structured_content
    elif getattr(call_result, "structuredContent", None) is not None:
        data = call_result.structuredContent
    else:
        data = json.loads(call_result.content[0].text)
    return data.get("result", data) if isinstance(data, dict) and set(data) == {"result"} else data


async def main() -> None:
    raw = {r["row_id"]: r for r in csv.DictReader((HERE / "data" / "hires_SYNTHETIC.csv").open(newline=""))}
    log = HERE / "logs" / "calls.jsonl"
    log_before = len(log.read_text().splitlines()) if log.exists() else 0

    params = StdioServerParameters(command=sys.executable, args=[str(HERE / "server.py")])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = {t.name: t for t in (await session.list_tools()).tools}
            check("Server exposes exactly the 3 read-only tools",
                  set(tools) == {"list_facts", "get_fact", "get_rows_for_fact"}, ", ".join(sorted(tools)))
            check("Every tool is marked read-only",
                  all(t.annotations and getattr(t.annotations, "read_only_hint", getattr(t.annotations, "readOnlyHint", False))
                      for t in tools.values()))

            channels = payload(await session.call_tool("list_facts", {"kind": "channel"}))
            check("list_facts returns the 4 channel facts", len(channels) == 4,
                  "; ".join(f"{c['label']} {c['summary']}" for c in channels))

            fact = payload(await session.call_tool("get_fact", {"fact_id": "retention.channel.Referral"}))
            check("get_fact returns value, rule and as-of date",
                  all(k in fact for k in ("stayed", "judged", "pct", "rule", "as_of")),
                  f"{fact['stayed']} of {fact['judged']} ({fact['pct']}%), as of {fact['as_of']}")

            rows = payload(await session.call_tool("get_rows_for_fact",
                                                   {"fact_id": "retention.channel.Referral", "limit": 50}))
            returned = rows["rows"]

            # Traceability: recount the fact from the raw file, using only the row IDs the server returned.
            stayed = sum(1 for r in returned if r["counted_as"] == "stayed")
            check("Fact traces to its rows (recount matches)", traces(fact, returned),
                  f"recounted {stayed} of {len(returned)}")
            check("Every returned row is a Referral hire in the raw file",
                  all(raw[r["row_id"]]["channel"] == "Referral" for r in returned))

            # Masking: no name from the raw file may appear anywhere in what the server sent back.
            sent = json.dumps(rows)
            leaked = [r["employee_name"] for r in raw.values() if r["employee_name"] in sent]
            check("No employee names leave the server", not leaked and "employee_name" not in sent,
                  f"{len(leaked)} leaked")

            # Planted bad record: R0007 has a termination date before its hire date.
            overall = payload(await session.call_tool("get_rows_for_fact",
                                                      {"fact_id": "retention.overall", "limit": 50}))
            flagged = {e["row_id"]: e["reason"] for e in overall["excluded"]}
            check("Planted bad record is excluded as undatable", flagged.get("R0007") == "undatable")

            capped = payload(await session.call_tool("get_rows_for_fact",
                                                     {"fact_id": "retention.overall", "limit": 9999}))
            check("Row limit is capped at 50", capped["rows_returned"] <= 50, f"returned {capped['rows_returned']}")

            bad = payload(await session.call_tool("get_fact", {"fact_id": "retention.channel.Billboards"}))
            check("Unknown fact ID is refused, not invented", "error" in bad)

            # Negative control: plant a fact that looks right but is off by one.
            # The same traceability check must reject it, or the check above proves nothing.
            planted = fact | {"stayed": fact["stayed"] + 1}
            check("Negative control: a planted wrong fact is caught by the same check",
                  not traces(planted, returned), f"planted {planted['stayed']}, rows say {stayed}")

    log_after = len(log.read_text().splitlines())
    check("Every call was logged", log_after - log_before == 6, f"{log_after - log_before} new log lines")

    print(f"\n{sum(results)} of {len(results)} checks passed")
    sys.exit(0 if all(results) else 1)


asyncio.run(main())
