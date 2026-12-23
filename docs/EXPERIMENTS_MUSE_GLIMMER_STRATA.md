# Experiment Log — `Muse-Glimmer-1.5-30B` on `alesha-pro/Strata` (`sm_86`) vs. `Qwen4-35B-A3B`

> **Status:** Evaluated on **RTX 3060 12 GB (`SM 8.6`) + Ryzen 5 5600X + 32 GB DDR4 + NVMe**, then **archived / cleaned up** to keep `strata-lab` focused and lightweight around a single primary model (`Qwen4-35B-A3B` on `JetBrains-Hardware/Strata`). All empirical numbers and exact reproduction steps are preserved here for future reference.

---

## Summary Verdict

- **Engine win (`alesha-pro/Strata` vs. `llama.cpp`):** The `alesha-pro/Strata` (`muse-glimmer15-sm86`) fork with native INT8 Tensor Core kernels (0 cuBLAS for GGUF, 0 register spills), native INT8 global attention, and CUDA-graph DFlash-2 delivered a **2.21×–2.62× speedup** over `llama.cpp` + DFlash-2 on the exact same `ISTA-DASLab/Muse-Glimmer-1.5-30B-GSQ-RCO-IQ2_XS.gguf` weights on a physical 12 GB RTX 3060.
- **Why we kept `Qwen4-35B-A3B` (`JetBrains-Hardware/Strata`) as our only daily driver on 12 GB:**
  1. **~3× faster prefill (`1,664–2,262 tok/s` vs. `678–804 tok/s`):** crucial for OpenCode / agentic sessions that ingest large repositories and multi-file diffs.
  2. **Much deeper high-speed context window:** Qwen4 sustains `101–160 tok/s` across `256K–500K` (`328.7K` real filled tokens) with Vision ON, whereas Muse Glimmer 1.5 on 12 GB caps DFlash-2 at **`128K`** (switching to `256K` requires `--no-draft` solo at `~30–33 tok/s`).
  3. **Cleaner frontend / WebGL / modern JS API fidelity:** in our frozen 1-shot Three.js r170 showcase, Qwen4 (`UD-Q3_K_XL`) produced `613` lines with **0 Chrome/WebGL errors**, while Muse Glimmer 1.5 (`IQ2_XS`, ~2.6 bpw) failed both `low` and `medium` runs on 1-line API slips (`appendChild(renderer)` missing `.domElement`; `new THREE.Pass()` invalid constructor).
  4. **Lower maintenance footprint:** keeping both models + an extra CUDA 13 build toolchain + venv costs ~15+ GiB of disk and a second engine to maintain, with only one narrow win for Muse Glimmer (pure algorithmic Python puzzles `< 100K` context).

---

## 1. Isolated 8-Task Execution-Verified Python Coding (`--think`)

All runs measured on the same **RTX 3060 12 GB** desktop with `scripts/coding_eval.py --mode coding --think`:

| Model & Runtime (`RTX 3060 12 GB`) | Score | Avg Decode | Peak Decode | Total Wall Time (8 tasks) | Peak VRAM |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`Muse-Glimmer-1.5-30B` (`IQ2_XS` + DFlash-2, `alesha-pro/Strata`, `128K`, `temp=0`, `low`)** | **`8/8` (100%)** | **`110.9 tok/s`** | **`160.4 tok/s`** | **`110.9 s`** | `11,501 MiB` |
| `Muse-Glimmer-1.5-30B` (`IQ2_XS` + DFlash-2, `llama.cpp`, `low`) | `8/8` (100%) | `50.1 tok/s` | `74.5 tok/s` | `240.9 s` | `11,365 MiB` |
| `Muse-Glimmer-1.5-30B` (`IQ3_XXS` solo, `llama.cpp`, `low`) | `8/8` (100%) | `21.7 tok/s` | `21.9 tok/s` | `471.7 s` | `10,871 MiB` |
| **`Qwen4-35B-A3B` (`UD-Q3_K_XL`, JetBrains Strata, `304K`, `Think=ON`)** | `6/8` (75%) | **`133.1 tok/s`** | `137.7 tok/s` | `233.5 s` | `10,718 MiB` |

*Note:* Muse Glimmer solved the 8 algorithmic tasks in ~10.7K total tokens vs. ~30.2K for Qwen4 (`Think=ON`), finishing in less than half the wall time while passing the two cases Qwen4 missed (`code-csv-stream` empty-quote edge case and `code-json-patch` hitting the 8,192-token limit mid-code).

---

## 2. Filled-Context Degradation Curve (`RTX 3060 12 GB`, GNOME Active)

### A. `Muse-Glimmer-1.5-30B` (`IQ2_XS`, `alesha-pro/Strata sm_86`)

- **`128K` (`131,072`) + DFlash-2 (`KV q4`, `--vram-budget 12G`):** `11,501 MiB` peak VRAM (`414 MiB` free on 12 GB desktop):
  - `4K` (`3,637` real tok): `787.0 tok/s` prefill · **`123.2 tok/s`** decode (`100.0%`) · `PASS / OK`
  - `32K` (`27,154` real tok): `747.9 tok/s` prefill · **`116.4 tok/s`** decode (`94.5%`) · `PASS / OK`
  - `64K` (`54,192` real tok): `724.4 tok/s` prefill · **`109.3 tok/s`** decode (`88.7%`) · `PASS / OK`
  - `112K` (`94,775` real tok): `681.8 tok/s` prefill · **`106.0 tok/s`** decode (`86.0%`, `94,710` / `99.9%` prefix cache hit) · `PASS / OK`
