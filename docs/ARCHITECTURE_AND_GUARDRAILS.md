# Architecture, Strata Mechanics & Kernel Guardrails

## Why Strata Is `1.7–2.9×` Faster on 12 GB Ampere+ GPUs

Running `Qwen4-35B-A3B` (`35B` MoE + `20.5B` Engram = `56B` total parameters) on a `12 GB` GPU with `32 GB` DDR4 RAM hits three bottlenecks in traditional engines: PCIe expert stalls, host-RAM KV latency at `128K–500K`, and speculative draft VRAM bloat. JetBrains' Strata fork (`junie-0385cd90c`) attacks all three simultaneously:

```text
RTX 3060 12 GB (~11.4 GiB free on desktop)
 ├─ 1.00 GiB  Reserved for GNOME / Wayland / Browser (--vram-reserve-mib 1024)
 ├─ ~2.2 GiB  Dense core (30x Gated DeltaNet + 10x QSA + shared experts + arena)
 ├─ 0.21 GiB  Slim DFlash2 block-diffusion drafter (q4_0-selq4.pack, 0 MiB extra LM head!)
 ├─ ~0.9 GiB  Compact INT8 resident KV hot window (--kv int8 --kv-resident 16384) + Vision mmproj
 └─ ~6.5 GiB  Dynamic GPU Resident Expert Pool + adaptive rotation
                ↕  O(1) pointer flip (1 GiB RAM shadow pool + background idle D2H backup)
Host DDR4 (~19.4–23.1 GiB pinned on 32 GB host, Swap=0)
 ├─ Full 256-expert MoE pool + 1 GiB background shadow buffer (--resident-shadow-mb 1024 --shadow-bg-d2h 32)
 └─ INT8 Sparse KV spillover (304K–500K) with 1-layer-early async H2D prefetch (--kv-early-pf on --kv-early-lead 1)
                ↕  Sparse row reads (~KB/token, direct NVMe I/O)
NVMe SSD (0 GiB pinned in RAM/VRAM)
 └─ 10.73 GiB Engram PLE table (--ple-io direct, hardlinked once across quants & repos)
```

### The Five Engine Wins Activated by `run_strata_safe.py`
1. **1 GiB Background Shadow Pool (`--resident-shadow-mb 1024 --shadow-bg-d2h 32`):** copies cold GPU experts back to RAM during idle PCIe windows so expert cache swaps become instant `O(1)` pointer flips without stalling decode — saving ~10 GiB RAM vs full mirroring.
2. **1-Layer-Early Sparse KV Prefetch (`--kv-early-pf on --kv-early-lead 1`):** prefetches needed sparse QSA KV pages one layer ahead over PCIe, cutting host-RAM stalls by `50–80%` with bit-exact output (`101 tok/s` code decode at `328,716` real filled tokens!).
3. **Slim DFlash2 (`213 MiB`, `0 MiB` extra LM head, `--draft-vocab en`):** reuses the main model's output projection (`0 MiB` duplicate LM head) and adds `1,024` dynamic prompt-context rows to the pruned English draft vocabulary — delivering `~3.4–4.0 tok/step` across English code, JSON, and Portuguese chat.
4. **Native `sm_86` Tensor-Core & Fused Kernels:** dedicated `dense_tc`, `mid_chain`, `gdn_window`, and `qsa_par3` kernels deliver `1,814–2,318 tok/s` cold prefill (`2.65–2.90×` faster than `llama.cpp` on the same GPU).
5. **Direct NVMe PLE (`--ple-io direct`):** streams the `10.73 GiB` Engram table directly from NVMe without polluting the OS page cache.

---

## `strata-lab` Safety Guardrails

| Guardrail | Mechanism | Why It Matters |
| :--- | :--- | :--- |
| **Hard RAM Ceiling (`Swap=0`)** | `systemd-run --user --scope -p MemoryHigh=<T-6G> -p MemoryMax=<T-4G> -p MemorySwapMax=0` | Prevents runaway memory pressure from freezing GNOME/Wayland or thrashing NVMe swap |
| **OOM Victim Pinning** | `choom -n +900 --` | If host RAM is ever exhausted by another app, Linux sacrifices only the LLM process |
| **Desktop VRAM Reserve** | `--vram-reserve-mib 1024` + `nvidia-smi` pre-flight (`>= 7.5 GiB` free) | Blocks accidental double-launches and keeps `>= 1.0 GiB` free for monitors & browser |
| **SM Architecture Check** | `nvidia-smi compute_cap` (`SM >= 8.0`) | Warns Turing (`SM 7.5`) users cleanly toward `qwen4-turing-lab` (`ik_llama.cpp`) |
| **Zero-Duplication Engram** | Hardlink (`ln`) across `models/` and `--link-ple` inside `bundles/` | The `10.73 GiB` Engram shard (`SHA-256 419b93856e79a6f23381...`) is bit-for-bit identical between `UD-Q3_K_XL` and `UD-IQ4_XS` — stored only **once** on disk |
| **Deterministic Privacy Guard** | `.githooks/pre-commit`, `commit-msg`, `pre-push` → `scripts/git_guard.py` | Blocks `engine/`, `models/`, `bundles/`, `results/`, `*.gguf`, `*.pack`, `*.so`, personal paths, secrets, and `.private-denylist` |
