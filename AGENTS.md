# AGENTS.md — Repository Guide for AI Coding Agents (`strata-lab`)

`strata-lab` is the companion consumer-RTX high-throughput lab built around **JetBrains' open-source Strata fork** (`JetBrains-Hardware/Strata`, CUDA `sm_80/86/89/120`), running `Qwen4-35B-A3B` (`UD-Q3_K_XL` / `UD-IQ4_XS` + 20.5B Engram + Slim `incoai` DFlash2 + Vision) on 12–24 GB NVIDIA Ampere/Ada/Blackwell GPUs with kernel OOM protection, a zero-dependency Dark-Glass Web Chat UI, a streaming Terminal TUI, OpenCode v2 config, and execution-verified coding & filled-context benchmarks.

*(Looking for universal GGUF mode, 6 GB GTX Turing `sm_75`, Cybersec LoRA hot-toggle, or macOS Apple Silicon? Use the sibling repo `qwen4-turing-lab`.)*

## Core Constraints (Do Not Break)
- **Zero third-party Python dependencies** in all repository scripts (`scripts/run_strata_safe.py`, `scripts/setup_strata.py`, `scripts/web_chat.py`, `scripts/chat_tui.py`, `scripts/coding_eval.py`, `scripts/bench_strata.py`, `scripts/git_guard.py`, `tests/test_strata_launcher.py`). Pure Python 3 stdlib only. (Strata itself uses its isolated bundled Python under `engine/junie-cuda135/python/`.)
- **Never commit engine binaries, CUDA runtimes, model weights, or converted bundles** (`engine/`, `models/`, `bundles/`, `results/`, `*.gguf`, `*.pack`, `*.safetensors`, `*.bin`).
- **Always wrap Strata launches with Linux kernel OOM guardrails** (`systemd-run --user --scope` with `MemorySwapMax=0` + `choom -n +900`) and reserve desktop VRAM (`--vram-reserve-mib 1024` default) so GNOME/desktop never freezes.
- **Language:** Keep all Markdown documentation, commit messages, and UI defaults in **English**.
- **Privacy & Hygiene:** Never bypass Git hooks (`--no-verify` is forbidden). Activate hooks once per clone via `make install-hooks`. Never commit personal paths, secrets, or `.private-denylist` terms.

## Key Files
- `scripts/run_strata_safe.py` — GPU/VRAM pre-flight, SM >= 8.0 check, bundle/DFlash2 auto-discovery, cgroup v2 (`MemorySwapMax=0`) + `choom`, port fallback, `--doctor`, `--dry-run`.
- `scripts/setup_strata.py` — Downloads & SHA-256 verifies `JetBrains-Hardware/Strata` Linux x64 release + `cudart`, packs `incoai/Qwen4-35B-A3B-DFlash2` (`q4_0-selq4.pack`), downloads/hardlinks Qwen4 GGUF + `mmproj-BF16.gguf`, and builds the cached Strata bundle.
- `scripts/web_chat.py` — Pure-stdlib local Dark-Glass Web Chat UI + SSE streaming proxy (`127.0.0.1:19239` → Strata `127.0.0.1:19238/v1`), with Thinking drawer, image paste/upload (Vision), and live VRAM/RAM/tok/s telemetry.
- `scripts/chat_tui.py` — Pure-stdlib streaming terminal chat TUI with `--ensure-server`.
- `scripts/coding_eval.py` & `scripts/bench_strata.py` — Execution-verified 8-task Python coding suite, filled-context degradation curve (`4K → 256K+`), and 5-workload warm A/B harness.
- `scripts/git_guard.py` & `.githooks/` — Deterministic privacy & syntax guard.

## Required Checks Before Commit / Push
1. `make test` (`py_compile` + `unittest`)
2. `make doctor` and `make dry` (plus `make dry CTX=512000`)
3. `make privacy-check` (and never `--no-verify`)
4. Keep executable permissions (`chmod +x`) on `scripts/*.py` and `.githooks/*`.
