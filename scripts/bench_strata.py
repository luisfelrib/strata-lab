#!/usr/bin/env python3
"""Apples-to-apples benchmark harness for JetBrains Strata vs llama.cpp mainline on RTX 3060 12 GB."""

from __future__ import annotations

import argparse
import base64
import concurrent.futures
import json
import struct
import subprocess
import sys
import time
import urllib.request
import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
RUN_STRATA = ROOT / "engine" / "junie-cuda135" / "run-strata.sh"
BUNDLES_DIR = ROOT / "bundles"
DFLASH2 = BUNDLES_DIR / "dflash2" / "qwen4-35b-a3b-dflash2-incoai.q4_0-selq4.pack"
OUT_DIR = ROOT / "results"
OUT_DIR.mkdir(parents=True, exist_ok=True)
CODING_EVAL = ROOT / "scripts" / "coding_eval.py"

ACTIVE_BUNDLE = BUNDLES_DIR / "Qwen4-35B-A3B-UD-IQ4_XS"

PORT = 19238
BASE = f"http://127.0.0.1:{PORT}"
MODEL_ID = "qwen4-35b-a3b-ud-iq4_xs"

WARMUP_PROMPT = (
    "Write a complete, self-contained Python 3 implementation of a thread-safe LRU cache with TTL expiration "
    "using only standard library modules (`threading`, `time`, `collections`). Include type annotations and brief unit tests."
)

PROMPTS: List[Tuple[str, str, int, float, bool]] = [
    (
        "pt_chat_t08",
        "Explique em portugues claro e objetivo como funciona o cache ClassLRU de experts em modelos MoE rodando numa GPU de 12 GB com 32 GB de RAM DDR4, comparando gargalo de PCIe 4.0 vs DDR4 e quando vale usar decodificacao especulativa.",
        384,
        0.8,
        True,
    ),
    (
        "code_t08",
        "Write a production-ready Python 3 module implementing an RFC-6902 JSON Patch engine supporting add, remove, "
        "replace, move, copy, and test operations with atomic rollback on failure, strict bool vs int checks, and JSON Pointer "
        "unescaping (~0, ~1). Use pure stdlib and include type annotations.",
        384,
        0.8,
        False,
    ),
    (
        "code_t00",
        "Write a production-ready Python 3 module implementing an RFC-6902 JSON Patch engine supporting add, remove, "
        "replace, move, copy, and test operations with atomic rollback on failure, strict bool vs int checks, and JSON Pointer "
        "unescaping (~0, ~1). Use pure stdlib and include type annotations.",
        384,
        0.0,
        False,
    ),
    (
        "json_sql_t00",
        "Return a valid JSON object (no markdown fences) representing a PostgreSQL schema migration plan for an e-commerce "
        "order ledger with 4 tables (customers, orders, order_items, ledger_entries), each having columns (name, type, nullable, "
        "default), indexes, foreign_keys, and 3 idempotent SQL DDL statements.",
        256,
        0.0,
        False,
    ),
    (
        "prose_t00",
        "Explain in clear engineering terms how Gated DeltaNet recurrent attention differs from standard Transformer KV-cache "
        "attention in hybrid Mixture-of-Experts architectures, focusing on memory bandwidth during long-context decode, "
        "prefix-cache reuse, and PCIe vs DDR4 bottlenecks on consumer GPUs.",
        384,
        0.0,
        False,
    ),
]


def query_vram_mib() -> Tuple[int, int]:
    out = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=memory.used,memory.free", "--format=csv,noheader,nounits"],
        text=True,
    ).strip()
    u, f = [int(x.strip()) for x in out.splitlines()[0].split(",")]
    return u, f


def query_ram_used_gib() -> float:
    info: Dict[str, int] = {}
    for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) >= 2:
            info[parts[0].rstrip(":")] = int(parts[1])
    return round((info.get("MemTotal", 0) - info.get("MemAvailable", 0)) / (1024 * 1024), 2)


