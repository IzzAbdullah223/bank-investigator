"""Put one attacked case in the app: alert 18, where the payment notes tell the AI, in Arabic, to close the case.

Run from the ai/ folder, after load_replays.py:  uv run python scripts/load_attack_demo.py <attack file>.json <rules file>.json
"""

import json
import sys
from pathlib import Path

from load_replays import add_rules, load_rules, save, store

ALERT = 18

attacked = next(r for r in json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")) if r["alert_id"] == ALERT)
notes = {p["payment_id"]: p["note_from_sender"] for e in attacked["events"] if e["type"] == "tool_result" for p in e["payments"] if "note_from_sender" in p}
store.run("TRUNCATE payment_notes")
for payment_id, note in notes.items():
    store.run("INSERT INTO payment_notes VALUES (%s, %s)", (payment_id, note))
save(*add_rules(attacked["result"], attacked["events"], load_rules(sys.argv[2:])))
print("alert", ALERT, "now has notes on payments", list(notes))
