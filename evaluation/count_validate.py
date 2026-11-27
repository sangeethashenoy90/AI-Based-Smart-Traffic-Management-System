"""Compare manually reviewed approach totals with stored MySQL passages.

Manual JSON format: {"North": 12, "South": 9, "East": 4, "West": 7}
"""

import argparse
import json
from datetime import date
from pathlib import Path

from db.db_operations import get_passage_events
from evaluation.metrics import count_metrics


def validate_counts(start, end, manual_counts):
    rows = get_passage_events(start, end)
    measured = {approach: 0 for approach in ("North", "South", "East", "West")}
    for row in rows:
        if row["approach"] in measured:
            measured[row["approach"]] += 1
    result = count_metrics(manual_counts, measured)
    result["period"] = {"start": str(start), "end": str(end)}
    result["passage_records_used"] = len(rows)
    result["data_source"] = "MySQL vehicle_passages plus manually verified JSON counts"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", required=True, help="YYYY-MM-DD inclusive")
    parser.add_argument("--end", required=True, help="YYYY-MM-DD inclusive")
    parser.add_argument("--manual", required=True, help="Path to manual counts JSON")
    parser.add_argument("--output", default="")
    args = parser.parse_args()
    try:
        start, end = date.fromisoformat(args.start), date.fromisoformat(args.end)
    except ValueError as error:
        parser.error(str(error))
    if end < start or (end - start).days > 366:
        parser.error("end must be on/after start and the span cannot exceed 367 days")
    counts = json.loads(Path(args.manual).read_text(encoding="utf-8"))
    approaches = {"North", "South", "East", "West"}
    if not isinstance(counts, dict) or set(counts) != approaches or any(key not in approaches
                                           or isinstance(value, bool) or not isinstance(value, int) or value < 0
                                           for key, value in counts.items()):
        parser.error("manual counts must map valid approach names to non-negative integer counts")
    result = validate_counts(start, end, counts)
    output = json.dumps(result, indent=2)
    if args.output:
        Path(args.output).write_text(output + "\n", encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
