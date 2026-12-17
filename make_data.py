"""Generate a fully synthetic hires dataset for the demo. No real people or companies."""
import csv, random
from datetime import date, timedelta
from pathlib import Path

random.seed(42)
AS_OF = date(2026, 9, 30)
FIRST = ["Avery","Jordan","Riley","Casey","Morgan","Quinn","Taylor","Drew","Rowan","Sage","Emery","Parker"]
LAST = ["Hale","Brook","Vance","Reyes","Lowe","Ortiz","Kim","Shaw","Nolan","Price","Ford","Lane"]
COMPETITORS = {"Cedar Ridge Care": 0.85, "Lakeview Hospice": 0.45, "Pinecrest Home Health": 0.70}
CHANNELS = {"Referral": 0.92, "Career Site": 0.76, "Job Board": 0.68, "Agency": 0.50}
ROLES = ["RN Case Manager", "LPN", "Hospice Aide"]
REGIONS = ["North", "Central", "South"]

rows = []
for i in range(1, 141):
    comp = random.choice(list(COMPETITORS))
    chan = random.choices(list(CHANNELS), weights=[2, 3, 5, 2])[0]
    hire = date(2024, 1, 1) + timedelta(days=random.randint(0, 970))
    p_stay = (COMPETITORS[comp] + CHANNELS[chan]) / 2
    term = ""
    if random.random() > p_stay:
        term = (hire + timedelta(days=random.randint(5, 85))).isoformat()
    elif random.random() < 0.15:
        term = (hire + timedelta(days=random.randint(120, 400))).isoformat()
    if term and date.fromisoformat(term) > AS_OF:
        term = ""
    rows.append({
        "row_id": f"R{i:04d}",
        "employee_name": f"{random.choice(FIRST)} {random.choice(LAST)}",
        "role": random.choice(ROLES),
        "previous_employer": comp,
        "region": random.choice(REGIONS),
        "channel": chan,
        "hire_date": hire.isoformat(),
        "term_date": term,
    })
# One planted bad record: termination before hire. It must be flagged, never counted.
rows[6]["hire_date"], rows[6]["term_date"] = "2025-05-10", "2025-03-02"

out = Path(__file__).parent / "data" / "hires_SYNTHETIC.csv"
out.parent.mkdir(exist_ok=True)
with out.open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=rows[0].keys())
    w.writeheader(); w.writerows(rows)
print(f"Wrote {len(rows)} synthetic rows to {out}")