- **Full `256K` (`262,144`) solo (`--no-draft`, `KV int8`, `--vram-budget 11500M`):** `10,573 MiB` peak VRAM (**`1,355 MiB` free** on 12 GB desktop):
  - `4K` (`3,637` real tok): `804.1 tok/s` prefill · **`33.1 tok/s`** decode (`+52%` vs `llama.cpp` solo) · `PASS / OK`
  - `160K` (`135,125` real tok): `677.6 tok/s` prefill · **`30.1 tok/s`** decode (`91.0%`, `135,060` cache hit) · `PASS / OK`

### B. Side-by-Side vs. `Qwen4-35B-A3B` (`UD-Q3_K_XL`, JetBrains Strata)

| Filled Context | `Muse 1.5` (`128K` + DFlash-2) | `Muse 1.5` (`256K` solo) | `Qwen4` (`304K–500K` + DFlash2) |
| :--- | :---: | :---: | :---: |
| **`4K`** | `123.2` TG · `787` PP | `33.1` TG · `804` PP | `106.1` prose / **`161.6` code** · **`1,945` PP** |
| **`32K`** | `116.4` TG · `748` PP | — | `125.3` prose / **`147.0` code** · **`2,262` PP** |
| **`64K`** | `109.3` TG · `724` PP | — | `118.4` prose / **`148.4` code** · **`2,184` PP** |
| **`95K–135K`** | `106.0` TG (`95K`) · `682` PP | `30.1` TG (`135K`) · `678` PP | `116.4` prose / **`138.2` code** (`132K`) · **`2,037` PP** |
| **`197K–263K`** | *(exceeds 12 GB + draft)* | fits `256K` (`~30` TG) | **`107.8–109.4` prose / `122–129` code** · **`1,779–1,890` PP** |
| **`329K` (`500K`)** | — | — | **`87.2` prose / `101.0` code** · **`1,664` PP** |

---

## 3. One-Shot Visual Coding (Three.js r170), Tool Calls & `--cvec`

- **Frozen 1-shot Cyberpunk Voxel City (`Three.js r170`, zero edits, see [SHOWCASE_ONE_SHOT.md](SHOWCASE_ONE_SHOT.md)):**
  - `Muse 1.5` Strata `low` (`temp=0`): **`37.3 s` (`143.7 tok/s`)**, `323` lines → **FAIL** (`container.appendChild(renderer)` missing `.domElement`).
  - `Muse 1.5` Strata `medium` (`temp=0`): **`68.8 s` (`114.9 tok/s`)**, `497` lines → **FAIL** (`new THREE.Pass()` invalid constructor).
  - `Qwen4-35B-A3B` Strata (`UD-Q3_K_XL`, `Think=ON`): `107.9 s` (`119.8 tok/s`), `613` lines → **PASS (`0` Chrome/WebGL errors)**.
- **OpenCode streaming `tool_calls` + multi-turn prefix cache (`128K` + DFlash-2):**
  - Turn 1 (`tools`, `tool_choice: "auto"`, `stream: true`): valid `tool_calls` JSON (`read_file`) at **`148.3 tok/s`** (`tau = 7.25`, `1.79 s`).
  - Turn 2 (`role: "tool"` return): **`746 / 746` (`100%`) prefix cache hit**, **`146.2 tok/s`**, `0.88 s` wall time.
  - **Runtime caveats to remember:** `glimmer_serve.py` enforces `max_tokens <= 16384` (returns `400` above that) and disables DFlash-2 whenever `temperature > 0` (falls back to ~33 tok/s serial decode).
- **Runtime refusal control vector (`--cvec`, `1.36 MB`, `scale=1.0`, `layers=1:51`):**
  - Negligible speed overhead on identical prompt (`32K` + DFlash-2): `92.75 tok/s` stock (`1,099` tok) vs. `95.86 tok/s` with `--cvec` (`1,161` tok).

---

## 4. Quick Reproduction Recipe (If Needed Later)

1. Clone `https://github.com/alesha-pro/Strata.git` (`--single-branch --branch muse-glimmer15-sm86 --depth 1`).
2. Obtain CUDA 13.0.x `nvcc` (driver `580+` supports CUDA 13; NVIDIA's `redistrib_13.0.2.json` archives `cuda_nvcc`, `cuda_cudart`, `cuda_cccl`, `cuda_crt`, `libnvvm`, `libnvptxcompiler` unpack cleanly without `sudo`).
3. Build `runner` with `-DCMAKE_CUDA_ARCHITECTURES=86 -DGLIMMER_GGUF=ON -DNVCC=<cuda13>/bin/nvcc`.
4. Download from `alesha-pro/Muse-Glimmer-1.5-30B-Uncensored-Strata`:
   - `gsq-rco-gguf/Muse-Glimmer-1.5-30B-GSQ-RCO-IQ2_XS.gguf` (~10.2 GiB)
   - `gsq-rco-gguf/dflash-Muse-Glimmer-1.5-30B-Q4_K.gguf` (~1.53 GiB)
   - `packed-int4/{tokenizer.json,tokenizer_config.json,chat_template.jinja}` (~28 MiB)
   - Optional: `Muse-Glimmer-1.5-30B-refusal-direction.gguf` (1.36 MB)
5. Launch `glimmer_serve.py serve` inside `systemd-run --user --scope -p MemorySwapMax=0` + `choom -n +900` with `--max-ctx 131072 --kv-type q4 --vram-budget 12G` (or `--max-ctx 262144 --no-draft --kv-type int8 --vram-budget 11500M` for 256K solo).
