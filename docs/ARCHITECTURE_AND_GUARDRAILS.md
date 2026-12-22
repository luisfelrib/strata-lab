# Architecture, Strata Mechanics & Kernel Guardrails

## 1. High-Level 3-Tier Architecture (12 GB RTX + 32 GB RAM + NVMe)

<p align="center">
  <img src="assets/architecture.svg" alt="strata-lab 3-tier memory and kernel guardrail architecture on 12 GB RTX GPU" width="880" />
</p>

Running `Qwen4-35B-A3B` (`35B` MoE + `20.5B` Engram = `56B` total parameters) on a `12 GB` GPU with `32 GB` DDR4 RAM hits three bottlenecks in traditional engines: PCIe expert stalls, host-RAM KV latency at `128K–500K`, and speculative draft VRAM bloat. JetBrains' Strata fork (`junie-0385cd90c`) attacks all three simultaneously:

### The Five Engine Wins Activated by `run_strata_safe.py`
1. **1 GiB Background Shadow Pool (`--resident-shadow-mb 1024 --shadow-bg-d2h 32`):** copies cold GPU experts back to RAM during idle PCIe windows so expert cache swaps become instant `O(1)` pointer flips without stalling decode — saving ~10 GiB RAM vs full mirroring.
2. **1-Layer-Early Sparse KV Prefetch (`--kv-early-pf on --kv-early-lead 1`):** prefetches needed sparse QSA KV pages one layer ahead over PCIe, cutting host-RAM stalls by `50–80%` with bit-exact output (`101 tok/s` code decode at `328,716` real filled tokens!).
3. **Slim DFlash2 (`213 MiB`, `0 MiB` extra LM head, `--draft-vocab en`):** reuses the main model's output projection (`0 MiB` duplicate LM head) and adds `1,024` dynamic prompt-context rows to the pruned English draft vocabulary — delivering `~3.4–4.0 tok/step` across English code, JSON, and Portuguese chat.
4. **Native `sm_86` Tensor-Core & Fused Kernels:** dedicated `dense_tc`, `mid_chain`, `gdn_window`, and `qsa_par3` kernels deliver `1,814–2,318 tok/s` cold prefill (`2.65–2.90×` faster than `llama.cpp` on the same GPU).
5. **Direct NVMe PLE (`--ple-io direct`):** streams the `10.73 GiB` Engram table directly from NVMe without polluting the OS page cache.

---

## 2. Inference & Prefetch Dataflow (Mermaid)

```mermaid
flowchart LR
    REQ["Client Request<br/>OpenCode / web_chat.py (:19239) / chat_tui.py"] --> GUARD["run_strata_safe.py<br/>systemd-run (Swap=0) + choom +900"]
    GUARD --> API["Strata OpenAI & Anthropic API<br/>127.0.0.1:19238/v1"]

    subgraph GPU["Tier 1 · GPU VRAM (12 GB GDDR6 · 1 GiB Desktop Reserve)"]
        CORE["Dense Core + Vision<br/>30x DeltaNet · 10x QSA · mmproj"]
        DF2["Slim DFlash2 (213 MiB)<br/>Reuses Main LM Head (0 MiB extra)"]
        HOTKV["INT8 Resident KV (16K)"]
        EXP["Resident Expert Pool (~6.5 GiB)<br/>91-95% Hit Rate"]
    end

    subgraph RAM["Tier 2 · Host DDR4 (19.4–23.1 GiB Pinned · Swap=0)"]
        SHADOW["1 GiB Background Shadow Buffer<br/>Idle D2H Backup -> O(1) Swaps"]
        SPKV["INT8 Sparse KV (304K–500K)<br/>1-Layer-Early Async H2D Prefetch"]
        POOL["Full 256-Expert MoE Pool"]
    end

    subgraph SSD["Tier 3 · NVMe SSD (Zero Duplication)"]
        PLE["10.73 GiB Engram PLE<br/>Direct NVMe I/O (~KB/tok)"]
    end

    API --> CORE
    CORE <--> DF2
    CORE <--> HOTKV
    CORE <--> EXP
    SPKV -->|"1-layer-early prefetch"| HOTKV
    EXP <-->|"O(1) swap / idle D2H"| SHADOW
    SHADOW --- POOL
    PLE -->|"--ple-io direct"| CORE
```

---

## 3. Repository Organization & Shared Storage (Mermaid)

```mermaid
flowchart TB
    MAKE["Makefile / CLI Entrypoints"] --> SETUP["scripts/setup_strata.py<br/>SHA-256 Engine + DFlash2 Pack + Bundle Prep"]
    MAKE --> SAFE["scripts/run_strata_safe.py<br/>VRAM Pre-flight + SM>=8.0 + cgroup v2"]
    MAKE --> WEB["scripts/web_chat.py (:19239)<br/>Dark-Glass UI + Unbuffered SSE Proxy"]
    MAKE --> TUI["scripts/chat_tui.py<br/>Streaming Terminal Chat"]
    MAKE --> EVAL["scripts/bench_strata.py & coding_eval.py<br/>Warm Matrix + 8-Task Coding + 4K→328K Curve"]

    DOCK["local-llm-dock<br/>(Multi-Engine GNOME Tray)"] -.->|"imports dock-profile.json"| SAFE
    SETUP --> STORAGE["scripts/model_storage.py<br/>~/.local/share/llm-models (XDG Shared)"]
    STORAGE -->|"hardlink 0 B extra"| BUNDLE["bundles/Qwen4-35B-A3B-UD-Q3_K_XL/<br/>trunk40.gguf + pack/ + ple.gguf + mmproj"]
    SAFE --> BUNDLE
```

---

## 4. `strata-lab` Safety Guardrails

| Guardrail | Mechanism | Why It Matters |
| :--- | :--- | :--- |
| **Hard RAM Ceiling (`Swap=0`)** | `systemd-run --user --scope -p MemoryHigh=<T-6G> -p MemoryMax=<T-4G> -p MemorySwapMax=0` | Prevents runaway memory pressure from freezing GNOME/Wayland or thrashing NVMe swap |
| **OOM Victim Pinning** | `choom -n +900 --` | If host RAM is ever exhausted by another app, Linux sacrifices only the LLM process |
| **Desktop VRAM Reserve** | `--vram-reserve-mib 1024` + `nvidia-smi` pre-flight (`>= 7.5 GiB` free) | Blocks accidental double-launches and keeps `>= 1.0 GiB` free for monitors & browser |
| **SM Architecture Check** | `nvidia-smi compute_cap` (`SM >= 8.0`) | Warns Turing (`SM 7.5`) users cleanly toward `qwen4-turing-lab` (`ik_llama.cpp`) |
| **Zero-Duplication Engram** | Hardlink (`ln`) across `models/` and `--link-ple` inside `bundles/` | The `10.73 GiB` Engram shard (`SHA-256 419b93856e79a6f23381...`) is bit-for-bit identical between `UD-Q3_K_XL` and `UD-IQ4_XS` — stored only **once** on disk |
| **Deterministic Privacy Guard** | `.githooks/pre-commit`, `commit-msg`, `pre-push` → `scripts/git_guard.py` | Blocks `engine/`, `models/`, `bundles/`, `results/`, `*.gguf`, `*.pack`, `*.so`, personal paths, secrets, and `.private-denylist` |
