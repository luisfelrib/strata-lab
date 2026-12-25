#!/usr/bin/env python3
"""
strata-lab — Automated NemoChonk-Nano-95B-A7B Setup (Pure Python 3 Stdlib)

Downloads and SHA-256 verifies:
  1. Niko1221/Strata v0.2.42 (0.1.94) Linux x64 CUDA 13 `strata-nemochonk` + `strata-control`
  2. Official ISTA-DASLab NemoChonk-Nano-95B-A7B-Preview GSQ-RCO GGUF
     (default: IQ2_XXS, 26.21 GiB, 95.8% recovery — fits 12 GB VRAM + 32 GB RAM)
  3. Official Strata DMTP-5 lossless speculative drafter (1.00 GiB) + Tekken v15 tokenizer
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path
from typing import Dict, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import model_storage as ms  # noqa: E402
from run_nemochonk_safe import (  # noqa: E402
    DEFAULT_CONTROL_DIR,
    DEFAULT_ENGINE_DIR,
    DEFAULT_MODEL_SUBDIR,
    DMTP5_FILENAME,
    TOKENIZER_FILES,
    print_doctor,
)
from run_strata_safe import detect_gpu, detect_memory  # noqa: E402

STRATA_UPSTREAM_TAG = "v0.2.42"
STRATA_ENGINE_VERSION = "0.1.94"
STRATA_RELEASE_BASE = f"https://github.com/Niko1221/Strata/releases/download/{STRATA_UPSTREAM_TAG}"
NEMOCHONK_ARCHIVE = f"strata-nemochonk-{STRATA_ENGINE_VERSION}-linux-x86_64-cuda-cuda13.tar.gz"
CONTROL_ARCHIVE = f"strata-control-{STRATA_ENGINE_VERSION}-linux-x86_64.tar.gz"

GSQRCO_HF_BASE = "https://huggingface.co/ISTA-DASLab/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-GGUF/resolve/main"
STRATA_HF_BASE = "https://huggingface.co/strata-engine/NemoChonk-Nano-95B-A7B-Preview-Strata/resolve/main"

# Official verified byte sizes and SHA-256 digests from ISTA-DASLab & Strata v0.2.42
GSQRCO_QUANTS: Dict[str, Tuple[str, int, str]] = {
    "IQ2_XXS": (
        "NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ2_XXS.gguf",
        28_141_301_344,
        "b989bc6f1353aae89e4678e8c46031fb3d699c4a245674e8d875a4c1f46b7906",
    ),
    "IQ2_XS": (
        "NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ2_XS.gguf",
        31_086_095_968,
        "4ad38de37c7f537aa6ee4d23699a890f2b1fd05d9c91f53325353e8d74a1c3f1",
    ),
    "IQ2_S": (
        "NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ2_S.gguf",
        34_051_706_464,
        "b069ce9b8cccaf8d7fd03c632e9558d175b5d6b530da5990813cab9360bf99df",
    ),
    "IQ3_XXS": (
        "NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ3_XXS.gguf",
        37_009_231_456,
        "2cf406d8e2e4d1ac09012c77a5e47a0933ff91d2a80b174dffa058328ec186d6",
    ),
    "IQ3_S": (
        "NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ3_S.gguf",
        39_965_122_144,
        "39f1a2f2c07d827973a198e65a7ede995d5e137cf6562e0012c11c0c988894c8",
    ),
}

DMTP5_SIZE = 1_075_544_064
DMTP5_SHA256 = "af6e03223b72cf7533fee38bd378751f35c94bb081b6051ea75d68ab227aa86a"


def download_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if shutil.which("curl"):
        subprocess.run(["curl", "-fL", "--retry", "5", "-C", "-", url, "-o", str(dest)], check=True)
        return
    req = urllib.request.Request(url, headers={"User-Agent": "strata-lab/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp, dest.open("wb") as out:
        shutil.copyfileobj(resp, out, length=1024 * 1024)


def verify_sha256_hex(file_path: Path, expected_hex: str) -> None:
    h = hashlib.sha256()
    with file_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    actual = h.hexdigest().lower()
    if actual != expected_hex.lower():
        raise RuntimeError(
            f"SHA-256 mismatch for {file_path.name}: expected {expected_hex.lower()}, got {actual}"
        )
    print(f"[OK] SHA-256 verified: {file_path.name}")


def install_engines(engine_dir: Path, control_dir: Path) -> None:
    dl_dir = engine_dir.parent
    dl_dir.mkdir(parents=True, exist_ok=True)

    if (engine_dir / "strata-nemochonk").is_file() and (engine_dir / "libcudart.so.13").is_file():
        print(f"[OK] strata-nemochonk engine already installed at {engine_dir}")
    else:
        tar_path = dl_dir / NEMOCHONK_ARCHIVE
        print(f"[INFO] Downloading {NEMOCHONK_ARCHIVE}...")
        download_file(f"{STRATA_RELEASE_BASE}/{NEMOCHONK_ARCHIVE}", tar_path)
        engine_dir.mkdir(parents=True, exist_ok=True)
        print(f"[INFO] Extracting -> {engine_dir}")
        with tarfile.open(tar_path, "r:gz") as tf:
            tf.extractall(engine_dir)
        tar_path.unlink(missing_ok=True)
        print(f"[OK] strata-nemochonk ready in {engine_dir}")

    if (control_dir / "bin" / "strata").is_file():
        print(f"[OK] strata-control already installed at {control_dir}")
    else:
        tar_path = dl_dir / CONTROL_ARCHIVE
        print(f"[INFO] Downloading {CONTROL_ARCHIVE}...")
        download_file(f"{STRATA_RELEASE_BASE}/{CONTROL_ARCHIVE}", tar_path)
        control_dir.mkdir(parents=True, exist_ok=True)
        print(f"[INFO] Extracting -> {control_dir}")
        with tarfile.open(tar_path, "r:gz") as tf:
            tf.extractall(control_dir)
        tar_path.unlink(missing_ok=True)
        print(f"[OK] strata-control ready in {control_dir}")


def resolve_models_dir(explicit: str = "") -> Path:
    repo_models = REPO_ROOT / "models"
    if explicit.strip():
        if explicit.strip().lower() == "local":
            ms.save_storage_config(None)
            repo_models.mkdir(parents=True, exist_ok=True)
            return repo_models
        target = Path(explicit).expanduser().resolve()
        ms.save_storage_config(target)
        ms.sync_repo_model_links(repo_models, target)
        return target

    shared = ms.resolve_shared_models_dir()
    if shared is not None:
        ms.sync_repo_model_links(repo_models, shared)
        return shared

    default_shared = ms.get_default_shared_dir()
    ms.save_storage_config(default_shared)
    ms.sync_repo_model_links(repo_models, default_shared)
    return default_shared


def install_model_files(
    models_root: Path,
    quant: str,
    *,
    with_dmtp5: bool = True,
    verify: bool = True,
) -> Path:
    q_key = quant.upper()
    if q_key not in GSQRCO_QUANTS:
        raise ValueError(f"Unsupported quant '{quant}'. Choose from: {', '.join(GSQRCO_QUANTS)}")

    gguf_name, expected_bytes, expected_sha = GSQRCO_QUANTS[q_key]
    model_dir = models_root / DEFAULT_MODEL_SUBDIR
    tok_dir = model_dir / "tokenizer"
    tok_dir.mkdir(parents=True, exist_ok=True)

    for fname in TOKENIZER_FILES:
        dest = tok_dir / fname
        if not dest.is_file():
            print(f"[INFO] Downloading tokenizer/{fname}...")
            download_file(f"{STRATA_HF_BASE}/tokenizer/{fname}", dest)
    print(f"[OK] Tokenizer ready in {tok_dir}")

    if with_dmtp5:
        dmtp_path = model_dir / DMTP5_FILENAME
        if dmtp_path.is_file() and dmtp_path.stat().st_size == DMTP5_SIZE:
            print(f"[OK] DMTP-5 drafter already present: {dmtp_path}")
        else:
            print(f"[INFO] Downloading {DMTP5_FILENAME} (~1.00 GiB)...")
            download_file(f"{STRATA_HF_BASE}/{DMTP5_FILENAME}", dmtp_path)
            if verify:
                verify_sha256_hex(dmtp_path, DMTP5_SHA256)

    gguf_path = model_dir / gguf_name
    if gguf_path.is_file() and gguf_path.stat().st_size == expected_bytes:
        print(f"[OK] GGUF already present ({expected_bytes / (1024**3):.2f} GiB): {gguf_path}")
    else:
        print(f"[INFO] Downloading {gguf_name} ({expected_bytes / (1024**3):.2f} GiB)...")
        download_file(f"{GSQRCO_HF_BASE}/{gguf_name}", gguf_path)
        if verify:
            verify_sha256_hex(gguf_path, expected_sha)

    ms.sync_repo_model_links(REPO_ROOT / "models", models_root)
    return gguf_path


def main() -> int:
    ap = argparse.ArgumentParser(description="Setup NemoChonk-Nano-95B-A7B GSQ-RCO on Strata v0.2.42")
    ap.add_argument(
        "--quant",
        choices=list(GSQRCO_QUANTS.keys()),
        default="IQ2_XXS",
        help="Official ISTA-DASLab GSQ-RCO quant (default: IQ2_XXS = 26.21 GiB for 12 GB VRAM + 32 GB RAM)",
    )
    ap.add_argument("--models-dir", default="", help="Shared models dir (or 'local' for ./models)")
    ap.add_argument("--engine-dir", default=str(DEFAULT_ENGINE_DIR))
    ap.add_argument("--control-dir", default=str(DEFAULT_CONTROL_DIR))
    ap.add_argument("--engine-only", action="store_true", help="Install Strata 0.1.94 binaries only")
    ap.add_argument("--no-dmtp5", action="store_true", help="Skip 1.00 GiB DMTP-5 speculative drafter")
    ap.add_argument("--skip-verify", action="store_true", help="Skip SHA-256 verification after download")
    args = ap.parse_args()

    gpu = detect_gpu()
    mem = detect_memory()
    print(f"[INFO] Host GPU: {gpu.name} (SM {gpu.compute_cap}, {gpu.vram_total_gb:.1f} GiB) | RAM: {mem.ram_total_gb:.1f} GiB")

    engine_dir = Path(args.engine_dir).expanduser().resolve()
    control_dir = Path(args.control_dir).expanduser().resolve()
    install_engines(engine_dir, control_dir)

    if not args.engine_only:
        models_root = resolve_models_dir(args.models_dir)
        install_model_files(
            models_root,
            args.quant,
            with_dmtp5=not args.no_dmtp5,
            verify=not args.skip_verify,
        )

    print_doctor(gpu, mem, engine_dir, control_dir, REPO_ROOT / "models")
    print("\n[READY] Next steps:")
    print("  make dry-nemochonk      # inspect guardrails & resolved Strata 0.1.94 plan")
    print("  make server-nemochonk   # start guarded OpenAI/Anthropic API + Web UI on :19242")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
