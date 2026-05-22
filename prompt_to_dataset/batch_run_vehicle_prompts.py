#!/usr/bin/env python3
"""
对 vehicle_vehicle_prompts.csv 每一行执行完整 main.py 流程（与子进程
`python main.py "<prompt>" --output <path>` 等价），输出写入 scenarios/batch_xxx。
支持 skip/limit 分批；不精简步骤。
"""

import argparse
import csv
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Tuple


def sanitize_filename(text: str, max_len: int = 55) -> str:
    safe = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in text)
    while "__" in safe:
        safe = safe.replace("__", "_")
    return safe.strip("_")[:max_len] or "prompt"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Batch-run prompts through main.py (full pipeline, no shortcuts)."
    )
    script_dir = Path(__file__).resolve().parent
    project_root = script_dir.parent
    parser.add_argument(
        "--csv",
        type=Path,
        default=script_dir / "vehicle_vehicle_prompts.csv",
        help="CSV 路径（需含 prompt 列）",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=project_root / "scenarios",
        help="输出根目录，默认项目根下 scenarios（批次为 scenarios/batch_xxx）",
    )
    parser.add_argument(
        "--run-name",
        type=str,
        default=None,
        help="本次批次子目录名；默认 batch_YYYYMMDD_HHMMSS",
    )
    parser.add_argument("--skip", type=int, default=0, help="跳过前 N 行（表头不算）")
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="本批最多处理多少行（便于分批）",
    )
    parser.add_argument(
        "--scene",
        action="store_true",
        help="传给 main.py 的 --scene（不采集数据）",
    )
    parser.add_argument(
        "--fail-fast",
        action="store_true",
        help="任一子进程失败则立刻退出本脚本",
    )
    parser.add_argument(
        "--strict-llm",
        action="store_true",
        help="传给 main.py：LLM 步骤失败则子进程 exit=1（额度用尽会被记为失败）",
    )
    args = parser.parse_args()

    csv_path: Path = args.csv
    if not csv_path.is_file():
        print(f"[ERROR] CSV 不存在: {csv_path}", file=sys.stderr)
        sys.exit(1)

    run_name = args.run_name or f"batch_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    batch_dir: Path = args.out_dir / run_name
    batch_dir.mkdir(parents=True, exist_ok=True)

    main_py = project_root / "main.py"
    if not main_py.is_file():
        print(f"[ERROR] main.py 不存在: {main_py}", file=sys.stderr)
        sys.exit(1)

    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    total_rows = len(rows)
    start = args.skip
    end = total_rows if args.limit is None else min(total_rows, start + args.limit)
    if start < 0 or start > total_rows:
        print(f"[ERROR] skip={start} 无效，总行数={total_rows}", file=sys.stderr)
        sys.exit(1)

    report_path = batch_dir / "batch_report.txt"
    failures = []
    successes = 0
    llm_degraded: List[Tuple[int, str]] = []

    print(f"CSV: {csv_path}")
    print(f"输出行范围: [{start + 1}..{end}] / 共 {total_rows} 行（1-based 显示）")
    print(f"输出目录: {batch_dir}")
    print(f"解释器: {sys.executable}")
    print(f"等价单条: python main.py \"...\" --output \"...\"")
    print("-" * 60)

    for i in range(start, end):
        row = rows[i]
        prompt = (row.get("prompt") or "").strip()
        subtype = (row.get("subtype") or "unknown").strip()
        row_no = i + 1

        if not prompt:
            failures.append((row_no, "empty_prompt", -1))
            print(f"[{row_no}/{total_rows}] SKIP: 空 prompt")
            continue

        stem = sanitize_filename(subtype)
        out_file = batch_dir / f"{row_no:03d}_{stem}.py"

        cmd = [
            sys.executable,
            str(main_py),
            prompt,
            "--output",
            str(out_file),
        ]
        if args.scene:
            cmd.append("--scene")
        if args.strict_llm:
            cmd.append("--strict-llm")

        print(f"\n[{row_no}/{total_rows}] -> {out_file.name}")
        print(f"[CMD] {sys.executable} main.py <prompt> --output {out_file.name}")

        result = subprocess.run(
            cmd,
            cwd=str(project_root),
            text=True,
            encoding="utf-8",
            errors="replace",
        )

        meta_file = out_file.with_suffix(".meta.json")
        if result.returncode == 0:
            successes += 1
            meta_note = ""
            if meta_file.is_file():
                try:
                    meta = json.loads(meta_file.read_text(encoding="utf-8"))
                    if meta.get("llm_pipeline_ok") is False:
                        llm_degraded.append((row_no, out_file.name))
                        meta_note = " llm=degraded(no_quota_or_net)"
                except json.JSONDecodeError:
                    meta_note = " meta=? "
            print(f"[OK] exit=0{meta_note}")
        else:
            failures.append((row_no, str(out_file.name), result.returncode))
            print(f"[FAIL] exit={result.returncode}")
            if args.fail_fast:
                break

    with report_path.open("w", encoding="utf-8") as rf:
        processed = end - start
        rf.write(f"csv={csv_path}\n")
        rf.write(f"batch_dir={batch_dir}\n")
        rf.write(f"range_1based={start + 1}..{end}\n")
        rf.write(f"total_csv_rows={total_rows}\n")
        rf.write(f"success={successes}\n")
        rf.write(f"failed={len(failures)}\n")
        rf.write(f"llm_degraded_count={len(llm_degraded)}\n")
        if llm_degraded:
            rf.write("llm_degraded_rows:\n")
            for row_no, name in llm_degraded:
                rf.write(f"{row_no}\t{name}\n")
        if failures:
            rf.write("failures:\n")
            for item in failures:
                rf.write(f"{item}\n")

    print("\n" + "=" * 60)
    print(f"完成: 成功 {successes}, 失败 {len(failures)}, LLM降级行数 {len(llm_degraded)}")
    print(f"报告: {report_path}")
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
