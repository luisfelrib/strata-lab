# Verified Benchmarks — RTX 3060 12 GB (`SM 8.6`)

All measurements below were collected on the same consumer Linux desktop with zero synthetic estimates:
- **GPU:** NVIDIA GeForce RTX 3060 12 GB (`SM 8.6`, 360 GB/s GDDR6, PCIe 4.0 x16, Driver `580.196.07` / CUDA `13.0`)
- **CPU / RAM / Storage:** AMD Ryzen 5 5600X (6C/12T) + 32 GB DDR4 (31.24 GiB usable) + NVMe SSD
- **Engine:** `JetBrains-Hardware/Strata` prebuilt release `junie-0385cd90c` (`strata 0.1.77`, CUDA 13.5 binary running directly on CUDA 13.0 driver via CUDA minor-version compatibility)
- **Drafter:** `incoai/Qwen4-35B-A3B-DFlash2` packed to `q4_0-selq4.pack` (`213 MiB`, 0 MiB extra LM head)
- **Guardrails:** `systemd-run --user --scope -p MemorySwapMax=0` + `choom -n +900` + `--vram-reserve-mib 1024` (`>= 1.0 GiB` desktop VRAM free throughout every run)

---

## 1. Warm 5-Workload Matrix (`304K` & `500K`): Strata `UD-Q3_K_XL` vs. `UD-IQ4_XS` vs. `llama.cpp`

Identical 5 prompts across all engines (`pt_chat_t08` Portuguese chat with `Thinking=ON` & `temp=0.8`, `code_t08` RFC-6902 Python at `temp=0.8`, `code_t00` at `temp=0.0`, `json_sql_t00` schema DDL at `temp=0.0`, and `prose_t00` technical prose at `temp=0.0`, following a 256-token warmup):

| Engine & Config (`RTX 3060 12 GB`) | PT Chat (`t=0.8`, Think) | Code (`t=0.8`) | Code (`t=0.0`) | JSON/SQL (`t=0.0`) | Prose (`t=0.0`) | **5-Task Avg** | Peak VRAM (Free) | System RAM |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :---: | ---: |
| `llama.cpp` mainline `128K` (`UD-IQ4_XS`, MTP `u=32`) | `67.66` | `78.39` | `86.45` | `92.76` | `62.38` | `77.53 tok/s` | `10,715` (`1,196`) | `~11–14G` |
| `llama.cpp` mainline `256K` (`--kv-offload-dir`, MTP `u=32`) | `68.72` | `81.66` | `85.09` | — | `67.38` | `75.71 tok/s`* | `10,564` (`1,346`) | `~13–16G` |
| `llama.cpp` mainline `500K` (`--kv-offload-dir`, MTP `u=32`) | `61.70` | `80.45` | `84.19` | — | `64.23` | `72.64 tok/s`* | `10,656` (`1,254`) | `~14–18G` |
| Strata `UD-IQ4_XS` `304K` (`--draft-vocab en`) | **`95.70`** | `105.70` | `126.20` | `140.10` | `92.40` | `112.02 tok/s` | `10,889` (`1,021`) | `20.49 GiB` |
| Strata `UD-IQ4_XS` `304K` (`--draft-vocab latin`) | `93.60` | `107.60` | `125.40` | `144.50` | `89.50` | `112.12 tok/s` | `10,897` (`1,013`) | `20.51 GiB` |
| Strata `UD-IQ4_XS` `500K` (`--draft-vocab en`) | `89.10` | `108.70` | `132.30` | `140.40` | `83.90` | `110.88 tok/s` | `10,891` (`1,019`) | `22.74 GiB` |
| **Strata `UD-Q3_K_XL` `304K` (`--draft-vocab en`)** | `89.30` | **`112.20`** | **`143.80`** | **`147.30`** | `90.40` | **`116.60 tok/s`** | `10,888` (`1,023`) | **`19.43 GiB`** |
| **Strata `UD-Q3_K_XL` `500K` (`--draft-vocab en`)** | `90.80` | `110.60` | `120.20` | `139.90` | **`93.00`** | `110.90 tok/s` | `10,882` (`1,029`) | **`21.70 GiB`** |

*\*4-prompt avg without `json_sql_t00` (see `qwen4-turing-lab/docs/RTX_AMPERE_MAINLINE.md`).*

