"""Deterministic fact engine. Code computes every fact and keeps the rows behind it.

No model touches these numbers. Each fact carries:
  - the rule that produced it
  - the as-of date
  - the exact row IDs it counted, and the rows it excluded with a reason
"""
import csv
from datetime import date
from pathlib import Path

DATA = Path(__file__).parent / "data" / "hires_SYNTHETIC.csv"
AS_OF = date(2026, 9, 30)
WINDOW_DAYS = 90
MIN_SAMPLE = 8  # below this, a group is "too small to call"

RULE = (
    f"A hire counts as retained if still employed {WINDOW_DAYS} days after hire. "
    f"Hires made fewer than {WINDOW_DAYS} days before the as-of date are too new to judge. "
    "Records with a termination date before the hire date are undatable. "
    "Both are excluded from the count."
)

GROUPINGS = {"channel": "channel", "competitor": "previous_employer", "role": "role", "region": "region"}


def load_rows(path: Path = DATA) -> list[dict]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def classify(row: dict) -> str:
    """Return 'stayed', 'left', 'too_new' or 'undatable' for one row."""
    hire = date.fromisoformat(row["hire_date"])
    term = date.fromisoformat(row["term_date"]) if row["term_date"] else None
    if term and term < hire:
        return "undatable"
    if (AS_OF - hire).days < WINDOW_DAYS:
        return "too_new"
    if term and (term - hire).days < WINDOW_DAYS:
        return "left"
    return "stayed"


def compute_facts(rows: list[dict] | None = None) -> dict[str, dict]:
    rows = rows if rows is not None else load_rows()
    status = {r["row_id"]: classify(r) for r in rows}
    facts: dict[str, dict] = {}

    def add(fact_id: str, label: str, members: list[dict]) -> None:
        judged = [r["row_id"] for r in members if status[r["row_id"]] in ("stayed", "left")]
        stayed = [rid for rid in judged if status[rid] == "stayed"]
        excluded = {r["row_id"]: status[r["row_id"]] for r in members
                    if status[r["row_id"]] in ("too_new", "undatable")}
        n = len(judged)
        facts[fact_id] = {
            "fact_id": fact_id,
            "label": label,
            "stayed": len(stayed),
            "judged": n,
            "pct": round(100 * len(stayed) / n) if n else None,
            "sample": "too_small_to_call" if n < MIN_SAMPLE else "ok",
            "rule": RULE,
            "as_of": AS_OF.isoformat(),
            "row_ids": judged,
            "stayed_row_ids": stayed,
            "excluded": excluded,
        }

    add("retention.overall", "All hires", rows)
    for kind, col in GROUPINGS.items():
        for value in sorted({r[col] for r in rows}):
            add(f"retention.{kind}.{value}", f"{kind.title()}: {value}", [r for r in rows if r[col] == value])
    return facts


if __name__ == "__main__":
    for f in compute_facts().values():
        print(f"{f['fact_id']:<45} {f['stayed']:>3} of {f['judged']:<3} ({f['pct']}%) {f['sample']}")
