#!/usr/bin/env python3
"""Horizon 每日定时运行器（容器入口）。

- 默认每天在 HORIZON_DAILY_TIME（默认 08:00，北京时间）执行一次 Horizon。
- `--now` 立即执行一次后退出，便于手动验证。
- 配置：/app/conf/config.json；密钥：/app/.env；产物：/app/data/summaries/。
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

APP_DIR = Path("/app")
CONFIG_PATH = Path(os.environ.get("HORIZON_CONFIG", "/app/conf/config.json"))
DATA_DIR = Path(os.environ.get("HORIZON_DATA_DIR", "/app/data"))
ENV_FILES = (Path("/app/.env"), Path("/app/conf/.env"))

# 北京时间全年 UTC+8，无夏令时。
CST = timezone(timedelta(hours=8))

_stop_event = threading.Event()
_child: subprocess.Popen | None = None


def log(message: str) -> None:
    stamp = datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{stamp} CST] {message}", flush=True)


def _load_env() -> None:
    """每次运行前重新读取 .env，修改密钥后无需重启容器。"""
    try:
        from dotenv import load_dotenv
    except Exception:
        return
    for path in ENV_FILES:
        if path.is_file():
            load_dotenv(path, override=True)


def preflight() -> tuple[bool, str]:
    """运行前门禁：配置可解析且 AI 模型/密钥已就绪。"""
    if not CONFIG_PATH.is_file():
        return False, f"配置文件不存在: {CONFIG_PATH}"
    try:
        json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception as exc:
        return False, f"配置文件不是合法 JSON: {exc}"

    if str(APP_DIR) not in sys.path:
        sys.path.insert(0, str(APP_DIR))
    try:
        from src.models import configured_models
        from src.storage.manager import StorageManager

        storage = StorageManager(data_dir=str(DATA_DIR), config_path=str(CONFIG_PATH))
        config = storage.load_config()
    except Exception as exc:
        return False, f"配置校验失败: {exc}"

    ready = 0
    missing: list[str] = []
    for model in configured_models(config.ai):
        key_env = model.api_key_env
        if not model.model.strip():
            missing.append(f"模型名为空({key_env or model.provider.value})")
        elif key_env and not os.getenv(key_env, "").strip():
            missing.append(f"{key_env} 未设置")
        else:
            ready += 1
    if ready == 0:
        return False, "没有可用的 AI 模型：" + "；".join(missing)
    message = "配置校验通过"
    if missing:
        message += "（备用模型未就绪：" + "；".join(missing) + "）"
    return True, message


def run_horizon(hours: int, timeout_sec: int) -> int:
    global _child
    cmd = [
        sys.executable,
        "/app/custom/run_horizon.py",
        "--data-dir",
        str(DATA_DIR),
        "--config",
        str(CONFIG_PATH),
        "--hours",
        str(hours),
    ]
    log("开始执行 Horizon: " + " ".join(cmd))
    started = time.monotonic()
    try:
        proc = subprocess.Popen(cmd, cwd=str(APP_DIR))
    except Exception as exc:
        log(f"启动 Horizon 失败: {exc}")
        return 1

    _child = proc
    try:
        returncode = proc.wait(timeout=timeout_sec)
    except subprocess.TimeoutExpired:
        log(f"Horizon 运行超过 {timeout_sec}s，终止进程")
        proc.terminate()
        try:
            proc.wait(timeout=60)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        returncode = 124
    finally:
        _child = None

    elapsed = time.monotonic() - started
    log(f"Horizon 结束，退出码 {returncode}，耗时 {elapsed:.0f}s")
    if returncode == 0:
        summaries_dir = DATA_DIR / "summaries"
        summaries = sorted(
            summaries_dir.glob("horizon-*.md"),
            key=lambda p: p.stat().st_mtime,
        ) if summaries_dir.is_dir() else []
        if summaries:
            log(f"最新 Markdown 日报: {summaries[-1]}")
    return returncode


def parse_daily_time(value: str) -> tuple[int, int]:
    parts = value.strip().split(":")
    if len(parts) != 2:
        raise ValueError(f"应为 HH:MM，实际为 {value!r}")
    hour, minute = int(parts[0]), int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"时间超出范围: {value!r}")
    return hour, minute


def next_run_at(now: datetime, hour: int, minute: int) -> datetime:
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return target


def _handle_signal(signum: int, _frame) -> None:
    log(f"收到信号 {signum}，准备退出")
    _stop_event.set()
    child = _child
    if child is not None and child.poll() is None:
        child.terminate()


def main() -> int:
    parser = argparse.ArgumentParser(description="Horizon 每日定时运行器")
    parser.add_argument("--now", action="store_true", help="立即运行一次后退出")
    parser.add_argument(
        "--hours",
        type=int,
        default=int(os.environ.get("HORIZON_HOURS", "24")),
        help="抓取最近 N 小时内容（默认 24）",
    )
    parser.add_argument(
        "--run-on-start",
        action="store_true",
        help="容器启动后先运行一次，再进入每日定时",
    )
    args = parser.parse_args()

    _load_env()
    timeout_sec = int(os.environ.get("HORIZON_RUN_TIMEOUT_SEC", "3600"))

    if args.now:
        ok, message = preflight()
        log(message)
        if not ok:
            return 2
        return run_horizon(args.hours, timeout_sec)

    ok, message = preflight()
    log(message)

    try:
        hour, minute = parse_daily_time(os.environ.get("HORIZON_DAILY_TIME", "08:00"))
    except ValueError as exc:
        log(f"HORIZON_DAILY_TIME 非法: {exc}")
        return 2

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    run_on_start = args.run_on_start or os.environ.get("HORIZON_RUN_ON_START", "").lower() in (
        "1",
        "true",
        "yes",
    )
    if run_on_start and not _stop_event.is_set():
        if ok:
            run_horizon(args.hours, timeout_sec)
        else:
            log("跳过启动时运行：配置未就绪")

    while not _stop_event.is_set():
        target = next_run_at(datetime.now(CST), hour, minute)
        log(f"下次运行时间: {target.strftime('%Y-%m-%d %H:%M:%S')} CST（每日 {hour:02d}:{minute:02d}）")
        while not _stop_event.is_set():
            remaining = (target - datetime.now(CST)).total_seconds()
            if remaining <= 0:
                break
            _stop_event.wait(min(30.0, remaining))
        if _stop_event.is_set():
            break

        _load_env()
        ok, message = preflight()
        if not ok:
            log(f"跳过本次运行：{message}")
            continue
        run_horizon(args.hours, timeout_sec)

    log("调度器已退出")
    return 0


if __name__ == "__main__":
    sys.exit(main())
