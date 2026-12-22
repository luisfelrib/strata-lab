#!/usr/bin/env python3
"""
strata-lab — Zero-Dependency Streaming Terminal Chat TUI for JetBrains Strata

Pure Python 3 stdlib only. Supports `--ensure-server`, streaming SSE tokens,
collapsible/tinted `reasoning_content`, live tok/s & VRAM/RAM `/status`, `/think`, `/temp`, `/clear`.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from run_strata_safe import DEFAULT_PORT, detect_gpu, detect_memory  # noqa: E402

C_RESET = "\033[0m"
C_DIM = "\033[2m"
C_BOLD = "\033[1m"
C_CYAN = "\033[36m"
C_MAGENTA = "\033[35m"
C_GREEN = "\033[32m"
C_YELLOW = "\033[33m"


def probe_model(host: str, port: int) -> Optional[str]:
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://{host}:{port}/v1/models", timeout=1.5) as r:
            data = json.loads(r.read().decode("utf-8")).get("data") or []
            if data:
                return str(data[0].get("id") or "qwen4-35b-a3b")
    except Exception:
        pass
    return None


def stream_reply(
    url: str,
    model: str,
    messages: List[Dict[str, Any]],
    temperature: float,
    thinking: bool,
) -> tuple[str, Dict[str, Any], float]:
    payload = {
        "model": model,
        "messages": messages,
        "stream": True,
        "temperature": temperature,
        "max_tokens": 4096,
        "chat_template_kwargs": {"enable_thinking": thinking},
    }
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    in_think = False
    out_chunks: List[str] = []
    timings: Dict[str, Any] = {}
    with opener.open(req, timeout=600) as resp:
        for raw in resp:
            line = raw.decode("utf-8", errors="replace").strip()
            if not line.startswith("data:"):
                continue
            body = line[5:].strip()
            if body == "[DONE]":
                break
            try:
                ev = json.loads(body)
            except json.JSONDecodeError:
                continue
            if ev.get("timings"):
                timings = ev["timings"]
            delta = ((ev.get("choices") or [{}])[0]).get("delta") or {}
            rc = delta.get("reasoning_content")
            if rc:
                if not in_think:
                    sys.stdout.write(f"{C_DIM}{C_MAGENTA}[thinking] ")
                    in_think = True
                sys.stdout.write(rc)
                sys.stdout.flush()
            ct = delta.get("content")
            if ct:
                if in_think:
                    sys.stdout.write(f"{C_RESET}\n\n")
                    in_think = False
                sys.stdout.write(ct)
                sys.stdout.flush()
                out_chunks.append(ct)
    if in_think:
        sys.stdout.write(C_RESET)
    sys.stdout.write("\n")
    sys.stdout.flush()
    return "".join(out_chunks), timings, time.perf_counter() - t0


def main() -> int:
    ap = argparse.ArgumentParser(description="Zero-dependency Terminal Chat TUI for JetBrains Strata")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--quant", default="")
    ap.add_argument("--ctx", type=int, default=0)
    ap.add_argument("--vision", choices=("on", "off"), default="on")
    ap.add_argument("--ensure-server", action="store_true")
    args = ap.parse_args()

    proc: Optional[subprocess.Popen[Any]] = None
    model = probe_model(args.host, args.port)
    if model is None and args.ensure_server:
        cmd = [
            sys.executable,
            str(SCRIPT_DIR / "run_strata_safe.py"),
            "--host", args.host,
            "--port", str(args.port),
            "--strict-port",
            "--vision", args.vision,
        ]
        if args.quant:
            cmd.extend(["--quant", args.quant])
        if args.ctx > 0:
            cmd.extend(["--ctx", str(args.ctx)])
        print(f"{C_CYAN}[strata-lab]{C_RESET} Starting guarded Strata server (~35s warmup)...", flush=True)
        proc = subprocess.Popen(cmd, cwd=str(REPO_ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        for _ in range(180):
            if proc.poll() is not None:
                print(f"[ERROR] Strata exited early rc={proc.returncode}", file=sys.stderr)
                return 1
            model = probe_model(args.host, args.port)
            if model is not None:
                break
            time.sleep(1)

    if model is None:
        print(f"[ERROR] No Strata server reachable at http://{args.host}:{args.port}/v1 (run `make server` or pass `--ensure-server`).", file=sys.stderr)
        return 1

    url = f"http://{args.host}:{args.port}/v1/chat/completions"
    history: List[Dict[str, Any]] = []
    thinking = True
    temperature = 0.7

    print(f"\n{C_BOLD}{C_CYAN}strata-lab TUI{C_RESET} · model: {C_GREEN}{model}{C_RESET} · {url}")
    print(f"{C_DIM}Commands: /think (on|off)  /temp <0.0-1.0>  /status  /clear  /exit{C_RESET}\n")

    try:
        while True:
            try:
                user_in = input(f"{C_BOLD}{C_CYAN}you>{C_RESET} ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not user_in:
                continue
            if user_in in ("/exit", "/quit"):
                break
            if user_in == "/clear":
                history.clear()
                print(f"{C_DIM}[cleared conversation]{C_RESET}\n")
                continue
            if user_in.startswith("/think"):
                parts = user_in.split()
                thinking = (parts[1].lower() in ("on", "1", "true")) if len(parts) > 1 else (not thinking)
                print(f"{C_YELLOW}[thinking={'ON' if thinking else 'OFF'}]{C_RESET}\n")
                continue
            if user_in.startswith("/temp"):
                parts = user_in.split()
                if len(parts) > 1:
                    try:
                        temperature = max(0.0, min(2.0, float(parts[1])))
                    except ValueError:
                        pass
                print(f"{C_YELLOW}[temperature={temperature:.2f}]{C_RESET}\n")
                continue
            if user_in == "/status":
                g = detect_gpu()
                m = detect_memory()
                print(f"{C_DIM}GPU: {g.name} VRAM {g.vram_used_gb:.2f}/{g.vram_total_gb:.0f}G ({g.temp_c}C) | RAM {m.ram_total_gb - m.ram_available_gb:.1f}/{m.ram_total_gb:.1f}G | think={'ON' if thinking else 'OFF'} temp={temperature:.2f}{C_RESET}\n")
                continue

            history.append({"role": "user", "content": user_in})
            print(f"{C_BOLD}{C_GREEN}qwen4>{C_RESET} ", end="", flush=True)
            try:
                reply, tim, dt = stream_reply(url, model, history, temperature, thinking)
                history.append({"role": "assistant", "content": reply})
                tg = float(tim.get("predicted_per_second") or 0.0)
                pp = float(tim.get("prompt_per_second") or 0.0)
                cn = int(tim.get("cache_n") or 0)
                print(f"{C_DIM}[decode {tg:.1f} tok/s | prefill {pp:.0f} tok/s | cache_hit {cn} | {dt:.2f}s]{C_RESET}\n")
            except Exception as exc:
                history.pop()
                print(f"\n{C_YELLOW}[error: {exc}]{C_RESET}\n")
    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
    return 0


if __name__ == "__main__":
    sys.exit(main())