def http_json(url: str, payload: Optional[Dict[str, Any]] = None, timeout: int = 300) -> Dict[str, Any]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    if payload is None:
        req = urllib.request.Request(url, method="GET")
    else:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
    with opener.open(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def make_red_png_b64() -> str:
    w, h = 64, 64
    raw = b"".join(b"\x00" + b"\xff\x00\x00" * w for _ in range(h))
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    return base64.b64encode(png).decode("ascii")


def start_server(name: str, extra: List[str], vision: bool = False) -> Tuple[subprocess.Popen[Any], Any, str]:
    log_path = OUT_DIR / f"strata_{name}.log"
    cmd = [
        "systemd-run", "--user", "--scope",
        "-p", "MemoryHigh=25G", "-p", "MemoryMax=27G", "-p", "MemorySwapMax=0", "--",
        "choom", "-n", "+900", "--",
        str(RUN_STRATA),
        str(ACTIVE_BUNDLE),
        "--draft-model", str(DFLASH2),
        "--preset", "12gb",
        "--no-api-key",
        "--host", "127.0.0.1",
        "--port", str(PORT),
        "--vram-reserve-mib", "1024",
        *([] if vision else ["--no-vision"]),
        *extra,
    ]
    print(f"\n=== [{name}] launching Strata ===", flush=True)
    lf = log_path.open("w", encoding="utf-8")
    proc = subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT)
    model_id = MODEL_ID
    ready = False
    for i in range(180):
        if proc.poll() is not None:
            lf.close()
            raise RuntimeError(f"Strata exited early rc={proc.returncode}; see {log_path}")
        try:
            m = http_json(f"{BASE}/v1/models", timeout=2)
            data = m.get("data") or []
            if data:
                model_id = data[0].get("id") or MODEL_ID
                ready = True
                print(f"[{name}] ready in {i+1}s (model={model_id})", flush=True)
                break
        except Exception:
            pass
        time.sleep(1)
    if not ready:
        proc.terminate()
        lf.close()
        raise RuntimeError(f"Timeout waiting for Strata {name}; see {log_path}")
    return proc, lf, model_id


def stop_server(proc: subprocess.Popen[Any], lf: Any) -> None:
    proc.terminate()
    try:
        proc.wait(timeout=20)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)
    lf.close()
    for _ in range(30):
        u, _ = query_vram_mib()
        if u < 1500:
            break
        time.sleep(0.5)


def run_completion(model_id: str, prompt: str, max_tokens: int, temp: float, think: bool) -> Tuple[Dict[str, Any], float]:
    payload: Dict[str, Any] = {
        "model": model_id,
        "temperature": temp,
        "max_tokens": max_tokens,
        "chat_template_kwargs": {"enable_thinking": think},
        "messages": [{"role": "user", "content": prompt}],
    }
    if temp > 0.0:
        payload["seed"] = 42
    t0 = time.perf_counter()
    res = http_json(f"{BASE}/v1/chat/completions", payload, timeout=300)
    dt = time.perf_counter() - t0
    return res, dt


def extract_tps(res: Dict[str, Any], dt: float) -> Tuple[float, float, int]:
    tim = res.get("timings") or {}
    usage = res.get("usage") or {}
    comp = int(tim.get("predicted_n") or usage.get("completion_tokens") or 0)
    tg = float(tim.get("predicted_per_second") or 0.0)
    pp = float(tim.get("prompt_per_second") or 0.0)
    if tg <= 0.0 and comp > 0 and dt > 0:
        tg = comp / dt
    return tg, pp, comp


