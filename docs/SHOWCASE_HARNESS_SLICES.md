# Multi-Turn Harness Case Study — Why Agent Harness Design Matters More Than Raw Model Size

> **Question we tested on a consumer RTX 3060 12 GB (`Qwen4-35B-A3B UD-Q3_K_XL` on Strata + OpenCode v2.5):**
> When a local 35B reasoning model hits output truncation (`finish=length`) or spends minutes overthinking a multi-feature coding task, **is the model too weak — or is the agent harness misconfigured?**

To answer this empirically, we audited real OpenCode v2.5 session telemetry (`opencode.db`) while iteratively building and upgrading a **Three.js top-down 16-bit neon billiards game** (*Free Play*, *Side Pocket–style Story Campaign*, and *Local 2-Player* modes, procedural 256px ball textures, dynamic numbered↔plain ball swap on shot, crisp textured dashed aim line, and wood-grain cue stick) — **100% locally on an RTX 3060 12 GB**.

<p align="center">
  <img src="assets/showcase-neon-pool-aim.png" alt="Neon Pool in-game aiming showcase: 256px numbered balls, wood-grain cue stick, textured dashed aim line, and ghost ball ring generated locally by Qwen4-35B-A3B on Strata" width="880" />
</p>

<p align="center">
  <img src="assets/showcase-neon-pool-menu.png" alt="Neon Pool main menu with Free Play, Story Mode, and Local 2-Player modes" width="880" />
</p>

> **Playable output (`0` console/WebGL errors, verified via Playwright + Qwen4 Vision):** [docs/examples/neon-pool/](examples/neon-pool/) (`1,669` total lines across [index.html](examples/neon-pool/index.html) `183L`, [textures.js](examples/neon-pool/textures.js) `168L`, and [game.js](examples/neon-pool/game.js) `1,318L`).

---

## Run the Demo Locally

```bash
python3 -m http.server 8765 --bind 127.0.0.1 --directory docs/examples/neon-pool
# Open http://127.0.0.1:8765/
```

---

## 1. Empirical Before vs. After (Same GPU, Same Model, Different Harness)

All three runs used the **exact same RTX 3060 12 GB + JetBrains Strata (`256K` context, Slim DFlash2, Vision ON)** and `Qwen4-35B-A3B`. The only change between the monolithic runs and the sliced run was applying the two-stage OpenCode harness shipped in [opencode.example.json](../opencode.example.json) + [docs/OPENCODE_AGENTS.example.md](OPENCODE_AGENTS.example.md):