### Key Takeaways from Warm A/B
1. **`--draft-vocab en` beats `--draft-vocab latin` even on Portuguese chat (`95.7` vs `93.6 tok/s`)** because Strata dynamically appends `1,024` prompt-context token rows (`STRATA_DF2_CTX_ROWS=1024`) to the pruned draft vocabulary while keeping the draft LM projection smaller and faster.
2. **`UD-Q3_K_XL` cuts RAM by `~1.05 GiB`** (`19.43` vs `20.49 GiB` at `304K`; `21.70` vs `22.74 GiB` at `500K`) and raises GPU resident expert cache hit rates across every prompt (`+1.0` to `+2.3 pp`: e.g., `90.0% → 91.8%` PT chat, `89.4% → 91.3%` Code `t=0.8`, `88.2% → 90.5%` JSON/SQL, `94.4% → 94.9%` Code `t=0.0`).

---

## 2. Execution-Verified 8-Task Python Coding Suite (`coding_eval.py`, Vision ON)

Each of the 8 adversarial engineering tasks (`code-lru-ttl`, `code-reconciler-cents`, `code-security-audit`, `code-toposort-cycle`, `code-csv-stream`, `code-rate-limiter`, `code-json-patch`, `code-log-window`) is executed inside an isolated `python3 -I` subprocess against hidden unit tests (`temperature=0.0`, `Thinking=OFF`):

| Engine & Quant (`RTX 3060 12 GB`) | Context | Vision | **Verified Pass** | **Avg Decode** | Peak Task Decode | Peak VRAM (Free) |
| :--- | :---: | :---: | :---: | ---: | ---: | :---: |
| `llama.cpp` mainline (`UD-IQ4_XS`, `--kv-offload-dir` + MTP `u=32`) | `256K` | OFF | `5 / 8 (62.5%)` | `95.67 tok/s` | `101.2 tok/s` | `10,501` (`1,409`) |
| **Strata `UD-IQ4_XS`** (`12gb` + DFlash2 `en`) | `304K` | **ON** | **`5 / 8 (62.5%)`** | **`159.91 tok/s`** | **`176.6 tok/s`** | `10,889` (`1,021`) |
| **Strata `UD-Q3_K_XL`** (`12gb` + DFlash2 `en`) | `304K` | **ON** | **`5 / 8 (62.5%)`** | **`151.42 tok/s`** | **`167.5 tok/s`** | `10,880` (`1,031`) |

- Exact **5/8 quality parity** across all three runs (exact same 5 tasks pass: `lru-ttl`, `security-audit`, `toposort-cycle`, `rate-limiter`, `log-window`).
- Why is `UD-IQ4_XS` `+5.6%` faster than `UD-Q3_K_XL` during long deterministic coding bursts? Two small factors observed in the logs: `UD-IQ4_XS` LUT dequantization is slightly lighter on `sm_86` ALUs than `Q3_K` bit-unpacking during long multi-kilo-token bursts, and minor token-path differences on `code-reconciler-cents`/`code-json-patch` shift DFlash2 average accepted tokens/step slightly (`~3.8–4.0` vs `~3.4–3.8`).

---

## 3. Real Filled-Context Curve (`4K → 263K` in `304K` + `328.7K` Real Filled in `500K`, Vision ON)

Measured via `scripts/coding_eval.py --mode context-curve` — fills the context window with non-repetitive repository code & operational logs, buries a live billing specification + a rejected RFC + an active addendum across `10% / 38% / 67% / 90%` depth, and tests BOTH **executable Python generation** (Probe A) and **long-form factual recall** (Probe B, 256 tokens) at every checkpoint:

### 3A. `4K → 263,031` Real Filled Tokens (`304K` default preset, Vision ON)

| Filled Context (`real tok`) | **Prefill (`IQ4_XS` / `Q3_K_XL`)** | **Filled Code Decode (`IQ4_XS` / `Q3_K_XL`)** | **Filled Prose Decode (`IQ4_XS` / `Q3_K_XL`)** | Prefix Cache Hit | Exec Code | Recall | Peak VRAM |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **4K** (`4,174`) | `1,996.5` / `1,945.1 tok/s` | **`171.0`** / `161.6 tok/s` | `110.5` / `106.1 tok/s` | `0` | **PASS** | **OK** | `10,882–10,889` |
| **32K** (`32,845`) | **`2,317.7`** / `2,261.9 tok/s` | **`163.2`** / `147.0 tok/s` | **`129.9`** / `125.3 tok/s` | `16,420` | **PASS** | **OK** | `10,882–10,889` |
| **64K** (`65,772`) | `2,248.0` / `2,183.5 tok/s` | **`155.1`** / `148.4 tok/s` | `125.8` / `118.4 tok/s` | `56,376` / `49,326` | **PASS** | **OK** | `10,882–10,891` |
| **128K** (`131,511`) | `2,078.7` / `2,036.9 tok/s` | **`143.1`** / `138.2 tok/s` | `115.8` / **`116.4`** tok/s | `122,122` / `122,752` | **PASS** | **OK** | `10,882–10,891` |
| **192K** (`197,259`) | `1,935.9` / `1,889.6 tok/s` | **`139.4`** / `128.5 tok/s` | `114.6` / `109.4 tok/s` | `187,880` / `188,307` | **PASS** | **OK** | `10,881–10,891` |
| **256K** (`263,031`) | **`1,813.6`** / `1,779.0 tok/s` | **`127.8`** / `121.9 tok/s` | **`108.3`** / `107.8 tok/s` | `253,638` / `253,960` (**96.6%**) | **PASS** | **OK** | `10,881–10,891` |