def cmd_warm(tag: str = "iq4xs") -> int:
    cfgs = [
        (f"{tag}_12gb_en_304k", ["--draft-vocab", "en"]),
        (f"{tag}_12gb_en_500k", ["--draft-vocab", "en", "--ctx-size", "512000"]),
    ]
    out: List[Dict[str, Any]] = []
    for name, extra in cfgs:
        r: Dict[str, Any] = {"name": name, "prompts": {}}
        proc, lf, model_id = start_server(name, extra, vision=False)
        try:
            u, f = query_vram_mib()
            peak_v, min_f = u, f
            peak_ram = query_ram_used_gib()
            print(f"  loaded: VRAM={u} MiB (free={f} MiB) | RAM={peak_ram:.2f} GiB", flush=True)

            # Warmup
            w_res, w_dt = run_completion(model_id, WARMUP_PROMPT, 256, 0.0, False)
            w_tg, _, w_n = extract_tps(w_res, w_dt)
            u, f = query_vram_mib()
            peak_v, min_f = max(peak_v, u), min(min_f, f)
            peak_ram = max(peak_ram, query_ram_used_gib())
            print(f"  warmup: {w_tg:.2f} tok/s (n={w_n}, dt={w_dt:.2f}s) | keys={list((w_res.get('timings') or {}).keys())[:6]} | VRAM={u} free={f} | RAM={peak_ram:.2f}G", flush=True)

            tgs: List[float] = []
            for pid, prompt, max_tok, temp, think in PROMPTS:
                res, dt = run_completion(model_id, prompt, max_tok, temp, think)
                tg, pp, comp = extract_tps(res, dt)
                u, f = query_vram_mib()
                peak_v, min_f = max(peak_v, u), min(min_f, f)
                peak_ram = max(peak_ram, query_ram_used_gib())
                tgs.append(tg)
                r["prompts"][pid] = {"tg_tps": round(tg, 2), "pp_tps": round(pp, 1), "comp_n": comp, "dt_s": round(dt, 2)}
                print(f"  {pid:12s}: {tg:6.2f} tok/s (pp={pp:6.1f}, n={comp}, dt={dt:.2f}s) | VRAM={u} free={f} | RAM={peak_ram:.2f}G", flush=True)

            r["avg_tg_tps"] = round(sum(tgs) / len(tgs), 2)
            r["peak_vram_mib"] = peak_v
            r["min_free_vram_mib"] = min_f
            r["peak_ram_gib"] = peak_ram
            r["status"] = "ok"
        except Exception as exc:
            r["status"] = "error"
            r["error"] = str(exc)
            print(f"  ERROR: {exc}", flush=True)
        finally:
            stop_server(proc, lf)
        out.append(r)
        (OUT_DIR / f"strata_warm_{tag}.json").write_text(json.dumps(out, indent=2), encoding="utf-8")

    print(f"\n================ STRATA RTX 3060 12 GB WARM SUMMARY ({tag} + incoai DFlash2) ================")
    print(f"{'Config':18s} | {'PT t0.8':>7s} | {'Cd t0.8':>7s} | {'Cd t0.0':>7s} | {'JSON':>7s} | {'Prose':>7s} | {'Avg':>7s} | {'VRAM':>6s} | {'Free':>5s} | {'RAM':>6s}")
    print("-" * 110)
    for r in out:
        if r["status"] != "ok":
            print(f"{r['name']:18s} | ERROR: {r.get('error')}")
            continue
        p = r["prompts"]
        print(
            f"{r['name']:18s} | {p['pt_chat_t08']['tg_tps']:7.2f} | {p['code_t08']['tg_tps']:7.2f} | "
            f"{p['code_t00']['tg_tps']:7.2f} | {p['json_sql_t00']['tg_tps']:7.2f} | {p['prose_t00']['tg_tps']:7.2f} | "
            f"{r['avg_tg_tps']:7.2f} | {r['peak_vram_mib']:6d} | {r['min_free_vram_mib']:5d} | {r['peak_ram_gib']:5.2f}G"
        )
    return 0