| Metric (OpenCode v2.5 `opencode.db`) | Monolithic `Build` (Run 1: Initial Build, `high`) | Monolithic `Build` (Run 2: Multi-Feature Upgrade, `xhigh`) | Two-Stage Harness (`/big-picture` `Plan xhigh` → `/slice` `Build high`) |
| :--- | :---: | :---: | :---: |
| **Output Truncations (`finish=length`)** | **`1`** (`32,768` cap hit → `tool.input-incomplete`) | `0` (hit model's internal thought cutoff at `24.6K`) | **`0`** across `66` tool calls (`6/6` slices) |
| **Peak Single-Turn Output Tokens** | **`32,768`** (maxed out) | `3,873` (+ `19,048` reasoning in same turn) | **`2,137`** (`15×` headroom under `32K`) |
| **Peak Single-Turn Reasoning Burst** | **`26,852` tok** (`85.8K` chars, `28–58` code blocks in `<think>`) | **`24,593` tok** (`76.2K` chars, `52` code blocks *before* reading URL!) | **`10,773` tok** (most execution turns `< 150` tok) |
| **New Uncached Input Tokens** | `226,646` | `120,368` | **`46,568`** (**`2.6×` lower**) |
| **Prefix Cache Read Hits (Strata)** | `3.43M` | `6.43M` | **`5.72M`** (`~99%` hit rate) |
| **Modular Extraction & Visual QA** | Monolithic `index.html` → split manually after failure | Single `game.js` grew monotonically | Clean `textures.js` (`168L`) + Playwright & **Vision** check on every slice |
| **Plan Tracking & Lifecycle** | None | None | Auto-checked `[x]` per slice → auto-archived to `~/.opencode/plan/done/` |

---

## 2. Root Cause Found in the Telemetry

Inspecting the raw session turns revealed **three specific harness failures** — none of which were a model intelligence limit:

1. **Reasoning shares the `32,768` per-turn output budget:** in OpenCode's monolithic `Build` mode, asking for 4–5 features at once caused `Qwen4` (`high`/`xhigh`) to draft **40–58 complete code blocks inside `<think>`** before emitting the `write` tool call. That burned `~20K–26K` tokens inside reasoning and triggered `finish=length` (`tool.input-incomplete`) mid-JSON.
2. **Thinking before reading inputs:** without an explicit *"read/fetch first with `< 150` reasoning tokens"* rule, the model spent **`24,593` reasoning tokens** designing the campaign mechanics *before* running `webfetch` on the reference article — then spent another **`19,048` reasoning tokens** re-planning after reading it.
3. **Zero truncation once work is sliced:** the moment the exact same model worked on focused slices with a shared module contract on disk, per-turn output stayed under `2.1K` tokens, code edits were surgical, and every slice passed automated Playwright + Vision inspection.

---

## 3. The Harness That Fixed It

The complete reusable setup is in this repository:
- **[opencode.example.json](../opencode.example.json)** — per-agent effort routing (`plan=xhigh`, `build=high`, `explore/summary/compaction=low`, `title=off`), Vision (`["text", "image"]`), and 4 slash commands (`/big-picture`, `/slice`, `/slice-fresh`, `/plans`).
- **[docs/OPENCODE_AGENTS.example.md](OPENCODE_AGENTS.example.md)** — global `~/.config/opencode/AGENTS.md` operating rules:
  1. **Read first, think second** (`< 150` tokens before reading files/URLs).
  2. **Never draft full files inside `<think>`** (plan invariants/contracts only; write code directly in tool calls).
  3. **Modular files (`<= 300` lines/module)** instead of monolithic rewrites.
  4. **Two-stage execution + plan lifecycle:** `/big-picture` writes a checklist with `<!-- plan-meta: workspace=... | status=active -->`; `/slice next` (or `/slice-fresh` in an isolated subagent context) runs one slice, verifies with Playwright + Vision, ticks `- [x]`, and auto-archives to `~/.opencode/plan/done/` when `X == N`.

---

## 4. Real Artifacts from the Sliced Run

### Initial User Goal (Passed to `/big-picture`)
1. Sharper, more vivid ball numbers and colors.
2. Hide ball numbers while balls are rolling after a shot (solid/striped color only), restoring numbers when returning to aim.
3. Higher-quality aim line and cue stick (replacing the blurry low-res pixel upscale).

### Big Picture Plan Generated by `Qwen4` (`Plan` agent, `xhigh`)

Without writing a single line of premature code, `Qwen4` diagnosed the root architectural bottleneck (`PIX = 2` half-resolution upscale + `antialias: false`), defined the shared module contract, and split the refactor into **6 verifiable slices**:

```markdown
<!-- plan-meta: workspace=<project>/sinuca | status=done | created=2026-12-23 -->
# Plan — Neon Pool: crisp numbers/colors + plain rolling balls + HD aim/cue

Key architectural decision: blurriness comes from internal half-res rendering (`PIX = 2`)
without antialiasing. Switching to `PIX = 1` + `antialias: true` fixes global sharpness at
once (keeping the retro vibe via scanlines/vignette/pixel font). Procedural textures move
out of `game.js` into `textures.js` (<= 300 lines), and each ball holds TWO textures
(`numbered` / `plain`) swapped on shot state transitions.

## Shared Contract (`textures.js` -> `game.js`)
- `canvasTexture(w, h, draw, smooth?)`
- `makeBallTextures(n)` -> `{ numbered: Texture, plain: Texture }` (256px, saturated palette)
- `woodTexture()` -> cue stick grain/varnish texture (256x512)
- `dashTexture()` -> crisp dashed aim strip texture (64x8, RepeatWrapping on X)
- `DIGIT_FONT` / `drawPixelDigits` -> 3x5 high-contrast pixel numerals

## Progress (6/6 completed & auto-archived)
- [x] Slice 1 — Full-resolution render (`PIX = 1`, `antialias: true`) + Vision check
- [x] Slice 2 — Extract `textures.js` (`<= 200` lines) + 256px high-contrast numbered balls
- [x] Slice 3 — Swap ball textures (`numbered` <-> `plain`) on `aim` <-> `rolling`
- [x] Slice 4 — Textured quad aim strip (`dashTexture`) replacing 1px `LineDashedMaterial`
- [x] Slice 5 — 16-segment cue cylinder + `woodTexture()` (256x512) with rings/tip/butt
- [x] Slice 6 — Color saturation calibration + full Playwright regression across all modes
```

### Execution Commands Used
```text
/big-picture <goal>
/slice 1
/slice 2
/slice 3
/slice 4
/slice next
/slice next   # -> ALL SLICES COMPLETE (6/6), auto-archived to ~/.opencode/plan/done/
```