*(Post-curve RAM at `263K` filled with Vision ON: **`20.90 GiB`** on `UD-Q3_K_XL` vs **`21.93 GiB`** on `UD-IQ4_XS` — **0 swap**.)*

### 3B. `328,716` Real Filled Tokens Inside `500K` (`--ctx-size 512000`, Vision ON) — Head-to-Head vs. `llama.cpp`

| Engine (`500K` context, `328,716` real filled tokens) | Vision | Prefill | Filled Code Decode | Filled Prose Decode | Prefix Cache Hit | Code / Recall | Peak VRAM (Free) | RAM |
| :--- | :---: | ---: | ---: | ---: | :---: | :---: | :---: | ---: |
| `llama.cpp` mainline (`UD-IQ4_XS`, `--kv-offload-dir` + MTP `u=32`) | OFF | `593.6 tok/s` | `49.8 tok/s` | `46.7 tok/s` | `326,668` (**99.4%**) | **PASS / OK** | `10,661` (`1,249`) | `~18G` |
| **Strata `UD-Q3_K_XL`** (`12gb` + DFlash2 `en`) | **ON** | **`1,664.3 tok/s`** (**2.80×**) | **`101.0 tok/s`** (**2.03×**) | **`87.2 tok/s`** (**1.87×**) | `313,080` (**95.2%**) | **PASS / OK** | `10,889` (`1,021`) | `23.07 GiB` |

At **328,716 real tokens filled in KV cache with Vision ON**, Strata still delivers **over `100 tok/s` code decode** and prefilled all `328,716` tokens in **`200.2s`** (vs `555s` in `llama.cpp`) on a 12 GB RTX 3060!

---

## 4. Compatibility & Live Interface Validation

All end-to-end checks passed against live Strata (`UD-IQ4_XS` and `UD-Q3_K_XL`):
- **OpenCode `tool_calls`:** returned valid structured `tool_calls` JSON (`read_file` with `{"path":"Makefile"}`).
- **Native Vision (`mmproj-BF16.gguf`):** identified test PNG (`'red'`) cleanly with Vision active alongside DFlash2 at `304K` and `500K`.
- **Concurrent WebUI Streaming (`stream=True`, `temp=0.8`, `Thinking=ON`, parallel Turn 1 + Title gen):** streamed separate `reasoning_content` and `content` tokens cleanly (`79.4` + `90.2 tok/s` parallel).
- **Dark-Glass Web Chat UI (`scripts/web_chat.py`) & Terminal TUI (`scripts/chat_tui.py`):** verified live `GET /` (`200 OK`), `GET /api/telemetry` (GPU VRAM/temp + RAM + model ID), unbuffered SSE `/api/v1/chat/completions` streaming with `reasoning_content`, and TUI `stream_reply`.

---

## 5. Honest Trade-Offs

1. **Cold boot time (~35–37s):** Strata warms pinned host buffers and GPU resident expert pools on startup (`llama.cpp` lazy mmap boots in ~5–8s). Ideal when left running for coding/chat sessions; less ideal for short 1-shot scripts.
2. **Higher pinned RAM (~19.4–23.1 GiB):** Fits cleanly on `32 GB` hosts (leaving `8–12 GiB` for OS/browser/IDE with `0` swap), but `16 GB` RAM machines should stick to `qwen4-turing-lab` (`llama.cpp`).
3. **One-time bundle preparation (~30s, ~18–19 GiB `trunk40.gguf` + `pack/`):** `prepare_qwen4_gguf.py` splits the trunk from the MTP block and builds the packed arena (`ple.gguf` is hardlinked at 0 extra bytes).
4. **Specialized engine:** Supports Qwen4 & Inkling on `SM >= 8.0` NVIDIA Linux GPUs only (no generic GGUFs, no 6 GB Turing `SM 7.5`, no macOS Metal, no LoRA hot-toggle — use `qwen4-turing-lab` for all of those).

