"""Standard 5-field cron schedule validator and human-readable English translator."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional

from developer_velocity_suite.tools._privacy import (
    atomic_write_text,
    has_control_chars,
    sanitize_url_and_ips,
    validate_safe_output_path,
)

MONTH_NAMES = {
    1: "January", 2: "February", 3: "March", 4: "April", 5: "May", 6: "June",
    7: "July", 8: "August", 9: "September", 10: "October", 11: "November", 12: "December"
}

DAY_NAMES = {
    0: "Sunday", 1: "Monday", 2: "Tuesday", 3: "Wednesday", 4: "Thursday", 5: "Friday", 6: "Saturday", 7: "Sunday"
}


def _describe_field(val: str, unit: str, names_map: Optional[Dict[int, str]] = None) -> str:
    """Format single cron field into English phrase."""
    if val == "*":
        return f"every {unit}"
    if val.startswith("*/"):
        step = val[2:]
        return f"every {step} {unit}s"
    if "," in val:
        parts = val.split(",")
        if names_map:
            named_parts = [names_map.get(int(p), p) if p.isdigit() else p for p in parts]
            return f"at {unit}s " + ", ".join(named_parts)
        return f"at {unit}s {', '.join(parts)}"
    if "/" in val and "-" in val:
        range_part, step = val.split("/", 1)
        return f"every {step} {unit}s {_describe_field(range_part, unit, names_map)}"
    if "-" in val:
        start, end = val.split("-", 1)
        if names_map and start.isdigit() and end.isdigit():
            start = names_map.get(int(start), start)
            end = names_map.get(int(end), end)
        return f"from {start} through {end}"
    if names_map and val.isdigit():
        return f"in {names_map.get(int(val), val)}"
    return f"at {unit} {val}"


def _validate_cron_field(val: str, min_v: int, max_v: int) -> bool:
    """Check if cron field component conforms to numeric boundaries."""
    if val == "*":
        return True
    if "," in val:
        return all(_validate_cron_field(p, min_v, max_v) for p in val.split(","))
    if "/" in val:
        range_part, step = val.split("/", 1)
        if not (step.isdigit() and 1 <= int(step) <= max(1, max_v)):
            return False
        if range_part == "*":
            return True
        if "-" in range_part:
            return _validate_cron_field(range_part, min_v, max_v)
        return False
    if "-" in val:
        parts = val.split("-", 1)
        return parts[0].isdigit() and parts[1].isdigit() and min_v <= int(parts[0]) <= int(parts[1]) <= max_v
    if val.isdigit():
        return min_v <= int(val) <= max_v
    return False


def execute_cron_expression_explainer(
    cron_expression: str,
    output_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Validate standard 5-field cron expression and generate natural English description.

    Args:
        cron_expression: 5-field cron string ('minute hour day month day_of_week').
        output_path: Optional destination to write JSON explanation report.

    Returns:
        Structured dictionary reporting validation status and human explanation.
    """
    if not isinstance(cron_expression, str) or has_control_chars(cron_expression):
        return {
            "status": "failed",
            "valid": False,
            "expression": "",
            "error": "Cron expression must be a clean string without control characters.",
            "explanation": None,
        }
    if output_path is not None:
        validate_safe_output_path(output_path, field_name="output_path")
    expr_clean = cron_expression.strip()
    fields = expr_clean.split()
    if len(fields) != 5:
        return {
            "status": "failed",
            "valid": False,
            "expression": expr_clean,
            "error": f"Invalid field count ({len(fields)} fields). Standard cron requires exactly 5 fields.",
            "explanation": None,
        }

    minute, hour, day_of_month, month, day_of_week = fields

    valid_min = _validate_cron_field(minute, 0, 59)
    valid_hour = _validate_cron_field(hour, 0, 23)
    valid_dom = _validate_cron_field(day_of_month, 1, 31)
    valid_month = _validate_cron_field(month, 1, 12)
    valid_dow = _validate_cron_field(day_of_week, 0, 7)

    is_valid = valid_min and valid_hour and valid_dom and valid_month and valid_dow
    if not is_valid:
        return {
            "status": "failed",
            "valid": False,
            "expression": cron_expression,
            "error": "Field value boundary violation detected.",
            "field_diagnostics": {
                "minute": valid_min,
                "hour": valid_hour,
                "day_of_month": valid_dom,
                "month": valid_month,
                "day_of_week": valid_dow,
            },
            "explanation": None,
        }

    # Generate English explanation
    desc_min = _describe_field(minute, "minute")
    desc_hour = _describe_field(hour, "hour")
    desc_dom = _describe_field(day_of_month, "day of month")
    desc_mon = _describe_field(month, "month", MONTH_NAMES)
    desc_dow = _describe_field(day_of_week, "day of week", DAY_NAMES)

    if expr_clean == "* * * * *":
        explanation = "Runs every single minute."
    elif expr_clean == "0 * * * *":
        explanation = "Runs at minute 0 of every hour."
    elif expr_clean == "0 0 * * *":
        explanation = "Runs once daily at midnight (00:00)."
    elif expr_clean == "0 0 * * 0":
        explanation = "Runs once weekly on Sunday at midnight (00:00)."
    else:
        explanation = f"Runs {desc_min}, {desc_hour}, {desc_dom}, {desc_mon}, and {desc_dow}."

    result = {
        "status": "success",
        "valid": True,
        "expression": expr_clean,
        "fields": {
            "minute": minute,
            "hour": hour,
            "day_of_month": day_of_month,
            "month": month,
            "day_of_week": day_of_week,
        },
        "explanation": explanation,
    }

    if output_path:
        atomic_write_text(output_path, json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    return result


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="Standard 5-field cron schedule validator and human-readable English translator."
    )
    parser.add_argument("--cron", "-c", default="* * * * *", help="5-field cron schedule string (e.g. '*/15 * * * *')")
    parser.add_argument("--output", "-o", help="Path to write JSON explanation report")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_cron_expression_explainer(
            cron_expression=args.cron,
            output_path=args.output,
        )
        if res["valid"]:
            print(f"Schedule '{res['expression']}': {res['explanation']}")
            return 0
        else:
            print(f"Invalid cron string: {res.get('error')}")
            return 1
    except Exception as exc:
        sys.stderr.write(f"Error: {sanitize_url_and_ips(str(exc))}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
