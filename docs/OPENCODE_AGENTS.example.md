# Global OpenCode Operating Rules (Example for Local Qwen4 / Strata)

Copy this file to `~/.config/opencode/AGENTS.md` alongside [`opencode.example.json`](../opencode.example.json) to prevent output-limit truncation (`finish=length`), excessive reasoning loops, and context bloat on multi-feature coding tasks with local reasoning models.

## 1. Read First, Think Second
- Whenever the user references local files, directories, or URLs, inspect/fetch them **first** with brief reasoning (`< 150` tokens) before designing a solution.
- Never design or draft an implementation before reading the referenced source material and existing code.

## 2. Never Draft Full Code Inside Thinking / Reasoning
- Keep `<think>` / reasoning focused on architecture, invariants, edge cases, and tool selection — **never write complete files, full HTML/CSS/JS modules, or dozens of code blocks inside reasoning**.
- Reasoning tokens share the per-turn `output` budget (`32,768` tokens) with tool-call arguments. Writing long code drafts inside reasoning wastes time and causes `tool.input-incomplete` (`finish=length`) errors.

## 3. Modular Files & Safe Chunk Sizes
- Prefer clean, modular files (`<= 300` lines per module) instead of growing a single monolithic file.
- Keep each `write` or `edit` tool call focused and compact (typically `< 250` lines per call). If a large file must be created, build it in clean modular files or sequential verified edits.

## 4. Two-Stage Workflow & Plan Lifecycle
For any request involving multiple features or architectural changes:
1. **Big Picture first** (`/big-picture`): define modules, shared interfaces/contracts, and an ordered checklist of small verifiable slices saved to `~/.opencode/plan/<project>-<slug>.md` with a line-1 metadata header:
   `<!-- plan-meta: workspace=<ABSOLUTE_CWD> | status=active | created=<YYYY-MM-DD> -->`
2. **One Slice at a time** (`/slice` or `/slice-fresh`):
   - Target only the `status=active` plan for the current workspace (ignore `~/.opencode/plan/done/`). If multiple `status=active` plans exist for the same workspace, ask the user to pick one via `/plans focus <name>`.
   - Read only the plan + the 1–3 files relevant to the current slice.
   - Outline the sub-step briefly (`<= 8` bullets), implement cleanly, run the slice's verification check, and mark `- [x]` in the plan.
   - When the final slice completes (`X == N`), set `status=done` and archive the file into `~/.opencode/plan/done/<YYYY-MM-DD>-<filename>`.
3. **Multi-plan management** (`/plans`): use `/plans`, `/plans focus <name>`, `/plans pause <name>`, and `/plans done <name>` to juggle multiple plans cleanly.

## 5. Verification & Vision
- Always run a concrete check after code changes (syntax check, unit/smoke test, or headless browser check).
- Local Qwen4 supports **Vision (`image`)**: when building or modifying UI/canvas/Three.js scenes, capture screenshots (e.g. via Playwright) and inspect them directly with the `read` tool to verify visual sharpness, layout, and rendering.