---

## 6. Heavy-Reasoning Mode: `NemoChonk-Nano-95B-A7B` (`GSQ-RCO-IQ2_XXS` + `DMTP-5`) & Upstream Qwen4 A/B

Tested on the **same consumer desktop (`RTX 3060 12 GB SM 8.6`, PCIe 4.0 x16, Ryzen 5 5600X, 32 GB DDR4)** using official `Niko1221/Strata v0.2.42` (`0.1.94`) CUDA 13 binaries alongside `JetBrains-Hardware/Strata junie-0385cd90c`:

### 6A. Qwen4-35B-A3B A/B (`JetBrains junie-0385cd90c` vs. `Niko1221/Strata v0.2.42`)

| Engine (`Qwen4-35B-A3B UD-Q3_K_XL`, `304K`, DFlash2, Vision ON) | Warm 5-Workload Avg | RAM Used | Cold Boot | Free VRAM |
| :--- | :---: | :---: | :---: | :---: |
| **`JetBrains-Hardware/Strata` (`junie-0385cd90c`)** *(default)* | **`116.60 tok/s`** | **`19.43 GiB`** | `~35–37s` | `1,045 MiB` |
| `Niko1221/Strata` (`v0.2.42` / `0.1.94` `strata-q4-lite`) | `89.80 tok/s` | `21.96 GiB` | `35.91s` | `1,091 MiB` |

JetBrains' 12 GB optimizations (`--resident-shadow-mb 1024`, `--kv-early-pf`, `--exchange-rotate`, `--prefill-warm-cache`) remain **`+29.8%` faster** and **`-2.53 GiB` leaner** on Qwen4-35B-A3B, so `junie-0385cd90c` stays the Qwen4 default.

### 6B. `NemoChonk-Nano-95B-A7B` (`ISTA-DASLab GSQ-RCO-IQ2_XXS`, `26.21 GiB` + `DMTP-5`, `1.00 GiB`)

| Metric (`RTX 3060 12 GB`, `64K` ctx, `vram_reserve_mib=1400`) | **Qwen4-35B-A3B** (`UD-Q3_K_XL`) | **NemoChonk-Nano-95B** (`GSQ-RCO-IQ2_XXS` + DMTP-5) |
| :--- | :---: | :---: |
| **Warm 5-workload avg** | **`116.60 tok/s`** | `61.02 tok/s` *(JSON/SQL `70.6`, `83–86%` VRAM cache hit)* |
| **8-task Python Coding (`think=OFF`)** | `5/8 (62.5%)` @ `151.4 tok/s` | **`7/8 (87.5%)`** @ **`64.46 tok/s`** *(peak `68.2`)* |
| **8-task Python Coding (`think=ON`)** | `6/8 (75.0%)` @ `133.1 tok/s` | **`8/8 (100.0%)`** @ **`58.62 tok/s`** |
| **OpenCode `tool_calls` + `role=tool` round-trip** | **PASS** | **PASS** (`1.34s` Turn 1, clean `tool_calls` JSON) |
| **1-Shot Cyberpunk Voxel City (Three.js r170)** | **PASS** (`613` lines, `107.9s`, `0` errors) | **PASS** (`834` lines, `207.7s`, `0` errors with `reasoning_budget_tokens=3500`) |
| **Desktop VRAM Free (idle / peak)** | `1,045 MiB` | **`1,350 MiB` / `1,124 MiB`** (`--vram-gib 10.28`) |
| **Host RAM Used / Cold Boot** | **`19.43 GiB`** / `~35–37s` | `~27.3 GiB` (`~24.5 GiB` engine RSS, `0` swap) / `~53s` |

**Practical pairing:** keep **Qwen4-35B-A3B** (`make server`) for high-throughput daily coding (`116–177 tok/s`, `304K–500K` context, Vision ON, ~11 GiB RAM free) and flip to **NemoChonk-Nano-95B** (`make server-nemochonk` or via `local-llm-dock`) for hard architecture, code review, and complex multi-file debugging (`8/8` coding score, `56–65 tok/s`, closing heavy browser tabs to respect the ~24.5 GiB RSS floor on 32 GB RAM hosts).

