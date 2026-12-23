# Future Watchlist — `DeepSeek-V4.1-Flash-1214` (GSQ-RCO GGUF) on Upstream `Strata`

> **Status:** Deferred to future **RAM + VRAM + NVMe** hardware upgrades. Current daily host (`RTX 3060 12 GB` + `32 GB RAM` + limited NVMe headroom) stays focused on `Qwen4-35B-A3B` on `JetBrains-Hardware/Strata`. All verified specs, benchmarks, engine notes, and upgrade thresholds are recorded here (captured December 2026).

---

## 1. Model & Quantization Overview

- **Model:** [`ISTA-DASLab/DeepSeek-V4.1-Flash-1214-GSQ-RCO-GGUF`](https://huggingface.co/ISTA-DASLab/DeepSeek-V4.1-Flash-1214-GSQ-RCO-GGUF) (MIT license, base: `deepseek-ai/DeepSeek-V4.1-Flash-1214`)
- **Architecture:** `763.2B` total parameters (`551.9B` MoE backbone with `384` routed experts/layer, `6` active per token + `196.6B` across two Engram lookup tables + native Vision encoder + `1M` context window).
- **Compression methods (IST Austria DASLab):**
  - **GSQ** (*Gumbel-Softmax Quantization*, [arXiv:2604.18556](https://arxiv.org/abs/2604.18556), [IST-DASLab/GSQ](https://github.com/IST-DASLab/GSQ)) — learns per-coordinate scalar grid assignments and group scales via Gumbel-Softmax relaxation, deployable in standard GGUF.
  - **RCO** (*Riemannian Constrained Optimization*, [arXiv:2605.00649](https://arxiv.org/abs/2605.00649), [IST-DASLab/RCO](https://github.com/IST-DASLab/RCO)) — allocates per-tensor bit-widths under an exact total size budget (keeping dense attention/shared paths at `Q5_K`/`Q8_0`/`BF16` and compressing the 120 routed-expert tensors to `1.0–2.0 bpw`).

---

## 2. File Sizes & Official Benchmark Recovery

All builds use 5 backbone shards (`00001-of-00005` through `00005-of-00005`) plus one shared Engram lookup file (`DeepSeek-V4.1-Flash-1214-Engram-IQ4_NL.gguf`).

| Build | bpw | Backbone | Engram (`IQ4_NL`) | Total Disk | AIME25 ↑ | GPQA-D ↑ | LCB v6 ↑ | Task Avg ↑ | Recovery |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Base (FP8 / FP4)** | n/a | — | — | — | `99.58` | `91.25` | `90.67` | `93.83` | `100.0%` |
| **`GSQ-RCO IQ1_S`** | `1.50` | `103.84 GB` | `110.60 GB` | **`214.44 GB`** | `99.58` | `89.90` | `88.95` | `92.81` | **`98.9%`** |
| **`GSQ-RCO IQ1_M`** | `1.75` | `121.04 GB` | `110.60 GB` | **`231.64 GB`** | `99.17` | `91.58` | `91.24` | `94.00` | **`100.2%`** |
| **`GSQ-RCO IQ2_XXS`** | `2.00` | `138.81 GB` | `110.60 GB` | **`249.40 GB`** | `99.58` | `91.08` | `89.90` | `93.52` | **`99.7%`** |

*(Measured by ISTA-DASLab at reasoning effort `50`, `temp=1.0`, `top-p=1.0`.)*

### Optional Shared Companions
- **DSpark-3 lossless drafter:** `dspark-DeepSeek-V4.1-Flash-1214-MXFP4.gguf` — `8.51 GB` (`7.92 GiB`)
- **Vision projectors:** `mmproj-DeepSeek-V4.1-Flash-1214-Q8_0.gguf` (`0.52 GB`) or `mmproj-DeepSeek-V4.1-Flash-1214-BF16.gguf` (`0.97 GB`)

---

## 3. Engine Compatibility Note (`JetBrains-Hardware/Strata` vs. `Niko1221/Strata`)

- **`JetBrains-Hardware/Strata` (`junie-0385cd90c`, used by `strata-lab` today):** explicitly retired DeepSeek support (`strata_control/retired.py` refuses DeepSeek configs/files).
- **Upstream [`Niko1221/Strata`](https://github.com/Niko1221/Strata) (`v0.2.39` / `v0.2.40`+):** ships the dedicated `strata-dsv41` (`0.1.91`) engine with out-of-the-box support for the 5-shard GSQ-RCO GGUFs, `Engram-IQ4_NL`, zero-VRAM-steal `DSpark-3` drafting, and CPU/GPU Vision.

### Published Upstream Strata Speed Matrix (`v0.2.39`, `1.25` / `1.5` / `2.0` quants)

| GPU | Quant | Plain Decode | With DSpark-3 | Prompt Reading (4K / 8K / 32K–126K) | Notes |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **RTX 3060 (`12 GB`)** | `1.25` | `24–32 tok/s` | `31 tok/s` | `236 / 310 / 392 tok/s` (`126K`) | Up to `256K` ctx, `0` VRAM CPU Vision |
| **RTX 5060 Ti (`16 GB`)** | `1.25` | `29–34 tok/s` | Auto turbo | `442 / 597 / 793 tok/s` (`126K`) | Up to `256K` ctx, `0` VRAM CPU Vision |
| **RTX 5070 Ti (`16 GB`)** | `1.25` | `30–39 tok/s` | Auto turbo | `531 / 766 / 1,399 tok/s` (`126K`) | Up to `256K` ctx, `0` VRAM CPU Vision |
| **RTX 3090 (`24 GB`)** | `1.25` / `1.5` | `26` / `25 tok/s` | `22–27` / `22 tok/s` | `580 / 778 / 992 tok/s` (`128K`) | Multi-user batch + up to `1M` ctx |
| **RTX 4090 (`24 GB`)** | `1.25` / `2.0` | `20–25` / `17 tok/s` | `17–19` / `15–18 tok/s` | `1,131 / 1,615 / 2,203 tok/s` | GPU Vision (`44 ms`) |
| **RTX 5090 (`32 GB`)** | `1.25` | `50 tok/s` | `57–91 tok/s` | `1,188 / 1,472 / 2,308 tok/s` | `62 tok/s` (4 streams) |
| **2× RTX 3090 (`48 GB`)** | `1.25` | `23–48 tok/s` | `31–59 tok/s` | `437 / 655 / 884 tok/s` | No NVLink required |

---

## 4. Hardware Upgrade Checklist (When to Revisit)

Why we deferred on the current `12 GB VRAM + 32 GB RAM` desktop and what unlocks each tier:

1. **System RAM (`128 GB+` recommended, `192 GB` comfortable):**
   - The `110.6 GB` Engram table stays memory-mapped on NVMe (1 row/token, negligible RAM cost).
   - The transformer backbone (`97–129 GiB` + `8 GiB` DSpark-3) benefits massively from staying warm in RAM instead of paging cold experts off NVMe. On `32 GB RAM`, Strata still runs via NVMe streaming without OOM (e.g., `Intel Arc Pro B70` validated on `32 GB RAM` at `8–9 tok/s` plain / `14–24 tok/s` drafted), but `128–192 GB RAM` unlocks the full `IQ1_M` (`100.2%` recovery) throughput.
2. **VRAM (`16–32 GB` single GPU, or `2× 24 GB` dual GPU):**
   - `12–16 GB`: runs single-chat turbo up to `256K` context (`24–39 tok/s`, CPU Vision).
   - `24 GB+`: unlocks GPU Vision (`< 50 ms`), multi-user parallel serving, larger hot-expert VRAM pool, and `1M` context.
   - `32 GB` (`RTX 5090`) or `2× 24 GB` (`2× RTX 3090`): strong DSpark-3 turbo (`50–91 tok/s`) and `1,000–2,300+ tok/s` prefill.
3. **NVMe Storage (`>= 350–500 GB` free dedicated space):**
   - `IQ1_M` + Engram + DSpark-3 + Vision Q8_0 requires `~241 GB` on fast NVMe (PCIe 4.0+ recommended for Engram random reads).

---

## 5. Quick Revisit Checklist

When the upgraded hardware is ready:
1. Install upstream `Niko1221/Strata` (`v0.2.40` or newer, `strata-dsv41` engine) in an isolated folder (or evaluate adding a second engine profile to `strata-lab`).
2. Start with **`IQ1_M` (`1.75 bpw`, `100.2%` recovery)** + shared `Engram-IQ4_NL` + `DSpark-3` + `mmproj-Q8_0` (fallback to `IQ1_S` if RAM is `< 128 GB`).
3. Run the repo's existing verification battery (`scripts/coding_eval.py --mode coding --think`, `4K → 256K` filled-context curve, and OpenCode tool-calling) behind the same `systemd-run --user --scope -p MemorySwapMax=0` + `choom -n +900` guardrails.
