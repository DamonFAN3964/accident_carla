#!/usr/bin/env python3
"""
按顺序执行 scenarios 目录下的 *.py（等价于依次 `python xxx.py`）。

默认：子进程 stdout 一旦出现「[INFO] 采集自动停止」（与生成脚本中 print 一致），
即终止该子进程并启动下一个（采集已结束，后续多为 CARLA 清理，可缩短批次总时间）。

实现要点（否则 Windows 上常失效）：
  - 子进程使用 python -u + PYTHONUNBUFFERED（避免 print 块缓冲）
  - PYTHONIOENCODING=utf-8（管道下子进程若用 GBK 编码，父进程按 UTF-8 读会乱码，匹配不到标记）
  - 透传子进程中文日志时处理控制台编码，避免 tee 线程因 UnicodeEncodeError 退出

可选 --wait-full-exit：等子进程自行结束后再跑下一个（与旧版行为一致）。

筛选方式（可组合）：
  --from / --to   按文件名前缀数字，如 291_turn_vs_straight.py -> 291
  --skip / --limit  在排序后的列表上做切片
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# 与 sensor 采集循环里 print 的片段一致（前缀空格可有可无，子串匹配）
DEFAULT_COLLECTION_STOP_MARKER = "[INFO] 采集自动停止"


def _configure_stdout_utf8() -> None:
    """尽量保证控制台能打印子进程里的中文日志，避免 tee 线程因编码崩溃。"""
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError, AttributeError, TypeError):
            pass


def _tee_child_line(line: str) -> None:
    """将子进程一行透传到 stdout；在 GBK 等编码下用 replace 避免线程崩溃。"""
    try:
        sys.stdout.write(line)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "utf-8"
        try:
            sys.stdout.write(line.encode(enc, errors="replace").decode(enc))
        except Exception:
            sys.stdout.buffer.write(line.encode("utf-8", errors="backslashreplace"))
    sys.stdout.flush()


def numeric_prefix(name: str) -> int:
    m = re.match(r"^(\d+)_", name)
    return int(m.group(1)) if m else -1


def list_scenario_scripts(scenarios_dir: Path) -> List[Path]:
    files = [
        p
        for p in scenarios_dir.iterdir()
        if p.is_file() and p.suffix.lower() == ".py"
    ]
    files.sort(key=lambda p: (numeric_prefix(p.name), p.name))
    return files


def filter_by_num_range(
    files: List[Path], n_from: Optional[int], n_to: Optional[int]
) -> List[Path]:
    if n_from is None and n_to is None:
        return files
    out: List[Path] = []
    for p in files:
        n = numeric_prefix(p.name)
        if n < 0:
            continue
        if n_from is not None and n < n_from:
            continue
        if n_to is not None and n > n_to:
            continue
        out.append(p)
    return out


def filter_by_slice(
    files: List[Path], skip: int, limit: Optional[int]
) -> List[Path]:
    s = files[skip:]
    if limit is not None:
        s = s[:limit]
    return s


def scenario_child_env() -> Dict[str, str]:
    """子进程 stdout 接管道时避免块缓冲；Windows 上强制 UTF-8 写出，避免父进程按 UTF-8 解码时对不上标记。"""
    env = os.environ.copy()
    env.setdefault("PYTHONUNBUFFERED", "1")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    return env


def build_scenario_cmd(py_path: Path) -> Tuple[str, ...]:
    """使用 python -u，保证 CARLA 传感器线程里 print 能及时刷新到管道。"""
    return (sys.executable, "-u", str(py_path.resolve()))


def run_subprocess_wait_exit(cmd: Tuple[str, ...], cwd: str) -> int:
    return subprocess.run(
        list(cmd),
        cwd=cwd,
        env=scenario_child_env(),
    ).returncode


def run_subprocess_advance_on_stdout_marker(
    cmd: Tuple[str, ...],
    cwd: str,
    marker: str,
    terminate_timeout: float,
) -> int:
    """
    若 stdout 某行包含 marker，则 terminate 子进程（随后必要时 kill），返回 0 以便继续批次。
    若子进程在出现 marker 之前已结束，返回其实际退出码。
    """
    proc = subprocess.Popen(
        list(cmd),
        cwd=cwd,
        env=scenario_child_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    stop_seen = threading.Event()

    def reader() -> None:
        assert proc.stdout is not None
        while True:
            line = proc.stdout.readline()
            if not line:
                break
            _tee_child_line(line)
            if marker in line:
                stop_seen.set()

    t = threading.Thread(target=reader, daemon=True)
    t.start()

    try:
        while True:
            if stop_seen.is_set():
                print(
                    f"\n[BATCH] 检测到采集停止标记，结束本子进程并启动下一个…",
                    flush=True,
                )
                try:
                    proc.terminate()
                except OSError:
                    pass
                try:
                    proc.wait(timeout=terminate_timeout)
                except subprocess.TimeoutExpired:
                    try:
                        proc.kill()
                    except OSError:
                        pass
                    proc.wait()
                return 0

            rc = proc.poll()
            if rc is not None:
                t.join(timeout=30)
                return int(rc)
            time.sleep(0.05)
    finally:
        if proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    proc.kill()
                except OSError:
                    pass


def main() -> None:
    script_dir = Path(__file__).resolve().parent
    root = script_dir.parent
    parser = argparse.ArgumentParser(
        description="顺序执行 scenarios 下脚本；默认在采集停止日志出现后即结束该进程并启动下一个。"
    )
    parser.add_argument(
        "--dir",
        "-d",
        type=Path,
        default=root / "scenarios",
        help="场景目录（默认 <项目根>/scenarios）",
    )
    parser.add_argument(
        "--scenarios-subdir",
        type=str,
        default=None,
        help="指定 scenarios 下的子文件夹名（如 batch_20260420_120000）；提供后将覆盖 --dir",
    )
    parser.add_argument(
        "--from",
        dest="n_from",
        type=int,
        default=None,
        metavar="N",
        help="文件名前缀数字下界（含），例如 291 对应 291_*.py",
    )
    parser.add_argument(
        "--to",
        dest="n_to",
        type=int,
        default=None,
        metavar="N",
        help="文件名前缀数字上界（含）",
    )
    parser.add_argument(
        "--skip",
        type=int,
        default=0,
        help="在当前结果列表中跳过前 N 个（默认 0）",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="最多执行 N 个脚本",
    )
    parser.add_argument(
        "--fail-fast",
        action="store_true",
        help="任一子进程非零退出则立即停止",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="只打印将执行的命令，不真正运行",
    )
    parser.add_argument(
        "--wait-full-exit",
        action="store_true",
        help="不根据采集日志提前结束；等每个 python 进程完全退出后再运行下一个",
    )
    parser.add_argument(
        "--collection-marker",
        type=str,
        default=DEFAULT_COLLECTION_STOP_MARKER,
        help=f"stdout 中出现该子串则视为采集已停（默认: {DEFAULT_COLLECTION_STOP_MARKER!r}）",
    )
    parser.add_argument(
        "--terminate-timeout",
        type=float,
        default=180.0,
        help="检测到采集停止后 terminate 子进程，若仍未退出则 kill（秒，默认 180）",
    )
    args = parser.parse_args()

    if args.scenarios_subdir:
        scenarios_dir = (root / "scenarios" / args.scenarios_subdir).resolve()
    else:
        scenarios_dir = args.dir.resolve()
    if not scenarios_dir.is_dir():
        print(f"[ERROR] 目录不存在: {scenarios_dir}", file=sys.stderr)
        sys.exit(1)

    files = list_scenario_scripts(scenarios_dir)
    files = filter_by_num_range(files, args.n_from, args.n_to)
    files = filter_by_slice(files, args.skip, args.limit)

    if not files:
        print("[WARN] 没有匹配的脚本")
        sys.exit(0)

    _configure_stdout_utf8()

    # 与手动在项目根执行 `python scenarios\001_xxx.py` 一致，便于相对路径/资源
    cwd = root

    print(f"工作目录: {cwd}")
    print(f"本次共 {len(files)} 个脚本（按前缀数字排序后筛选）")
    if args.wait_full_exit:
        print("模式: 每个脚本完全退出后再执行下一个")
    else:
        print(
            f"模式: stdout 出现 {args.collection_marker!r} 后即结束该脚本并执行下一个"
        )
    print("-" * 60)

    last_code = 0
    for i, py_path in enumerate(files, 1):
        cmd = build_scenario_cmd(py_path)
        print(f"\n[{i}/{len(files)}] {cmd[0]} -u {py_path.name}")

        if args.dry_run:
            continue

        if args.wait_full_exit:
            last_code = run_subprocess_wait_exit(cmd, str(cwd))
        else:
            last_code = run_subprocess_advance_on_stdout_marker(
                cmd,
                str(cwd),
                marker=args.collection_marker,
                terminate_timeout=args.terminate_timeout,
            )
        if last_code != 0:
            print(f"[FAIL] {py_path.name} exit={last_code}", file=sys.stderr)
            if args.fail_fast:
                sys.exit(last_code)

    if args.dry_run:
        print("\n[DRY-RUN] 未执行")
        return

    print("\n[OK] 本轮全部执行结束")
    if last_code != 0 and not args.fail_fast:
        sys.exit(last_code)


if __name__ == "__main__":
    main()
