#!/usr/bin/env python3
"""
Traverse the 3rd column (prompt) in collision_prompt_dataset_v2.xlsx,
focusing on car-vs-car collisions and excluding motorbike/bicycle/pedestrian.
"""

import argparse
import csv
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook


EXCLUDE_KEYWORDS = (
    "motorbike",
    "motorcycle",
    "bike",
    "bicycle",
    "cyclist",
    "pedestrian",
    "walker",
    "行人",
    "自行车",
    "摩托",
    "电动车",
)


def should_exclude(prompt: str) -> bool:
    text = (prompt or "").lower()
    return any(keyword in text for keyword in EXCLUDE_KEYWORDS)


def read_vehicle_vehicle_prompts(excel_path: Path):
    wb = load_workbook(excel_path, read_only=True, data_only=True)
    ws = wb.active

    header = [str(x).strip() if x is not None else "" for x in next(ws.iter_rows(min_row=1, max_row=1, values_only=True))]
    col_index = {name: i for i, name in enumerate(header)}
    required = ("category", "subtype", "prompt")
    missing = [k for k in required if k not in col_index]
    if missing:
        raise ValueError(f"Missing required columns: {missing}. Found columns: {header}")

    rows = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        category = str(row[col_index["category"]] or "").strip()
        subtype = str(row[col_index["subtype"]] or "").strip()
        prompt = str(row[col_index["prompt"]] or "").strip()
        if not prompt:
            continue
        if category != "vehicle_vehicle":
            continue
        if should_exclude(prompt):
            continue
        rows.append((category, subtype, prompt))
    return rows


def write_csv(rows, output_path: Path):
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["category", "subtype", "prompt"])
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(
        description="Filter Excel prompts to vehicle-vs-vehicle only (exclude motorbike/bicycle/pedestrian)."
    )
    script_dir = Path(__file__).resolve().parent
    parser.add_argument(
        "--excel",
        default=str(script_dir / "collision_prompt_dataset_v2.xlsx"),
        help="Path to input Excel file.",
    )
    parser.add_argument(
        "--output",
        default=str(script_dir / "vehicle_vehicle_prompts.csv"),
        help="Path to output CSV file.",
    )
    parser.add_argument(
        "--show-samples",
        type=int,
        default=10,
        help="How many sample prompts to print.",
    )
    args = parser.parse_args()

    excel_path = Path(args.excel)
    output_path = Path(args.output)

    rows = read_vehicle_vehicle_prompts(excel_path)
    write_csv(rows, output_path)

    subtype_counter = Counter(subtype for _, subtype, _ in rows)
    print(f"Input file: {excel_path}")
    print(f"Output file: {output_path}")
    print(f"Filtered prompt count: {len(rows)}")
    print("Subtype distribution:")
    for subtype, count in sorted(subtype_counter.items()):
        print(f"  - {subtype}: {count}")

    sample_n = max(0, args.show_samples)
    if sample_n > 0:
        print(f"\nSample prompts (first {sample_n}):")
        for i, (_, subtype, prompt) in enumerate(rows[:sample_n], start=1):
            print(f"{i:02d}. [{subtype}] {prompt}")


if __name__ == "__main__":
    main()
