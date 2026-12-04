"""Full registered-account rows; list projections intentionally remain separate."""
import json


def registered_record(row):
    result = dict(row)
    if result.get("extra_json"):
        try:
            result["extra"] = json.loads(result["extra_json"])
        except Exception:
            result["extra"] = {}
    else:
        result["extra"] = {}
    result.pop("extra_json", None)
    return result
