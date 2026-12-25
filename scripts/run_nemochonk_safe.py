#!/usr/bin/env python3
"""
strata-lab — Guarded Launcher for NemoChonk-Nano-95B-A7B (Strata 0.1.94 + DMTP-5)

Zero third-party dependencies (pure Python 3 stdlib). Mirrors `run_strata_safe.py`
guardrails for Mistral 5 NemoChonk-Nano-95B-A7B-Preview GSQ-RCO GGUFs:
  - GPU/VRAM/RAM pre-flight checks (SM >= 7.5, free VRAM floor, 32 GB RAM advisory)
  - Auto-discovery of ISTA-DASLab GSQ-RCO GGUF + DMTP-5 drafter + Tekken v15 tokenizer
  - Desktop-safe VRAM reserve (`--vram-reserve-mib 1400` default -> >= 1.1 GiB free at peak)
  - Optional server-side thinking budget (`--reasoning-budget 4096` default) so OpenCode
    and 1-shot builds never exhaust max_tokens inside `[THINK]...[/THINK]`
  - Linux kernel OOM isolation (`systemd-run --user --scope` with `MemorySwapMax=0`,
    `MemoryHigh=total-6G`, `MemoryMax=total-4G` + `choom -n +900`)
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import model_storage as ms  # noqa: E402
from run_strata_safe import (  # noqa: E402
    DEFAULT_RAM_HEADROOM_GB,
    GPUInfo,
    MemoryInfo,
    detect_gpu,
    detect_memory,
    find_free_port,
    is_port_free,
    wrap_with_linux_guardrails,
)

DEFAULT_ENGINE_DIR = REPO_ROOT / "engine" / "strata-0.2.42-nemochonk"
DEFAULT_CONTROL_DIR = REPO_ROOT / "engine" / "strata-0.2.42-control"
DEFAULT_MODELS_DIR = REPO_ROOT / "models"
DEFAULT_MODEL_SUBDIR = "NemoChonk-Nano-95B-A7B-GSQ-RCO"
DMTP5_FILENAME = "NemoChonk-Nano-95B-A7B-DMTP5.strata"
TOKENIZER_FILES = ("tekken.json", "tokenizer.json", "chat_template.jinja", "generation_config.json")

DEFAULT_PORT = 19242
DEFAULT_CTX = 65536
DEFAULT_VRAM_RESERVE_MIB = 1400
DEFAULT_REASONING_BUDGET = 4096
MIN_RECOMMENDED_VRAM_FREE_GB = 8.5
MIN_RECOMMENDED_RAM_GB = 30.0

QUANT_PRIORITY = ("IQ2_XXS", "IQ2_XS", "IQ2_S", "IQ3_XXS", "IQ3_S")


def discover_nemochonk_gguf(
    explicit: str = "",
    quant_pref: str = "",
    models_dir: Path = DEFAULT_MODELS_DIR,
) -> Optional[Path]:
    if explicit:
        p = Path(explicit).expanduser().resolve()
        if p.is_file():
            return p
        if p.is_dir():
            cands = sorted(p.glob("NemoChonk-Nano-95B-A7B-*GSQ-RCO-*.gguf"))
            if cands:
                return cands[0]
        return None

    bases: List[Optional[Path]] = [models_dir]
    if models_dir == DEFAULT_MODELS_DIR:
        bases.extend([ms.resolve_shared_models_dir(), ms.get_default_shared_dir()])
    search_roots: List[Path] = []
    for base in bases:
        if base is None:
            continue
        for cand_dir in (base / DEFAULT_MODEL_SUBDIR, base):
            if cand_dir.is_dir() and cand_dir not in search_roots:
                search_roots.append(cand_dir)

    found: List[Path] = []
    for root in search_roots:
        for gguf in sorted(root.glob("NemoChonk-Nano-95B-A7B-*GSQ-RCO-*.gguf")):
            if gguf.is_file() and gguf.resolve() not in {f.resolve() for f in found}:
                found.append(gguf.resolve())

    if not found:
        return None

    if quant_pref:
        qp = quant_pref.lower().replace("-", "_")
        for f in found:
            if qp in f.name.lower().replace("-", "_"):
                return f

    # Prefer smallest high-recovery build (IQ2_XXS) first for 12 GB VRAM / 32 GB RAM safety
    for tag in QUANT_PRIORITY:
        for f in found:
            if f"-{tag}.gguf".lower() in f.name.lower():
                return f
    return found[0]


def discover_companions(model_gguf: Path) -> Tuple[Optional[Path], Optional[Path]]:
    """Locate sibling DMTP-5 drafter and Tekken v15 tokenizer directory."""
    parent = model_gguf.parent
    dmtp5 = parent / DMTP5_FILENAME
    dmtp5_path = dmtp5 if dmtp5.is_file() else None

    tok_dir = parent / "tokenizer"
    if tok_dir.is_dir() and (tok_dir / "tekken.json").is_file():
        return dmtp5_path, tok_dir
    if (parent / "tekken.json").is_file():
        return dmtp5_path, parent
    return dmtp5_path, None


def model_id_from_gguf(model_gguf: Path) -> str:
    stem = model_gguf.stem.lower()
    for tag in ("iq2_xxs", "iq2_xs", "iq2_s", "iq3_xxs", "iq3_s"):
        if tag in stem:
            return f"nemochonk-nano-95b-a7b-gsq-rco-{tag}"
    return "nemochonk-nano-95b-a7b-preview"


def check_guardrails(
    gpu: GPUInfo,
    mem: MemoryInfo,
    ctx_size: int,
    vram_reserve_mib: int,
    allow_unsafe: bool = False,
) -> Tuple[List[str], List[str]]:
    warnings: List[str] = []
    errors: List[str] = []

    if not gpu.detected:
        msg = "No NVIDIA GPU detected via nvidia-smi. strata-nemochonk CUDA requires an NVIDIA GPU (SM >= 7.5)."
        (warnings if allow_unsafe else errors).append(msg)
        return warnings, errors

    sm_major, sm_minor = 0, 0
    if gpu.compute_cap and "." in gpu.compute_cap:
        parts = gpu.compute_cap.split(".", 1)
        try:
            sm_major, sm_minor = int(parts[0]), int(parts[1])
        except ValueError:
            sm_major, sm_minor = 0, 0

    if sm_major and (sm_major < 7 or (sm_major == 7 and sm_minor < 5)):
        msg = f"GPU {gpu.name} reports compute capability SM {gpu.compute_cap} (< 7.5). strata-nemochonk requires Turing SM 7.5 or newer."
        (warnings if allow_unsafe else errors).append(msg)

    if gpu.vram_free_gb < MIN_RECOMMENDED_VRAM_FREE_GB:
        msg = (
            f"Insufficient free VRAM: {gpu.vram_free_gb:.2f} GiB free "
            f"({gpu.vram_used_gb:.2f} GiB used by other apps), need >= {MIN_RECOMMENDED_VRAM_FREE_GB:.1f} GiB. "
            "Close heavy GPU apps or pass --allow-unsafe."
        )
        (warnings if allow_unsafe else errors).append(msg)

    if mem.ram_total_gb > 0 and mem.ram_total_gb < MIN_RECOMMENDED_RAM_GB:
        warnings.append(
            f"Host RAM is {mem.ram_total_gb:.1f} GiB (< 30 GiB). NemoChonk-Nano-95B IQ2_XXS holds ~24.5 GiB RSS "
            "and requires a 32 GB+ RAM host for swap-free execution."
        )
    elif mem.ram_available_gb > 0 and mem.ram_available_gb < 25.0:
        warnings.append(
            f"Only {mem.ram_available_gb:.1f} GiB RAM currently available (NemoChonk IQ2_XXS uses ~24.5 GiB RSS). "
            "Close heavy browser tabs before launching."
        )

    if ctx_size > 131072 and gpu.vram_total_gb <= 13.0:
        warnings.append(
            f"Requested context {ctx_size:,} exceeds recommended 128K ceiling on 12 GB VRAM cards."
        )

    if vram_reserve_mib < 1024:
        warnings.append(
            f"--vram-reserve-mib {vram_reserve_mib} is below 1024 MiB; desktop compositor may stutter under load "
            "(1400 MiB recommended on 12 GB cards to keep >= 1.1 GiB free at peak)."
        )

    return warnings, errors


def build_nemochonk_profile(
    *,
    engine_dir: Path,
    control_dir: Path,
    model_gguf: Path,
    tokenizer_dir: Path,
    dmtp5_path: Optional[Path],
    host: str,
    port: int,
    ctx_size: int,
    vram_reserve_mib: int,
    reasoning_budget: int,
    extra_args: Optional[List[str]] = None,
) -> Dict[str, Any]:
    args: List[str] = [
        "--model",
        str(model_gguf),
        "--ctx",
        str(ctx_size),
    ]
    if extra_args:
        args.extend(extra_args)

    cfg: Dict[str, Any] = {
        "arch": "nemochonk",
        "family": "nemochonk",
        "model_name": model_id_from_gguf(model_gguf),
        "title": "Mistral 5 Nano NemoChonk-Nano-95B-A7B",
        "exe": str(engine_dir / "strata-nemochonk"),
        "model": str(model_gguf),
        "tokenizer": str(tokenizer_dir),
        "vram_reserve_mib": int(vram_reserve_mib),
        "resource_profile": "work",
        "args": args,
        "ctx": int(ctx_size),
        "mtp": bool(dmtp5_path is not None),
        "mode": "single_gpu",
        "lib_dirs": [str(engine_dir)],
        "host": host,
        "port": int(port),
        "cwd": str(control_dir),
    }
    if dmtp5_path is not None:
        cfg["nemochonk_dmtp5"] = str(dmtp5_path)
    if reasoning_budget > 0:
        cfg["reasoning_budget_tokens"] = int(reasoning_budget)
    return cfg


def build_serve_command(
    *,
    control_dir: Path,
    profile_path: Path,
    host: str,
    port: int,
    vram_reserve_mib: int,
    ctx_size: int,
    dmtp5_path: Optional[Path],
    reasoning_budget: int,
    model_gguf: Path,
) -> Tuple[List[str], List[Tuple[str, str]]]:
    cmd = [
        str(control_dir / "bin" / "strata"),
        "serve",
        "--profile",
        str(profile_path),
        "--host",
        host,
        "--port",
        str(port),
    ]
    explanations: List[Tuple[str, str]] = [
        (f"model: {model_gguf.name}", "Official ISTA-DASLab GSQ-RCO GGUF (95.2B total, 6.7B active MoE)."),
        (f"--ctx {ctx_size}", "Context window (default 64K verified 0 OOM at 83-86% VRAM expert cache hit)."),
        (f"vram_reserve_mib={vram_reserve_mib}", "Keeps >= 1.1 GiB VRAM free at peak on 12 GB GPUs so GNOME stays smooth."),
        (
            f"dmtp5: {dmtp5_path.name}" if dmtp5_path else "dmtp5: OFF",
            "1.00 GiB lossless DMTP-5 speculative drafter (+20-35% decode speedup)." if dmtp5_path else "Speculative drafting disabled.",
        ),
        (
            f"reasoning_budget_tokens={reasoning_budget}" if reasoning_budget > 0 else "reasoning_budget_tokens=uncapped",
            "Caps [THINK] block cleanly so OpenCode / 1-shot prompts never truncate." if reasoning_budget > 0 else "Uncapped high-effort thinking.",
        ),
        (f"--host {host} --port {port}", "OpenAI (/v1/chat/completions), Anthropic (/v1/messages), and built-in Web UI (/)."),
    ]
    return cmd, explanations


def print_doctor(
    gpu: GPUInfo,
    mem: MemoryInfo,
    engine_dir: Path,
    control_dir: Path,
    models_dir: Path,
) -> int:
    gguf = discover_nemochonk_gguf(models_dir=models_dir)
    dmtp5, tok = discover_companions(gguf) if gguf else (None, None)
    ncx_bin = engine_dir / "strata-nemochonk"
    ctrl_bin = control_dir / "bin" / "strata"

    print("=" * 72)
    print("  strata-lab — NemoChonk-Nano-95B Diagnostics (Strata 0.1.94)")
    print("=" * 72)
    print(f"  GPU            : {gpu.name} (SM {gpu.compute_cap}, driver {gpu.driver_version or 'N/A'})")
    print(f"  VRAM           : {gpu.vram_free_gb:.2f} / {gpu.vram_total_gb:.2f} GiB free (used {gpu.vram_used_gb:.2f} GiB)")
    print(f"  RAM            : {mem.ram_available_gb:.1f} / {mem.ram_total_gb:.1f} GiB available")
    print(f"  ncx binary     : {'OK -> ' + str(ncx_bin) if ncx_bin.is_file() else 'MISSING (run: make setup-nemochonk)'}")
    print(f"  control CLI    : {'OK -> ' + str(ctrl_bin) if ctrl_bin.is_file() else 'MISSING (run: make setup-nemochonk)'}")
    print(f"  Model GGUF     : {'OK -> ' + str(gguf) if gguf else 'MISSING (run: make setup-nemochonk)'}")
    print(f"  DMTP-5 drafter : {'OK -> ' + str(dmtp5) if dmtp5 else 'MISSING (optional; run: make setup-nemochonk)'}")
    print(f"  Tokenizer      : {'OK -> ' + str(tok) if tok else 'MISSING (run: make setup-nemochonk)'}")
    warns, errs = check_guardrails(gpu, mem, DEFAULT_CTX, DEFAULT_VRAM_RESERVE_MIB)
    for w in warns:
        print(f"  [WARN] {w}")
    for e in errs:
        print(f"  [BLOCK] {e}")
    return 1 if errs else 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Safe guarded launcher for NemoChonk-Nano-95B-A7B (Strata 0.1.94)")
    ap.add_argument("--doctor", action="store_true", help="Print NemoChonk hardware & install diagnostics and exit")
    ap.add_argument("--model", default="", help="Path to NemoChonk GSQ-RCO GGUF (empty = auto-detect)")
    ap.add_argument("--quant", default="", help="Preferred quant tag (e.g. IQ2_XXS, IQ2_XS, IQ3_S)")
    ap.add_argument("--engine-dir", default=str(DEFAULT_ENGINE_DIR), help="Extracted strata-nemochonk 0.1.94 dir")
    ap.add_argument("--control-dir", default=str(DEFAULT_CONTROL_DIR), help="Extracted strata-control 0.1.94 dir")
    ap.add_argument("--no-draft", action="store_true", help="Disable DMTP-5 speculative drafter")
    ap.add_argument("--ctx", type=int, default=DEFAULT_CTX, help="Context length (default: 65536)")
    ap.add_argument(
        "--vram-reserve-mib",
        type=int,
        default=DEFAULT_VRAM_RESERVE_MIB,
        help="Desktop VRAM reserve in MiB (default: 1400 -> >= 1.1 GiB free at peak on 12 GB GPUs)",
    )
    ap.add_argument(
        "--reasoning-budget",
        type=int,
        default=DEFAULT_REASONING_BUDGET,
        help="Default server-side [THINK] token cap (0 = uncapped; default: 4096 for OpenCode/1-shot safety)",
    )
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--strict-port", action="store_true", help="Fail instead of falling back if port is busy")
    ap.add_argument("--ram-headroom", type=float, default=DEFAULT_RAM_HEADROOM_GB, help="OS RAM margin for cgroup cap (GiB)")
    ap.add_argument("--no-cgroup", action="store_true", help="Disable systemd-run cgroup v2 memory cap")
    ap.add_argument("--extra-args", default="", help="Extra flags passed to strata-nemochonk")
    ap.add_argument("--allow-unsafe", action="store_true", help="Bypass blocking VRAM/GPU guardrails")
    ap.add_argument("--dry-run", action="store_true", help="Print resolved config, guardrails, and command without launching")
    args = ap.parse_args()

    engine_dir = Path(args.engine_dir).expanduser().resolve()
    control_dir = Path(args.control_dir).expanduser().resolve()
    gpu = detect_gpu()
    mem = detect_memory()

    if args.doctor:
        return print_doctor(gpu, mem, engine_dir, control_dir, DEFAULT_MODELS_DIR)

    warns, errs = check_guardrails(
        gpu,
        mem,
        args.ctx,
        args.vram_reserve_mib,
        allow_unsafe=args.allow_unsafe,
    )
    if errs:
        for e in errs:
            print(f"[BLOCK] {e}", file=sys.stderr)
        return 2

    ncx_bin = engine_dir / "strata-nemochonk"
    ctrl_bin = control_dir / "bin" / "strata"
    if not ncx_bin.is_file() or not ctrl_bin.is_file():
        print("[ERROR] Strata 0.1.94 NemoChonk binaries not installed. Run: make setup-nemochonk", file=sys.stderr)
        return 2

    gguf = discover_nemochonk_gguf(explicit=args.model, quant_pref=args.quant)
    if gguf is None:
        print("[ERROR] No NemoChonk GSQ-RCO GGUF found. Run: make setup-nemochonk", file=sys.stderr)
        return 2

    dmtp5_path, tok_dir = discover_companions(gguf)
    if tok_dir is None:
        print(f"[ERROR] Missing Tekken v15 tokenizer beside {gguf}. Run: make setup-nemochonk", file=sys.stderr)
        return 2
    if args.no_draft:
        dmtp5_path = None

    if args.strict_port:
        if not is_port_free(args.port, args.host):
            print(f"[ERROR] Port {args.host}:{args.port} is already in use (--strict-port).", file=sys.stderr)
            return 2
        port = args.port
    else:
        port = find_free_port(args.port, args.host)
    extra_list = shlex.split(args.extra_args) if args.extra_args.strip() else []
    profile_cfg = build_nemochonk_profile(
        engine_dir=engine_dir,
        control_dir=control_dir,
        model_gguf=gguf,
        tokenizer_dir=tok_dir,
        dmtp5_path=dmtp5_path,
        host=args.host,
        port=port,
        ctx_size=args.ctx,
        vram_reserve_mib=args.vram_reserve_mib,
        reasoning_budget=args.reasoning_budget,
        extra_args=extra_list,
    )

    profile_path = Path(tempfile.gettempdir()) / f"strata-lab-nemochonk-{port}.json"
    if not args.dry_run:
        profile_path.write_text(json.dumps(profile_cfg, indent=2) + "\n", encoding="utf-8")

    raw_cmd, flag_notes = build_serve_command(
        control_dir=control_dir,
        profile_path=profile_path,
        host=args.host,
        port=port,
        vram_reserve_mib=args.vram_reserve_mib,
        ctx_size=args.ctx,
        dmtp5_path=dmtp5_path,
        reasoning_budget=args.reasoning_budget,
        model_gguf=gguf,
    )
    final_cmd, guard_notes = wrap_with_linux_guardrails(
        raw_cmd,
        mem,
        ram_headroom_gb=args.ram_headroom,
        no_cgroup=args.no_cgroup,
    )

    print("=" * 76)
    print("  strata-lab — Safe NemoChonk-Nano-95B Launcher & Guardrails")
    print("=" * 76)
    print(f"  GPU / VRAM : {gpu.name} (SM {gpu.compute_cap}) | {gpu.vram_free_gb:.2f}/{gpu.vram_total_gb:.2f} GiB free")
    print(f"  RAM        : {mem.ram_available_gb:.1f}/{mem.ram_total_gb:.1f} GiB available")
    print(f"  Model      : {gguf.name} | Context: {args.ctx:,} | DMTP-5: {'ON' if dmtp5_path else 'OFF'}")
    for w in warns:
        print(f"  [WARN] {w}")
    print("\n[FLAGS]")
    for k, desc in guard_notes + flag_notes:
        print(f"  {k:<36} -> {desc}")
    print("\n[COMMAND]")
    print("  " + " ".join(shlex.quote(c) for c in final_cmd))

    if args.dry_run:
        return 0

    try:
        os.execvp(final_cmd[0], final_cmd)
    except OSError as exc:
        print(f"[ERROR] Failed to launch NemoChonk: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
