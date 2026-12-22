#!/usr/bin/env python3
"""
strata-lab — Safe Launcher & Guardrails for JetBrains Strata (Qwen4-35B-A3B + Inkling-2-Mini)

Pure Python 3 stdlib only (zero third-party dependencies).
Protects consumer NVIDIA RTX desktops (12-24 GB VRAM + 32 GB RAM + NVMe) with:
  - Live nvidia-smi VRAM pre-flight & desktop display reserve (--vram-reserve-mib 1024 default)
  - Linux kernel OOM caps via systemd-run --user --scope (MemorySwapMax=0) + choom -n +900
  - Automatic bundle, DFlash2 (.pack), Vision (mmproj), and free-port discovery
  - Honest SM >= 8.0 check (Ampere / Ada / Blackwell)
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent

DEFAULT_ENGINE_DIR = REPO_ROOT / "engine" / "junie-cuda135"
DEFAULT_BUNDLES_DIR = REPO_ROOT / "bundles"
DEFAULT_DFLASH2_PACK = DEFAULT_BUNDLES_DIR / "dflash2" / "qwen4-35b-a3b-dflash2-incoai.q4_0-selq4.pack"
DEFAULT_PORT = 19238
DEFAULT_VRAM_RESERVE_MIB = 1024  # Keeps ~1.0 GiB free for GNOME/Wayland/browser smoothness
DEFAULT_RAM_HEADROOM_GB = 4.0    # Strata pins ~20.5-22.7 GiB RAM on 12 GB tier; 4 GiB OS margin on 32 GB hosts
MIN_RECOMMENDED_VRAM_FREE_GB = 7.5
MIN_RECOMMENDED_RAM_GB = 24.0

PRESET_CHOICES = ("auto", "12gb", "16gb", "24gb", "32gb", "off")
DRAFT_VOCAB_CHOICES = ("en", "latin", "default", "off")
VISION_CHOICES = ("on", "off")


@dataclasses.dataclass
class GPUInfo:
    detected: bool = False
    name: str = "None"
    vram_total_gb: float = 0.0
    vram_used_gb: float = 0.0
    vram_free_gb: float = 0.0
    compute_cap: str = "0.0"
    driver_version: str = ""
    temp_c: Optional[int] = None


@dataclasses.dataclass
class MemoryInfo:
    ram_total_gb: float = 0.0
    ram_available_gb: float = 0.0


def detect_gpu() -> GPUInfo:
    if not shutil.which("nvidia-smi"):
        return GPUInfo()
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,memory.used,memory.free,compute_cap,driver_version,temperature.gpu",
                "--format=csv,noheader,nounits",
            ],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=3,
        ).strip()
        if not out:
            return GPUInfo()
        parts = [p.strip() for p in out.splitlines()[0].split(",")]
        if len(parts) < 6:
            return GPUInfo()
        temp_c = int(parts[6]) if len(parts) >= 7 and parts[6].isdigit() else None
        return GPUInfo(
            detected=True,
            name=parts[0],
            vram_total_gb=round(float(parts[1]) / 1024.0, 2),
            vram_used_gb=round(float(parts[2]) / 1024.0, 2),
            vram_free_gb=round(float(parts[3]) / 1024.0, 2),
            compute_cap=parts[4],
            driver_version=parts[5],
            temp_c=temp_c,
        )
    except Exception:
        return GPUInfo()


def detect_memory() -> MemoryInfo:
    info: Dict[str, int] = {}
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                info[parts[0].rstrip(":")] = int(parts[1])
    except OSError:
        return MemoryInfo()
    return MemoryInfo(
        ram_total_gb=round(info.get("MemTotal", 0) / (1024.0 * 1024.0), 2),
        ram_available_gb=round(info.get("MemAvailable", 0) / (1024.0 * 1024.0), 2),
    )


def parse_sm_version(compute_cap: str) -> float:
    try:
        return float((compute_cap or "0.0").strip())
    except ValueError:
        return 0.0


def is_port_free(port: int, host: str = "127.0.0.1") -> bool:
    probe_host = "127.0.0.1" if host in ("0.0.0.0", "", "::") else host
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as c:
            c.settimeout(0.2)
            if c.connect_ex((probe_host, port)) == 0:
                return False
    except OSError:
        pass
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if hasattr(socket, "SO_REUSEPORT"):
            try:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
            except OSError:
                pass
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def find_free_port(preferred: int, host: str = "127.0.0.1", max_tries: int = 50) -> int:
    for p in range(preferred, preferred + max_tries):
        if is_port_free(p, host):
            return p
    return preferred


def supports_systemd_memory_cap() -> bool:
    if sys.platform != "linux" or not shutil.which("systemd-run"):
        return False
    try:
        proc = subprocess.run(
            ["systemd-run", "--user", "--scope", "-p", "MemoryMax=1G", "true"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=4,
        )
        return proc.returncode == 0
    except Exception:
        return False


def discover_bundle(
    explicit: str = "",
    quant_pref: str = "",
    bundles_dir: Path = DEFAULT_BUNDLES_DIR,
) -> Optional[Path]:
    """Finds a prepared Qwen4 Strata bundle (preferring UD-Q3_K_XL, then UD-IQ4_XS, then any bundle)."""
    if explicit.strip():
        return Path(explicit.strip()).expanduser().resolve()
    if not bundles_dir.is_dir():
        return None

    def _is_bundle(p: Path) -> bool:
        return p.is_dir() and ((p / "qwen4-bundle.json").is_file() or (p / "trunk40.gguf").is_file())

    if quant_pref.strip():
        qlow = quant_pref.strip().lower()
        for d in sorted(bundles_dir.iterdir()):
            if _is_bundle(d) and qlow in d.name.lower():
                return d

    for pref in ("ud-q3_k_xl", "ud-iq4_xs", "ud-q4_k_xl"):
        for d in sorted(bundles_dir.iterdir()):
            if _is_bundle(d) and pref in d.name.lower():
                return d

    for d in sorted(bundles_dir.iterdir()):
        if _is_bundle(d):
            return d
    return None


def discover_dflash2_pack(explicit: str = "", default_pack: Path = DEFAULT_DFLASH2_PACK) -> Optional[Path]:
    if explicit.strip():
        p = Path(explicit.strip()).expanduser().resolve()
        return p if p.exists() else None
    if default_pack.is_file():
        return default_pack
    d2_dir = default_pack.parent
    if d2_dir.is_dir():
        packs = sorted(p for p in d2_dir.iterdir() if p.is_file() and p.suffix == ".pack")
        if packs:
            return packs[0]
    return None


def resolve_preset(gpu: GPUInfo, preset: str = "auto") -> str:
    p = (preset or "auto").strip().lower()
    if p != "auto":
        return p
    if not gpu.detected:
        return "12gb"
    if gpu.vram_total_gb >= 28.0:
        return "32gb"
    if gpu.vram_total_gb >= 20.0:
        return "24gb"
    if gpu.vram_total_gb >= 14.5:
        return "16gb"
    return "12gb"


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
        msg = "No NVIDIA GPU detected via nvidia-smi. strata-lab requires an NVIDIA Ampere+ (SM >= 8.0) GPU."
        (warnings if allow_unsafe else errors).append(msg)
        return warnings, errors

    sm = parse_sm_version(gpu.compute_cap)
    if sm > 0.0 and sm < 8.0:
        msg = (
            f"Detected GPU '{gpu.name}' is SM {gpu.compute_cap} (< 8.0). "
            "Strata's fast CUDA kernels require Ampere+ (SM >= 8.0); for 6 GB Turing GPUs use qwen4-turing-lab (ik_llama.cpp)."
        )
        warnings.append(msg)

    if gpu.vram_free_gb < MIN_RECOMMENDED_VRAM_FREE_GB:
        msg = (
            f"Insufficient free VRAM: {gpu.vram_free_gb:.2f} GiB free "
            f"({gpu.vram_used_gb:.2f} GiB used by other apps), need >= {MIN_RECOMMENDED_VRAM_FREE_GB:.1f} GiB. "
            "Close heavy GPU apps or pass --allow-unsafe."
        )
        (warnings if allow_unsafe else errors).append(msg)

    if mem.ram_total_gb > 0 and mem.ram_total_gb < MIN_RECOMMENDED_RAM_GB:
        warnings.append(
            f"Host RAM is {mem.ram_total_gb:.1f} GiB (< 24 GiB). Strata pins ~20-23 GiB RAM for Qwen4 on 12 GB GPUs; "
            "watch RAM pressure or use smaller contexts."
        )

    if ctx_size > 524288:
        warnings.append(
            f"Requested context {ctx_size:,} exceeds validated 500K (512,000) budget on 12 GB + 32 GB RAM hosts."
        )

    if vram_reserve_mib < 512:
        warnings.append(
            f"--vram-reserve-mib {vram_reserve_mib} is below 512 MiB; desktop compositor may stutter under load."
        )

    return warnings, errors


def build_strata_command(
    *,
    run_strata_sh: Path,
    model_or_bundle: Path,
    preset: str,
    host: str,
    port: int,
    ctx_size: int,
    vram_reserve_mib: int,
    draft_pack: Optional[Path],
    draft_vocab: str,
    vision_enabled: bool,
    prepare_dir: Path,
    spec_k: int = 0,
    extra_args: Optional[List[str]] = None,
) -> Tuple[List[str], List[Tuple[str, str]]]:
    cmd: List[str] = [
        str(run_strata_sh),
        str(model_or_bundle),
        "--preset",
        preset,
        "--host",
        host,
        "--port",
        str(port),
        "--no-api-key",
        "--vram-reserve-mib",
        str(vram_reserve_mib),
        "--prepare-dir",
        str(prepare_dir),
    ]
    explanations: List[Tuple[str, str]] = [
        (f"model: {model_or_bundle.name}", "Prepared Strata Qwen4 bundle (or raw GGUF auto-prepared once)."),
        (f"--preset {preset}", "JetBrains Strata tuned tier (INT8 KV streaming, early KV prefetch, 1 GiB shadow pool, direct NVMe PLE)."),
        (f"--host {host} --port {port}", "Local OpenAI-compatible API (/v1/chat/completions, /v1/models, tool_calls, streaming)."),
        (f"--vram-reserve-mib {vram_reserve_mib}", "Reserves desktop/display headroom so GNOME/Wayland stays smooth."),
    ]

    if ctx_size > 0:
        cmd.extend(["--ctx-size", str(ctx_size)])
        explanations.append((f"--ctx-size {ctx_size}", "Explicit context window override (default 12 GB preset uses 311,296 / ~304K)."))

    if draft_pack is not None:
        cmd.extend(["--draft-model", str(draft_pack)])
        explanations.append((f"--draft-model {draft_pack.name}", "Slim DFlash2 block-diffusion drafter (213 MiB q4_0-selq4, 0 MiB extra LM head)."))
        if draft_vocab and draft_vocab != "off":
            cmd.extend(["--draft-vocab", draft_vocab])
            explanations.append((f"--draft-vocab {draft_vocab}", "Pruned draft vocabulary (+1,024 dynamic prompt-context rows for PT/code/mixed text)."))
        if spec_k > 0:
            cmd.extend(["--spec", str(spec_k)])
            explanations.append((f"--spec {spec_k}", "Draft block width override (preset default: 6 on 12 GB, 8 on 16+ GB)."))

    if not vision_enabled:
        cmd.append("--no-vision")
        explanations.append(("--no-vision", "Disables strata-vision multimodal projector."))
    else:
        explanations.append(("vision: auto", "Enables strata-vision when mmproj-BF16.gguf is present in the bundle."))

    if extra_args:
        cmd.extend(extra_args)
        explanations.append((" ".join(extra_args), "User-supplied extra flags."))

    return cmd, explanations


def wrap_with_linux_guardrails(
    cmd: List[str],
    mem: MemoryInfo,
    ram_headroom_gb: float = DEFAULT_RAM_HEADROOM_GB,
    no_cgroup: bool = False,
) -> Tuple[List[str], List[Tuple[str, str]]]:
    wrapped = list(cmd)
    notes: List[Tuple[str, str]] = []

    if sys.platform == "linux" and shutil.which("choom"):
        wrapped = ["choom", "-n", "+900", "--"] + wrapped
        notes.append(("choom -n +900 --", "OS OOM guardrail: sacrifices only the LLM process if memory ever runs dry."))

    if (not no_cgroup) and supports_systemd_memory_cap() and mem.ram_total_gb > 0:
        # Use total RAM minus headroom (Strata pins ~20.5-23 GiB and reclaims page cache cleanly)
        cap_gib = int(max(12.0, min(mem.ram_total_gb - ram_headroom_gb, mem.ram_total_gb - 2.0)))
        high_gib = max(10, cap_gib - 2)
        wrapped = [
            "systemd-run",
            "--user",
            "--scope",
            "-p",
            f"MemoryHigh={high_gib}G",
            "-p",
            f"MemoryMax={cap_gib}G",
            "-p",
            "MemorySwapMax=0",
            "--",
        ] + wrapped
        notes.insert(
            0,
            (
                f"cgroup MemoryMax={cap_gib}G (Swap=0)",
                f"Kernel guardrail: hard RAM ceiling leaving ~{ram_headroom_gb:.0f} GiB for desktop/terminal (zero swap).",
            ),
        )
    return wrapped, notes


def print_doctor(gpu: GPUInfo, mem: MemoryInfo, engine_dir: Path, bundles_dir: Path, draft_pack: Optional[Path]) -> int:
    run_sh = engine_dir / "run-strata.sh"
    bundle = discover_bundle(bundles_dir=bundles_dir)
    print("=" * 72)
    print("  strata-lab — Hardware & Installation Diagnostics")
    print("=" * 72)
    print(f"  GPU          : {gpu.name} (SM {gpu.compute_cap}, driver {gpu.driver_version or 'N/A'})")
    print(f"  VRAM         : {gpu.vram_free_gb:.2f} / {gpu.vram_total_gb:.2f} GiB free (used {gpu.vram_used_gb:.2f} GiB)")
    print(f"  RAM          : {mem.ram_available_gb:.1f} / {mem.ram_total_gb:.1f} GiB available")
    print(f"  Preset tier  : {resolve_preset(gpu, 'auto')}")
    print(f"  Strata bin   : {'OK -> ' + str(run_sh) if run_sh.is_file() else 'MISSING (run: make setup)'}")
    print(f"  DFlash2 pack : {'OK -> ' + str(draft_pack) if draft_pack else 'MISSING (run: make setup)'}")
    print(f"  Active bundle: {'OK -> ' + str(bundle) if bundle else 'NONE (run: make setup)'}")
    warns, errs = check_guardrails(gpu, mem, 311296, DEFAULT_VRAM_RESERVE_MIB)
    for w in warns:
        print(f"  [WARN] {w}")
    for e in errs:
        print(f"  [BLOCK] {e}")
    return 1 if errs else 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Safe guarded launcher for JetBrains Strata (Qwen4-35B-A3B)")
    ap.add_argument("--doctor", action="store_true", help="Print hardware & setup diagnostics and exit")
    ap.add_argument("--model", "--bundle", dest="model", default="", help="Prepared bundle dir or raw GGUF shard 1")
    ap.add_argument("--quant", default="", help="Preferred quant folder substring (e.g. UD-Q3_K_XL, UD-IQ4_XS)")
    ap.add_argument("--engine-dir", default=str(DEFAULT_ENGINE_DIR), help="Extracted Strata release directory")
    ap.add_argument("--draft-model", default="", help="Path to DFlash2 .pack file (empty = auto-detect)")
    ap.add_argument("--no-draft", action="store_true", help="Disable DFlash2 speculative drafting")
    ap.add_argument("--draft-vocab", choices=list(DRAFT_VOCAB_CHOICES), default="en", help="DFlash2 draft vocabulary")
    ap.add_argument("--spec", type=int, default=0, help="Draft block width override (0 = preset default)")
    ap.add_argument("--preset", choices=list(PRESET_CHOICES), default="auto", help="Strata VRAM preset")
    ap.add_argument("--ctx", type=int, default=0, help="Context size override (0 = preset 304K; e.g. 262144 or 512000)")
    ap.add_argument("--vram-reserve-mib", type=int, default=DEFAULT_VRAM_RESERVE_MIB, help="Free VRAM reserve for display (MiB)")
    ap.add_argument("--vision", choices=list(VISION_CHOICES), default="on", help="Enable/disable strata-vision (default: on)")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--strict-port", action="store_true", help="Fail instead of falling back if port is busy")
    ap.add_argument("--ram-headroom", type=float, default=DEFAULT_RAM_HEADROOM_GB, help="OS RAM margin for cgroup cap (GiB)")
    ap.add_argument("--no-cgroup", action="store_true", help="Disable systemd-run cgroup v2 memory cap")
    ap.add_argument("--extra-args", default="", help="Extra flags passed verbatim to run-strata.sh")
    ap.add_argument("--allow-unsafe", action="store_true", help="Bypass blocking VRAM/GPU guardrails")
    ap.add_argument("--dry-run", action="store_true", help="Print resolved guardrails and command without executing")
    args = ap.parse_args()

    gpu = detect_gpu()
    mem = detect_memory()
    engine_dir = Path(args.engine_dir).expanduser().resolve()
    run_sh = engine_dir / "run-strata.sh"
    draft_pack = None if args.no_draft else discover_dflash2_pack(args.draft_model)

    if args.doctor:
        return print_doctor(gpu, mem, engine_dir, DEFAULT_BUNDLES_DIR, draft_pack)

    bundle = discover_bundle(args.model, args.quant, DEFAULT_BUNDLES_DIR)
    eff_preset = resolve_preset(gpu, args.preset)
    warnings, errors = check_guardrails(gpu, mem, args.ctx or 311296, args.vram_reserve_mib, allow_unsafe=args.allow_unsafe)

    if not run_sh.is_file():
        msg = f"Strata launcher not found at {run_sh}. Run: make setup"
        (warnings if args.dry_run else errors).append(msg)

    if bundle is None or not bundle.exists():
        msg = "No prepared Strata bundle found in bundles/. Run: make setup (or pass --model /path/to/shard1.gguf)."
        (warnings if args.dry_run else errors).append(msg)

    effective_port = args.port
    if (not args.dry_run) and (not is_port_free(args.port, args.host)):
        for _ in range(10):
            time.sleep(0.2)
            if is_port_free(args.port, args.host):
                break
    if (not args.dry_run) and (not is_port_free(args.port, args.host)):
        if args.strict_port:
            errors.append(f"Port {args.port} is already in use (--strict-port).")
        else:
            effective_port = find_free_port(args.port + 1, args.host)
            warnings.append(f"Port {args.port} is busy — switching to free port {effective_port}.")

    target_model = bundle if bundle is not None else (DEFAULT_BUNDLES_DIR / "Qwen4-35B-A3B-UD-Q3_K_XL")
    extra_list = shlex.split(args.extra_args) if args.extra_args.strip() else []
    cmd, explanations = build_strata_command(
        run_strata_sh=run_sh,
        model_or_bundle=target_model,
        preset=eff_preset,
        host=args.host,
        port=effective_port,
        ctx_size=args.ctx,
        vram_reserve_mib=args.vram_reserve_mib,
        draft_pack=draft_pack,
        draft_vocab=args.draft_vocab,
        vision_enabled=(args.vision == "on"),
        prepare_dir=DEFAULT_BUNDLES_DIR,
        spec_k=args.spec,
        extra_args=extra_list,
    )
    exec_cmd, guard_notes = wrap_with_linux_guardrails(cmd, mem, args.ram_headroom, no_cgroup=args.no_cgroup)
    explanations = guard_notes + explanations

    print("=" * 76)
    print("  strata-lab — Safe Strata Launcher & Guardrails")
    print("=" * 76)
    print(f"  GPU / VRAM : {gpu.name} (SM {gpu.compute_cap}) | {gpu.vram_free_gb:.2f}/{gpu.vram_total_gb:.2f} GiB free")
    print(f"  RAM        : {mem.ram_available_gb:.1f}/{mem.ram_total_gb:.1f} GiB available")
    print(f"  Preset     : {eff_preset} | Context: {args.ctx or 311296:,} | Vision: {args.vision.upper()}")

    if warnings:
        print("\n[WARNINGS]")
        for w in warnings:
            print(f"  ! {w}")
    if errors:
        print("\n[BLOCKED BY GUARDRAIL]")
        for e in errors:
            print(f"  X {e}")
        return 2

    print("\n[FLAGS]")
    for flag_s, desc in explanations:
        print(f"  {flag_s:<36} -> {desc}")

    print("\n[COMMAND]")
    print("  " + " ".join(shlex.quote(tok) for tok in exec_cmd))

    if args.dry_run:
        return 0

    print(f"\n[INFO] Starting Strata OpenAI API on http://{args.host}:{effective_port}/v1 (Ctrl+C to stop)...", flush=True)
    os.execvp(exec_cmd[0], exec_cmd)
    return 0


if __name__ == "__main__":
    sys.exit(main())
