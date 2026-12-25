<div align="center">

<img src="docs/assets/banner.svg" alt="strata-lab — High-Throughput Consumer RTX Lab" width="880" />

<br/><br/>

[![License: MIT](https://img.shields.io/badge/License-MIT-34d399?style=for-the-badge)](LICENSE)
[![Python 3 Stdlib](https://img.shields.io/badge/Python_3-Zero_Pip_Deps-38bdf8?style=for-the-badge&logo=python&logoColor=white)](scripts/run_strata_safe.py)
[![Engine](https://img.shields.io/badge/Engine-JetBrains_Strata_%2B_DFlash2-3b82f6?style=for-the-badge)](docs/ARCHITECTURE_AND_GUARDRAILS.md)
[![RTX 3060 12 GB](https://img.shields.io/badge/RTX_3060_12GB-176.6_tok%2Fs-10b981?style=for-the-badge)](docs/BENCHMARKS_RTX3060.md)

<p>
  <strong>Run <code>Qwen4-35B-A3B</code> (+ <code>20.5B Engram</code>, 56B total) at up to <code>176.6 tok/s</code> coding decode, <code>2,318 tok/s</code> prefill, and <code>328,716</code> real filled tokens inside <code>500K</code> context — with Vision ON — on a single 12 GB NVIDIA RTX GPU (<code>SM &gt;= 8.0</code>) + 32 GB RAM + NVMe.</strong>
</p>

<p>
  <a href="#quick-start">Quick Start</a> ·
  <a href="#verified-rtx-3060-12-gb-highlights-strata-vs-llamacpp">Benchmarks</a> ·
  <a href="#one-shot-visual-coding-showcase-threejs-r170">1-Shot Showcase</a> ·
  <a href="#strata-lab-vs-qwen4-turing-lab--which-repo-should-i-use">Family &amp; Comparison</a> ·
  <a href="#architecture-guardrails--local-interfaces">Web UI &amp; Guardrails</a> ·
  <a href="#documentation-map">Docs</a>
</p>

</div>

Built as a pure-stdlib safety, UX, and benchmarking wrapper around **JetBrains' open-source [Strata](https://github.com/JetBrains-Hardware/Strata) engine** (`junie-0385cd90c`, CUDA 13.5 prebuilt binaries with minor-version compatibility on CUDA 13.0+ drivers), pairing **Slim DFlash2** (`213 MiB`, 0 MiB extra LM head), **1-layer-early sparse KV prefetch**, and a **1 GiB background shadow buffer** with Linux kernel OOM guardrails (`systemd-run` cgroup v2 `MemorySwapMax=0` + `choom`), a zero-dependency **Dark-Glass Web Chat UI**, a streaming **Terminal TUI**, **OpenCode v2** config, and an execution-verified coding &amp; filled-context suite.

> **Part of the Local LLM Home Lab Family** — shares `~/.local/share/llm-models` (zero weight duplication) with **[`qwen4-turing-lab`](https://github.com/luisfelrib/qwen4-turing-lab)** (`llama.cpp` / `ik_llama.cpp` universal GGUF + 6 GB Turing + Cybersec LoRA) and plugs in 1 click into **[`local-llm-dock`](https://github.com/luisfelrib/local-llm-dock)** (multi-engine GNOME Glass Tray) via `dock-profile.json`.

---

## Quick Start

```bash
git clone https://github.com/luisfelrib/strata-lab.git
cd strata-lab
make install-hooks   # activate deterministic Git privacy & syntax guard
make setup           # downloads & SHA-256 verifies Strata CUDA 13.5, packs DFlash2 (213 MiB), prepares Qwen4 bundle
make web             # starts guarded Strata API (:19238) + Dark-Glass Web Chat UI (:19239)
```

Prefer the terminal or coding agents?
- **`make chat`** — zero-dependency streaming Terminal Chat TUI (starts/stops Strata automatically).
- **`make server`** — guarded OpenAI & Anthropic-compatible API on `http://127.0.0.1:19238/v1` (`~304K` default, `make server-500k` for `512,000` context).
- **Shared model storage (`~/.local/share/llm-models`):** `make setup` prompts to store weights in the XDG shared folder (`~/.config/local-llm-lab/storage.json`, zero duplication with `qwen4-turing-lab`), hardlinking the identical `10.73 GiB` Engram shard (`--link-ple`) and sharing `mmproj-BF16.gguf`.
- **Multi-engine desktop tray (`local-llm-dock`):** plug `strata-lab` (`dock-profile.json` for Qwen4 and `dock-profile-nemochonk.json` for NemoChonk-Nano-95B) and `qwen4-turing-lab` into a single configurable Ubuntu/GNOME Glass Control Center (`make import-lab LAB=../strata-lab` and `make import-lab LAB=../strata-lab/dock-profile-nemochonk.json` in **[local-llm-dock](https://github.com/luisfelrib/local-llm-dock)**).

**Prerequisites:** Ubuntu/Debian x64 Linux with an NVIDIA **Ampere / Ada / Blackwell (`SM >= 8.0`)** GPU (`12–32 GB` VRAM), NVIDIA driver supporting CUDA 13.0+ (`580+`), `32 GB` RAM recommended (24 GB+ minimum), NVMe SSD, and Python 3 (stdlib only — zero `pip` installs, zero compilation required!).

---

## Verified RTX 3060 12 GB Highlights (Strata vs. `llama.cpp`)

All numbers measured on the **same consumer desktop**: **NVIDIA RTX 3060 12 GB (`SM 8.6`, PCIe 4.0 x16) + Ryzen 5 5600X + 32 GB DDR4 + NVMe** (`--vram-reserve-mib 1024`, keeping `>= 1.0 GiB` VRAM free and `0` swap). Full tables & methodology: **[docs/BENCHMARKS_RTX3060.md](docs/BENCHMARKS_RTX3060.md)**.

| Benchmark (`RTX 3060 12 GB`, 32 GB DDR4) | `llama.cpp` mainline<br/>(`qwen4-turing-lab`, `UD-IQ4_XS`) | **Strata `UD-IQ4_XS`**<br/>(`strata-lab` + DFlash2) | **Strata `UD-Q3_K_XL`**<br/>(`strata-lab` + DFlash2) | Speedup vs. `llama.cpp` |
| :--- | :---: | :---: | :---: | :---: |
| **Warm 5-workload avg** (`128K/256K` vs `304K`) | `75.7–77.5 tok/s` | `112.02 tok/s` (`20.49G` RAM) | **`116.60 tok/s`** (**`19.43G` RAM**) | **`1.50–1.54×`** |
| **8-task Isolated Python Coding** (`Vision ON`) | `95.67 tok/s` (`5/8`) | **`159.91 tok/s`** (`5/8`, peak `176.6`) | `151.42 tok/s` (`5/8`, peak `167.5`) | **`1.67×`** |
| **Cold Prefill (`32K → 263K` filled)** | `668–875 tok/s` *(to 197K)* | **`1,814–2,318 tok/s`** | `1,779–2,262 tok/s` | **`2.65–2.90×`** |
| **Filled Code Decode (`4K → 263K`, `Vision ON`)** | `58.7–72.8 tok/s` *(to 197K)* | **`127.8–171.0 tok/s`** (`6/6 PASS`) | `121.9–161.6 tok/s` (`6/6 PASS`) | **`2.2–2.4×`** |
| **Filled Prose Decode (`263K` real filled)** | `56.6 tok/s` *(at 197K)* | **`108.3 tok/s`** (`96.4%` cache hit) | `107.8 tok/s` (`96.6%` cache hit) | **`~1.9×`** |
| **`328,716` Real Filled Tokens (`500K`, `Vision ON`)** | `594` PP / `46.7` Prose / `49.8` Code | — | **`1,664` PP / `87.2` Prose / `101.0` Code**<br/>*(PASS · OK · 95.2% hit · 23.07G RAM)* | **`2.80×` PP · `2.03×` Code** |
| **Desktop VRAM Free / Cold Boot** | `~1.25–1.35 GiB` / `~5–8s` | `1.02 GiB` / `~37s` | `1.02 GiB` / `~35–37s` | — |

### `UD-Q3_K_XL` vs. `UD-IQ4_XS` — Which Quant Should You Pick?
- **Both tie 100% on verified quality:** `5/8 (62.5%)` isolated Python coding suite, `6/6` filled-context executable code + factual recall through `263K` (plus `328.7K` real filled inside `500K`), clean OpenCode `tool_calls`, and Vision ON.
- **Pick `UD-Q3_K_XL` (default)** if you want **lowest RAM (`-1.05 GiB`, under `20 GiB` at `304K` and `21.7–23.1 GiB` at `500K`)**, higher expert cache hit rate (`+1.0–2.3 pp`), and the highest warm short-prompt average (`116.6 tok/s`).
- **Keep `UD-IQ4_XS`** if you already downloaded it for `qwen4-turing-lab`: zero extra download, identical quality, and actually **`+5.6%` faster on long coding bursts** (`159.9 tok/s` avg, `176.6` peak) and `4K→263K` filled decode (`127.8–171.0 tok/s`).

### Heavy-Reasoning Companion: `NemoChonk-Nano-95B-A7B` (`GSQ-RCO-IQ2_XXS` + `DMTP-5`)
Need maximum coding accuracy on a 12 GB RTX + 32 GB RAM desktop? `strata-lab` also ships an official SHA-256 verified setup and guarded launcher for **Mistral 5 NemoChonk-Nano-95B-A7B** (`95.2B` total / `6.7B` active MoE, **[ISTA-DASLab GSQ-RCO IQ2_XXS](https://huggingface.co/ISTA-DASLab/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-GGUF)** `26.21 GiB` + `1.00 GiB` lossless `DMTP-5` on upstream `Niko1221/Strata v0.2.42`):
- **Verified RTX 3060 12 GB performance (`64K` ctx, `vram_reserve_mib=1400` keeping `>= 1.1 GiB` VRAM free at peak):** **`61.0 tok/s`** warm avg (`83–86%` VRAM expert cache hit), **`7/8 (87.5%)`** coding without thinking (`64.5 tok/s`), **`8/8 (100.0%)`** coding with thinking (`58.6 tok/s`), clean OpenCode `tool_calls` (`1.34s`), and **0-error 1-shot Three.js Cyberpunk City** (`834` lines, `207.7s` with `reasoning_budget_tokens=3500`, [HTML](docs/examples/cyberpunk-voxel-city-nemochonk.html)).
- **Trade-off vs. Qwen4:** pins `~24.5 GiB` engine RSS (`~27.3 GiB` total RAM on a `32 GB` host, `0` swap), so keep **Qwen4-35B-A3B** (`make server`, `19.4 GiB` RAM, `116–177 tok/s`, `304K–500K` ctx, Vision ON) for daily flow and switch to **NemoChonk-Nano-95B** (`make setup-nemochonk` → `make server-nemochonk` on `:19242`, or 1-click via `local-llm-dock`) for hard architecture, reviews, and deep debugging.

---

## One-Shot Visual Coding Showcase (Three.js r170)

Beyond throughput tables, what does **`Qwen4-35B-A3B` (`UD-Q3_K_XL`)** on `strata-lab` actually build from **one frozen prompt with zero manual edits** on an RTX 3060 12 GB?

<p align="center">
  <a href="docs/SHOWCASE_ONE_SHOT.md">
    <img src="docs/assets/showcase-cyberpunk-qwen4.png" alt="One-shot Cyberpunk Voxel City generated by Qwen4-35B-A3B UD-Q3_K_XL on JetBrains Strata" width="760" />
  </a>
</p>

- **Generated in `107.9s` at `119.8 tok/s`** (`12,848` tokens, `Thinking=ON`, `temp=0.6`) → **`613` lines** of self-contained HTML/CSS/Three.js r170 (`0` browser console/WebGL errors in Chrome).
- **Working out of the box:** `350` instanced neon skyscrapers (`InstancedMesh`), `UnrealBloomPass` glow, `1,320` animated rain drops, flying traffic streaks, `Raycaster` hover sector highlight, click shockwave pulse, and Dark-Glass HUD controls.
- Full prompt, untouched HTML file, local run command, and honest strengths/limitations vs. dense 30B reasoners: **[docs/SHOWCASE_ONE_SHOT.md](docs/SHOWCASE_ONE_SHOT.md)** ([cyberpunk-voxel-city-qwen4.html](docs/examples/cyberpunk-voxel-city-qwen4.html)).

### Multi-Turn Agent Harness Showcase (OpenCode v2.5 + Vision)

What happens on larger multi-feature builds when you switch from a monolithic `Build` prompt (which hit `finish=length` at `32,768` tokens and burned `24.6K` reasoning tokens drafting code inside `<think>`) to our **two-stage harness** (`/big-picture` `Plan xhigh` → `/slice` `Build high` + `AGENTS.md` + Playwright & Vision)?

<p align="center">
  <a href="docs/SHOWCASE_HARNESS_SLICES.md">
    <img src="docs/assets/showcase-neon-pool-aim.png" alt="Neon Pool built iteratively by Qwen4-35B-A3B on Strata via OpenCode sliced harness" width="760" />
  </a>
</p>

- **`6/6` slices completed cleanly (`0` output truncations, peak `2,137` output tokens/turn)**, modular `textures.js` extraction (`1,669` total lines, `0` console/WebGL errors), **`2.6×` less uncached input** (`46.5K` vs. `120.3K`), **`5.72M` prefix cache hits**, and automatic plan archival.
- Before/after telemetry, exact 6-slice plan, playable demo, and reusable harness templates: **[docs/SHOWCASE_HARNESS_SLICES.md](docs/SHOWCASE_HARNESS_SLICES.md)** ([docs/examples/neon-pool/](docs/examples/neon-pool/)).

---

## `strata-lab` vs. `qwen4-turing-lab` — Which Repo Should I Use?

`strata-lab` is the high-throughput companion to **[qwen4-turing-lab](https://github.com/luisfelrib/qwen4-turing-lab)** (not a replacement). Each excels at a distinct workload:

| Capability | **`strata-lab`** *(this repo — JetBrains Strata)* | **[`qwen4-turing-lab`](https://github.com/luisfelrib/qwen4-turing-lab)** *(`llama.cpp` / `ik_llama.cpp`)* |
| :--- | :--- | :--- |
| **Target Hardware** | NVIDIA Ampere / Ada / Blackwell (`SM >= 8.0`, `12–32 GB` VRAM, Linux x64) | 6 GB GTX Turing (`SM 7.5`), 12–24 GB RTX (`SM >= 8.0`), macOS Apple Silicon |
| **Qwen4 Speed on 12 GB RTX** | **`116–177 tok/s`** decode · **`1,664–2,318 tok/s`** prefill | `62–101 tok/s` decode · `594–1,572 tok/s` prefill |
| **500K + Vision + Speculative** | **`87–101 tok/s`** at `328.7K` filled (Vision ON, DFlash2 ON) | `47–50 tok/s` at `328.7K` filled (`--kv-offload-dir` + MTP `u=32`) |
| **RAM Footprint (`32 GB` host)** | `19.4–23.1 GiB` pinned (`~35–37s` cold boot) | `~10–18 GiB` lazy mmap (`~5–8s` cold boot) |
| **Generic GGUF Models (9B, etc.)** | Qwen4 & Inkling specialized | **Universal** (any GGUF, auto generic mode) |
| **Cybersec LoRA Hot-Toggle / GNOME Tray** | Headless API + Web UI + TUI | Native **GNOME Glass Control Center** + `<100 ms` Cybersec LoRA toggle |

---

## Architecture, Guardrails & Local Interfaces

<p align="center">
  <img src="docs/assets/architecture.svg" alt="strata-lab 3-tier memory and guardrail architecture" width="880" />
</p>

### 1. Kernel Guardrails (`scripts/run_strata_safe.py`)
Every launch runs through `scripts/run_strata_safe.py` with four safety layers:
1. **Linux cgroup v2 + OOM isolation:** wraps `run-strata.sh` with `systemd-run --user --scope -p MemoryHigh=<total-6G> -p MemoryMax=<total-4G> -p MemorySwapMax=0` and `choom -n +900` so the desktop/terminal never stalls or dies.
2. **Live VRAM pre-flight & display reserve:** checks `nvidia-smi` free VRAM before starting (blocks if `< 7.5 GiB` free unless `--allow-unsafe`) and defaults to `--vram-reserve-mib 1024` (`>= 1.0 GiB` always kept free for GNOME/Wayland/browser).
3. **Architecture & RAM sanity checks:** detects GPU compute capability (`SM < 8.0` points cleanly to `qwen4-turing-lab`) and warns on `< 24 GB` RAM hosts.
4. **Zero-duplication Engram hardlinking:** `setup_strata.py` hardlinks the identical `10.73 GiB` Engram shard (`SHA-256 419b93856e79a6f23381...`) across quants and into bundles via `--link-ple`.

Deep dive into Strata's shadow pool, early sparse KV prefetch, and Slim DFlash2 mechanics: **[docs/ARCHITECTURE_AND_GUARDRAILS.md](docs/ARCHITECTURE_AND_GUARDRAILS.md)**.

### 2. Zero-Dependency Dark-Glass Web Chat UI (`make web`) & Terminal TUI (`make chat`)
Because JetBrains' `strata_server.py` is a headless OpenAI/Anthropic API server (no built-in browser UI at `/`), `strata-lab` ships two pure-stdlib interfaces:
- **`scripts/web_chat.py` (`make web`, `http://127.0.0.1:19239`):** zero-dependency dark-glass browser chat & unbuffered SSE streaming proxy (`read1`) with collapsible `reasoning_content` (Thinking) drawer, Thinking ON/OFF & Temperature selector (`0.0 Code / 0.6 Balanced / 0.8 Chat`), Ctrl+V / file-picker image attachment for Qwen4 Vision, and live VRAM / RAM / GPU temp / prefill & decode `tok/s` telemetry.
- **`scripts/chat_tui.py` (`make chat`):** streaming terminal chat TUI with tinted thinking output and `/think`, `/temp`, `/status`, `/clear` commands.

### 3. OpenCode v2 / Coding Agents (`make server`)
`make server` exposes `http://127.0.0.1:19238/v1` (OpenAI `/v1/chat/completions` + Anthropic `/v1/messages`, verified structured `tool_calls`, Vision, and `reasoning_content`). Copy [opencode.example.json](opencode.example.json) to `~/.config/opencode/opencode.json` and [docs/OPENCODE_AGENTS.example.md](docs/OPENCODE_AGENTS.example.md) to `~/.config/opencode/AGENTS.md` for the ready-to-use two-stage local harness (`plan=xhigh`, `build=high`, `explore/summary/compaction=low`, `title=off`, plus `/big-picture`, `/slice`, `/slice-fresh`, and `/plans` slash commands).

---

## Key Make Commands

| Command | Purpose |
| :--- | :--- |
| `make setup` / `make setup-engine` | Download Strata CUDA 13.5 (SHA-256 verified), pack DFlash2, & prepare Qwen4 bundle (`QUANT=UD-Q3_K_XL` or `MODEL=/path/to/shard1.gguf`) |
| `make setup-nemochonk` | Download Strata `v0.2.42` (`0.1.94`) CUDA 13 + SHA-256 verified `NemoChonk-Nano-95B` (`IQ2_XXS`, `26.21 GiB`) + `DMTP-5` (`1.00 GiB`) |
| `make doctor` / `make dry` | Inspect GPU SM/VRAM, RAM, binaries, and bundles · preview exact resolved command & guardrails without launching |
| `make doctor-nemochonk` / `make dry-nemochonk` | Inspect NemoChonk-Nano-95B binaries, GGUF, DMTP-5, and desktop guardrails (`1400 MiB` VRAM reserve + `4096` thinking budget) |
| `make server` / `make server-256k` / `make server-500k` | Launch guarded Strata OpenAI API (`304K` default / `256K` / `512,000`; overrides: `QUANT=`, `CTX=`, `VISION=on\|off`, `DRAFT_VOCAB=en\|latin\|off`) |
| `make server-nemochonk` | Launch guarded NemoChonk-Nano-95B OpenAI/Anthropic API + built-in Web UI on `http://127.0.0.1:19242` (`NEMO_CTX=65536`, `NEMO_BUDGET=4096`) |
| `make web` / `make chat` | Launch Dark-Glass Web Chat UI (`:19239`) · launch streaming Terminal Chat TUI (both auto-start Strata if offline) |
| `make bench` / `make bench-full` | Run 5-workload warm matrix (`304K` & `500K`) · run tool-call + Vision + 8-task coding + `4K→263K` curve |
| `make quality-code` / `make context-curve` | Run 8 isolated Python unit-test tasks · run filled-context degradation curve (`4K → 263K+`) against a live server |
| `make test` / `make install-hooks` / `make privacy-check` | Run stdlib unit tests + `py_compile` · activate Git privacy hooks · audit HEAD with `scripts/git_guard.py` |

---

## Documentation Map

| Document | What You'll Find |
| :--- | :--- |
| **[docs/BENCHMARKS_RTX3060.md](docs/BENCHMARKS_RTX3060.md)** | Complete RTX 3060 12 GB empirical matrices (`UD-Q3_K_XL` vs `UD-IQ4_XS` vs `llama.cpp`), `4K→263K` & `328.7K` (`500K`) filled curves, `--draft-vocab en` vs `latin`, and honest trade-offs |
| **[docs/SHOWCASE_ONE_SHOT.md](docs/SHOWCASE_ONE_SHOT.md)** | Untouched 1-shot Three.js r170 Cyberpunk Voxel City generated locally on RTX 3060 (`613` lines, `0` errors, `119.8 tok/s`), frozen prompt, and honest capability/limitation analysis |
| **[docs/SHOWCASE_HARNESS_SLICES.md](docs/SHOWCASE_HARNESS_SLICES.md)** | Multi-turn OpenCode harness case study (*Neon Pool*, `1,669` lines, playable demo + screenshots): how `/big-picture` → `/slice` + Vision eliminated `32K` output truncations and cut uncached input `2.6×` on RTX 3060 |
| **[docs/EXPERIMENTS_MUSE_GLIMMER_STRATA.md](docs/EXPERIMENTS_MUSE_GLIMMER_STRATA.md)** | Archived RTX 3060 12 GB evaluation of `Muse-Glimmer-1.5-30B` (`alesha-pro/Strata sm_86` vs. `llama.cpp` vs. `Qwen4-35B-A3B`), full context/coding/tool-call numbers, and why `Qwen4` remains the sole daily driver |
| **[docs/WATCHLIST_DEEPSEEK_V41_GSQ_RCO.md](docs/WATCHLIST_DEEPSEEK_V41_GSQ_RCO.md)** | Future hardware-upgrade watchlist for `DeepSeek-V4.1-Flash-1214` (763B GSQ-RCO GGUF on upstream `Niko1221/Strata` `strata-dsv41`): sizes, benchmark recovery, and RAM/VRAM/NVMe thresholds |
| **[docs/ARCHITECTURE_AND_GUARDRAILS.md](docs/ARCHITECTURE_AND_GUARDRAILS.md)** | How Strata's shadow pool, early KV prefetch, Slim DFlash2, and direct NVMe PLE work alongside `strata-lab`'s cgroup/VRAM guardrails and hardlinked storage |
| **[opencode.example.json](opencode.example.json)** | Ready-to-use OpenCode v2.5+ config (`reasoning_content`, Vision, `tools`, per-agent effort `plan=xhigh`/`build=high`/`explore=low`, `/big-picture` + `/slice` + `/slice-fresh` + `/plans` workflow, zero-cloud policy) |
| **[docs/OPENCODE_AGENTS.example.md](docs/OPENCODE_AGENTS.example.md)** | Companion `~/.config/opencode/AGENTS.md` anti-overthinking & sliced-execution operating rules for local Qwen4 / Strata |
| **[AGENTS.md](AGENTS.md)** | Repository constraints, zero-dependency rules, privacy gates, and required verification checks |

---

## Credits & License

- Built on **[JetBrains-Hardware/Strata](https://github.com/JetBrains-Hardware/Strata)**, upstream **[Niko1221/Strata](https://github.com/Niko1221/Strata)** (`strata-nemochonk` `0.1.94`), **[incoai/Qwen4-35B-A3B-DFlash2](https://huggingface.co/incoai/Qwen4-35B-A3B-DFlash2)**, **[ISTA-DASLab GSQ-RCO](https://huggingface.co/ISTA-DASLab/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-GGUF)**, and **[Unsloth](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF)** GGUF quantizations.
- Repository wrappers, guardrails, Web UI, TUI, and benchmark harness are licensed under **MIT** ([LICENSE](LICENSE)).