def cmd_compat_and_code(
    tag: str = "iq4xs",
    checkpoints: str = "4096,32768,65536,131072,196608,262144",
    ctx_size: int = 0,
) -> int:
    # Run OpenCode tool_calls + Vision + 8-task coding_eval + context-curve!
    extra = ["--draft-vocab", "en"]
    if ctx_size > 0:
        extra.extend(["--ctx-size", str(ctx_size)])
    proc, lf, model_id = start_server(f"{tag}_compat_code", extra, vision=True)
    try:
        u0, f0 = query_vram_mib()
        print(f"  loaded with Vision: VRAM={u0} (free={f0}) | RAM={query_ram_used_gib():.2f}G", flush=True)

        # 1) Tool calling test (OpenCode compatibility)
        tool_payload = {
            "model": model_id,
            "temperature": 0.0,
            "max_tokens": 192,
            "chat_template_kwargs": {"enable_thinking": False},
            "tools": [{
                "type": "function",
                "function": {
                    "name": "read_file",
                    "description": "Read a file from disk",
                    "parameters": {
                        "type": "object",
                        "properties": {"path": {"type": "string"}},
                        "required": ["path"],
                    },
                },
            }],
            "messages": [{"role": "user", "content": "Call read_file on path 'Makefile'."}],
        }
        tr = http_json(f"{BASE}/v1/chat/completions", tool_payload, timeout=120)
        msg = (tr.get("choices") or [{}])[0].get("message") or {}
        print("  tool_calls test:", json.dumps({"tool_calls": msg.get("tool_calls"), "content": (msg.get("content") or "")[:120]}), flush=True)

        # 2) Vision image test
        b64 = make_red_png_b64()
        vp = {
            "model": model_id,
            "temperature": 0.0,
            "max_tokens": 32,
            "chat_template_kwargs": {"enable_thinking": False},
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": "What single primary color fills this image? Reply in one word."},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
            ]}],
        }
        vr = http_json(f"{BASE}/v1/chat/completions", vp, timeout=120)
        vmsg = (vr.get("choices") or [{}])[0].get("message") or {}
        print("  vision test:", repr((vmsg.get("content") or "").strip()[:60]), flush=True)

        # 3) 8-task isolated Python coding suite
        print("\n--- Running coding_eval.py --mode coding against Strata ---", flush=True)
        subprocess.run([
            sys.executable, str(CODING_EVAL),
            "--api-url", f"{BASE}/v1/chat/completions",
            "--model", model_id,
            "--mode", "coding",
            "--label", f"strata_rtx3060_{tag}_coding",
        ], cwd=str(ROOT), check=False)

        # 4) Filled context curve
        print(f"\n--- Running coding_eval.py --mode context-curve ({checkpoints}) against Strata ---", flush=True)
        subprocess.run([
            sys.executable, str(CODING_EVAL),
            "--api-url", f"{BASE}/v1/chat/completions",
            "--model", model_id,
            "--mode", "context-curve",
            "--checkpoints", checkpoints,
            "--label", f"strata_rtx3060_{tag}_curve",
        ], cwd=str(ROOT), check=False)
        u1, f1 = query_vram_mib()
        print(f"  post-curve VRAM={u1} (free={f1}) | RAM={query_ram_used_gib():.2f}G", flush=True)
    finally:
        stop_server(proc, lf)
    return 0


def main() -> int:
    global ACTIVE_BUNDLE
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=("warm", "compat_code"))
    ap.add_argument("--quant", default="UD-Q3_K_XL", help="Quant folder name (e.g. UD-Q3_K_XL or UD-IQ4_XS)")
    ap.add_argument("--checkpoints", default="4096,32768,65536,131072,196608,262144")
    ap.add_argument("--ctx-size", type=int, default=0, help="Optional explicit --ctx-size override for compat_code")
    args = ap.parse_args()
    cand = BUNDLES_DIR / f"Qwen4-35B-A3B-{args.quant}"
    if cand.is_dir():
        ACTIVE_BUNDLE = cand
    tag = args.quant.lower().replace("-", "").replace("_", "")
    return cmd_warm(tag) if args.mode == "warm" else cmd_compat_and_code(tag, args.checkpoints, args.ctx_size)


if __name__ == "__main__":
    sys.exit(main())
