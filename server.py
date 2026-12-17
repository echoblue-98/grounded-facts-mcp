"""Grounded Facts MCP server: a local, read-only door onto computed facts.

Design for clients who need their data kept on-site:
  - Local only: runs over stdio, opens no network port.
  - Read-only: every tool reads; none writes, deletes or sends.
  - Least privilege: tools return computed facts and masked rows, never the raw file.
  - Masking at the boundary: names never leave this process.
  - Every call is logged to an append-only file, with a hash of what was returned.
"""
import hashlib
import json
import sys
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

import facts as engine

LOG = Path(__file__).parent / "logs" / "calls.jsonl"
MAX_ROWS = 50
SAFE_COLUMNS = ["row_id", "role", "previous_employer", "region", "channel", "hire_date", "term_date"]
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)

ROWS = engine.load_rows()
ROWS_BY_ID = {r["row_id"]: r for r in ROWS}
FACTS = engine.compute_facts(ROWS)

mcp = MCPServer(
    "grounded-facts",
    instructions=(
        "Read-only access to computed retention facts. Every number comes from code, with its rule and rows. "
        "Quote facts exactly. Do not compute new numbers; if a fact you need is missing, say so."
    ),
)


def logged(fn):
    """Append one line per call: time, tool, arguments, and a SHA-256 of the result."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        result = fn(*args, **kwargs)
        LOG.parent.mkdir(exist_ok=True)
        entry = {
            "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "tool": fn.__name__,
            "args": kwargs,
            "result_sha256": hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest(),
        }
        with LOG.open("a") as f:
            f.write(json.dumps(entry) + "\n")
        print(f"[log] {fn.__name__} {kwargs}", file=sys.stderr)  # stdout is reserved for the protocol
        return result
    return wrapper


def mask(row: dict) -> dict:
    """Keep only the columns needed to verify a fact. Names are dropped, not hashed."""
    return {k: row[k] for k in SAFE_COLUMNS}


@mcp.tool(annotations=READ_ONLY)
@logged
def list_facts(kind: str = "") -> list[dict]:
    """List available facts. Optional kind: overall, channel, competitor, role or region."""
    return [
        {"fact_id": f["fact_id"], "label": f["label"], "summary": f"{f['stayed']} of {f['judged']} ({f['pct']}%)",
         "sample": f["sample"]}
        for f in FACTS.values()
        if not kind or f["fact_id"].split(".")[1] == kind
    ]


@mcp.tool(annotations=READ_ONLY)
@logged
def get_fact(fact_id: str) -> dict:
    """Return one computed fact: value, rule, as-of date and how many rows it counted."""
    f = FACTS.get(fact_id)
    if f is None:
        return {"error": f"Unknown fact_id '{fact_id}'. Use list_facts to see valid IDs."}
    return {k: v for k, v in f.items() if k not in ("row_ids", "stayed_row_ids", "excluded")} | {
        "rows_counted": len(f["row_ids"]),
        "rows_excluded": len(f["excluded"]),
    }


@mcp.tool(annotations=READ_ONLY)
@logged
def get_rows_for_fact(fact_id: str, limit: int = 25) -> dict:
    """Return the masked rows behind a fact so anyone can check it. Names are never returned."""
    f = FACTS.get(fact_id)
    if f is None:
        return {"error": f"Unknown fact_id '{fact_id}'. Use list_facts to see valid IDs."}
    limit = max(1, min(limit, MAX_ROWS))
    return {
        "fact_id": fact_id,
        "rule": f["rule"],
        "rows_counted": len(f["row_ids"]),
        "rows_returned": min(limit, len(f["row_ids"])),
        "rows": [mask(ROWS_BY_ID[rid]) | {"counted_as": "stayed" if rid in f["stayed_row_ids"] else "left"}
                 for rid in f["row_ids"][:limit]],
        "excluded": [{"row_id": rid, "reason": why} for rid, why in f["excluded"].items()],
    }


if __name__ == "__main__":
    mcp.run("stdio")
