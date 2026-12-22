#!/usr/bin/env python3
"""
strata-lab — Automated Setup & Bundle Preparation (Pure Python 3 Stdlib)

Downloads and SHA-256 verifies:
  1. JetBrains-Hardware/Strata prebuilt Linux x64 binaries + CUDA 13.5 runtime
  2. incoai/Qwen4-35B-A3B-DFlash2 packed into q4_0-selq4.pack (~213 MiB)
  3. Unsloth Qwen4-35B-A3B GGUF (UD-Q3_K_XL default or UD-IQ4_XS) + mmproj-BF16.gguf
     (or links existing local GGUF shards without re-downloading 30 GB!)
  4. Prepares the cached Strata bundle (trunk40.gguf + pack/ + hardlinked PLE)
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

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from run_strata_safe import (  # noqa: E402
    DEFAULT_BUNDLES_DIR,
    DEFAULT_DFLASH2_PACK,
    DEFAULT_ENGINE_DIR,
    detect_gpu,
    detect_memory,
    print_doctor,
)

STRATA_RELEASE_TAG = "junie-0385cd90c"
STRATA_RELEASE_BASE = f"https://github.com/JetBrains-Hardware/Strata/releases/download/{STRATA_RELEASE_TAG}"
STRATA_ARCHIVES = (
    "strata-0385cd90c-bin-ubuntu-cuda-13.5-x64.tar.gz",
    "cudart-strata-bin-ubuntu-cuda-13.5-x64.tar.gz",
)
INCOAI_BASE = "https://huggingface.co/incoai/Qwen4-35B-A3B-DFlash2/resolve/main"
UNSLOTH_BASE = "https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/resolve/main"


def download_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if shutil.which("curl"):
        subprocess.run(["curl", "-fL", "--retry", "5", "-C", "-", url, "-o", str(dest)], check=True)
        return
    req = urllib.request.Request(url, headers={"User-Agent": "strata-lab/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp, dest.open("wb") as out:
        shutil.copyfileobj(resp, out, length=1024 * 1024)


def verify_sha256(file_path: Path, sha_file: Path) -> None:
    expected = sha_file.read_text(encoding="utf-8").strip().split()[0].lower()
    h = hashlib.sha256()
    with file_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    actual = h.hexdigest().lower()
    if actual != expected:
        file_path.unlink(missing_ok=True)
        raise RuntimeError(f"SHA-256 mismatch for {file_path.name}: expected {expected}, got {actual}")
    print(f"[OK] SHA-256 verified: {file_path.name}")


def install_engine(engine_dir: Path) -> None:
    if (engine_dir / "strata").is_file() and (engine_dir / "libcudart.so.13").is_file():
        print(f"[OK] Strata engine already installed at {engine_dir}")
        return
    engine_dir.mkdir(parents=True, exist_ok=True)
    dl_dir = engine_dir.parent
    for name in STRATA_ARCHIVES:
        tar_path = dl_dir / name
        sha_path = dl_dir / f"{name}.sha256"
        print(f"[INFO] Downloading {name}...")
        download_file(f"{STRATA_RELEASE_BASE}/{name}.sha256", sha_path)
        download_file(f"{STRATA_RELEASE_BASE}/{name}", tar_path)
        verify_sha256(tar_path, sha_path)
        print(f"[INFO] Extracting {name} -> {engine_dir}")
        with tarfile.open(tar_path, "r:gz") as tf:
            tf.extractall(engine_dir)
        tar_path.unlink(missing_ok=True)
        sha_path.unlink(missing_ok=True)
    print(f"[OK] Strata engine ready in {engine_dir}")


def install_dflash2(engine_dir: Path, pack_path: Path) -> None:
    if pack_path.is_file():
        print(f"[OK] DFlash2 pack already ready: {pack_path}")
        return
    raw_dir = pack_path.parent / "_raw_incoai"
    raw_dir.mkdir(parents=True, exist_ok=True)
    cfg = raw_dir / "config.json"
    weights = raw_dir / "model.safetensors"
    print("[INFO] Downloading incoai/Qwen4-35B-A3B-DFlash2 (~754 MiB)...")
    download_file(f"{INCOAI_BASE}/config.json", cfg)
    download_file(f"{INCOAI_BASE}/model.safetensors", weights)

    py_bin = engine_dir / "python" / "bin" / "python3"
    packer = engine_dir / "server" / "tools" / "dflash2_pack.py"
    pack_path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [str(py_bin), "-I", "-B", str(packer), str(weights), str(cfg), str(pack_path), "--q4_0", "--q4_0-selector"],
        check=True,
    )
    shutil.rmtree(raw_dir, ignore_errors=True)
    print(f"[OK] Packed Slim DFlash2 -> {pack_path}")


def prepare_model_bundle(
    engine_dir: Path,
    quant: str,
    source_gguf: str,
    ple_gguf: str,
    mmproj_path: str,
    bundles_dir: Path,
) -> Path:
    models_dir = REPO_ROOT / "models"
    if source_gguf:
        shard1 = Path(source_gguf).expanduser().resolve()
        if not shard1.is_file():
            raise FileNotFoundError(f"Source GGUF not found: {shard1}")
        bundle_name = shard1.name.replace("-00001-of-00002.gguf", "").replace(".gguf", "")
        shard2 = Path(ple_gguf).expanduser().resolve() if ple_gguf else shard1.with_name(
            shard1.name.replace("-00001-of-00002.gguf", "-00002-of-00002.gguf")
        )
    else:
        qdir = models_dir / quant
        shard1 = qdir / f"Qwen4-35B-A3B-{quant}-00001-of-00002.gguf"
        shard2 = qdir / f"Qwen4-35B-A3B-{quant}-00002-of-00002.gguf"
        bundle_name = f"Qwen4-35B-A3B-{quant}"
        if not shard1.is_file():
            print(f"[INFO] Downloading {shard1.name}...")
            download_file(f"{UNSLOTH_BASE}/{quant}/{shard1.name}", shard1)
        if not shard2.is_file():
            # Reuse identical Engram shard from another downloaded quant via hardlink if available
            existing_ple = next(models_dir.glob("*/Qwen4-35B-A3B-*-00002-of-00002.gguf"), None)
            if existing_ple is not None and existing_ple != shard2:
                shard2.parent.mkdir(parents=True, exist_ok=True)
                shard2.hardlink_to(existing_ple)
                print(f"[OK] Hardlinked identical Engram shard from {existing_ple.parent.name}")
            else:
                print(f"[INFO] Downloading {shard2.name} (10.73 GiB Engram)...")
                download_file(f"{UNSLOTH_BASE}/{quant}/{shard2.name}", shard2)

    mmproj = Path(mmproj_path).expanduser().resolve() if mmproj_path else (models_dir / "mmproj" / "mmproj-BF16.gguf")
    if not mmproj.is_file():
        print("[INFO] Downloading Qwen4 Vision projector mmproj-BF16.gguf (861 MiB)...")
        download_file(f"{UNSLOTH_BASE}/mmproj-BF16.gguf", mmproj)

    out_bundle = bundles_dir / bundle_name
    if (out_bundle / "qwen4-bundle.json").is_file() and (out_bundle / "trunk40.gguf").is_file():
        print(f"[OK] Strata bundle already prepared: {out_bundle}")
        return out_bundle

    py_bin = engine_dir / "python" / "bin" / "python3"
    prep = engine_dir / "server" / "prepare_qwen4_gguf.py"
    cmd = [
        str(py_bin), "-I", "-B", str(prep),
        "--gguf", str(shard1),
        "--out", str(out_bundle),
        "--link-ple", "--no-sha256", "--force",
    ]
    if shard2.is_file():
        cmd.extend(["--ple-gguf", str(shard2)])
    if mmproj.is_file():
        cmd.extend(["--mmproj", str(mmproj)])
    print(f"[INFO] Preparing Strata bundle -> {out_bundle} (takes ~30s)...")
    subprocess.run(cmd, check=True)
    return out_bundle


def main() -> int:
    ap = argparse.ArgumentParser(description="Setup JetBrains Strata engine, DFlash2, and Qwen4 bundle")
    ap.add_argument("--quant", default="UD-Q3_K_XL", help="Unsloth Qwen4 quant to download (default: UD-Q3_K_XL)")
    ap.add_argument("--source-gguf", default="", help="Use an existing local Qwen4 shard-1 GGUF instead of downloading")
    ap.add_argument("--ple-gguf", default="", help="Optional explicit shard-2 Engram GGUF path")
    ap.add_argument("--mmproj", default="", help="Optional explicit mmproj-BF16.gguf path")
    ap.add_argument("--engine-only", action="store_true", help="Install only Strata binaries + DFlash2 pack")
    args = ap.parse_args()

    gpu = detect_gpu()
    mem = detect_memory()
    print_doctor(gpu, mem, DEFAULT_ENGINE_DIR, DEFAULT_BUNDLES_DIR, DEFAULT_DFLASH2_PACK if DEFAULT_DFLASH2_PACK.is_file() else None)

    install_engine(DEFAULT_ENGINE_DIR)
    install_dflash2(DEFAULT_ENGINE_DIR, DEFAULT_DFLASH2_PACK)
    if not args.engine_only:
        prepare_model_bundle(
            DEFAULT_ENGINE_DIR,
            quant=args.quant,
            source_gguf=args.source_gguf,
            ple_gguf=args.ple_gguf,
            mmproj_path=args.mmproj,
            bundles_dir=DEFAULT_BUNDLES_DIR,
        )
    print("\n[DONE] Ready! Run `make server` (OpenAI API / OpenCode), `make web` (browser chat), or `make chat` (terminal TUI).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
