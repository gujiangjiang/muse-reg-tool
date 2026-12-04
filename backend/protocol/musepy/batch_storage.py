"""CLI result files and tried-address persistence."""
import json
import os
from datetime import datetime, timezone


def utc_stamp():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _save_record(self, rec):
    path = os.path.join(self.output_dir, rec["email"] + ".json")
    with self._storage_lk:
        previous = {}
        try:
            with open(path, encoding="utf-8") as stream:
                previous = json.load(stream)
        except (OSError, ValueError):
            previous = {}
        merged = {**previous, **rec}
        for key in ("registered", "own_code"):
            if previous.get(key) and not rec.get(key):
                merged[key] = previous[key]
        if previous.get("status") == "redeemed":
            merged["status"] = "redeemed"
        merged["updated_at"] = utc_stamp()
        with open(path, "w", encoding="utf-8") as stream:
            json.dump(merged, stream, ensure_ascii=False, indent=2)


def _stamp_tried(self, email):
    with self._storage_lk:
        self._tried.add(email)
        if self.tried_file:
            with open(self.tried_file, "a", encoding="utf-8") as stream:
                stream.write(email + "\n")
