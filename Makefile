PYTHON ?= python3
QUANT ?=
MODEL ?=
MODELS_DIR ?=
CTX ?= 0
PRESET ?= auto
VISION ?= on
DRAFT_VOCAB ?= en
SPEC ?= 0
VRAM_RESERVE ?= 1024
PORT ?= 19238
WEB_PORT ?= 19239
NEMO_PORT ?= 19242
NEMO_CTX ?= 65536
NEMO_VRAM_RESERVE ?= 1400
NEMO_BUDGET ?= 4096
NEMO_QUANT ?= IQ2_XXS
API_URL ?= http://127.0.0.1:$(PORT)/v1/chat/completions
LABEL ?= rtx3060-strata
CHECKPOINTS ?= 4096,32768,65536,131072,196608,262144
THINK ?= off
EXTRA_ARGS ?=

.PHONY: help setup setup-engine setup-nemochonk doctor doctor-nemochonk dry dry-nemochonk server server-256k server-500k server-nemochonk web chat cli bench bench-full quality-code context-curve test install-hooks privacy-check clean

help:
	@echo ""
	@echo "  strata-lab — High-Throughput Consumer RTX Lab (JetBrains Strata + Slim DFlash2)"
	@echo "  -------------------------------------------------------------------------------"
	@echo "  make setup             Download Strata CUDA 13.5, pack incoai DFlash2, & prepare Qwen4 bundle"
	@echo "  make setup-engine      Install Strata binaries + DFlash2 pack only"
	@echo "  make setup-nemochonk   Download Strata 0.1.94 + NemoChonk-Nano-95B GSQ-RCO (IQ2_XXS) + DMTP-5"
	@echo "  make doctor            Inspect GPU (SM/VRAM), RAM, Strata binaries, and bundles"
	@echo "  make doctor-nemochonk  Inspect NemoChonk-Nano-95B binaries, GGUF, DMTP-5, and guardrails"
	@echo "  make dry               Preview resolved flags and kernel OOM guardrails without launching"
	@echo "  make dry-nemochonk     Preview NemoChonk-Nano-95B guardrails & command without launching"
	@echo "  make server            Start guarded Strata OpenAI API on 127.0.0.1:$(PORT)/v1 (~304K default)"
	@echo "  make server-256k       Start guarded Strata OpenAI API at 256K context"
	@echo "  make server-500k       Start guarded Strata OpenAI API at 500K (512,000) context"
	@echo "  make server-nemochonk  Start guarded NemoChonk-Nano-95B API + Web UI on 127.0.0.1:$(NEMO_PORT)"
	@echo "  make web               Launch Strata + zero-dep local dark-glass Web Chat UI (:$(WEB_PORT))"
	@echo "  make chat              Launch Strata + zero-dep streaming Terminal Chat TUI"
	@echo "  make bench             Run warm 5-workload benchmark (304K & 500K)"
	@echo "  make bench-full        Run tool_calls + Vision + 8-task coding + 4K->263K curve"
	@echo "  make quality-code      Run 8 execution-verified Python coding tasks against running server"
	@echo "  make context-curve     Run filled-context degradation curve (4K -> 256K+) against running server"
	@echo "  make test              Run pure-stdlib unit tests + py_compile"
	@echo "  make install-hooks     Activate Git privacy & syntax hooks (.githooks/)"
	@echo "  make privacy-check     Audit HEAD with scripts/git_guard.py"
	@echo ""

setup:
	@$(PYTHON) scripts/setup_strata.py $(if $(QUANT),--quant "$(QUANT)",) $(if $(MODEL),--source-gguf "$(MODEL)",) $(if $(MODELS_DIR),--models-dir "$(MODELS_DIR)",)

setup-engine:
	@$(PYTHON) scripts/setup_strata.py --engine-only

setup-nemochonk:
	@$(PYTHON) scripts/setup_nemochonk.py --quant "$(NEMO_QUANT)" $(if $(MODELS_DIR),--models-dir "$(MODELS_DIR)",)

doctor:
	@$(PYTHON) scripts/run_strata_safe.py --doctor

doctor-nemochonk:
	@$(PYTHON) scripts/run_nemochonk_safe.py --doctor

dry:
	@$(PYTHON) scripts/run_strata_safe.py --model "$(MODEL)" --quant "$(QUANT)" --ctx "$(CTX)" --preset "$(PRESET)" --vision "$(VISION)" --draft-vocab "$(DRAFT_VOCAB)" --spec "$(SPEC)" --vram-reserve-mib "$(VRAM_RESERVE)" --port "$(PORT)" --extra-args "$(EXTRA_ARGS)" --dry-run

dry-nemochonk:
	@$(PYTHON) scripts/run_nemochonk_safe.py --model "$(MODEL)" --quant "$(QUANT)" --ctx "$(NEMO_CTX)" --vram-reserve-mib "$(NEMO_VRAM_RESERVE)" --reasoning-budget "$(NEMO_BUDGET)" --port "$(NEMO_PORT)" --extra-args "$(EXTRA_ARGS)" --dry-run

server:
	@$(PYTHON) scripts/run_strata_safe.py --model "$(MODEL)" --quant "$(QUANT)" --ctx "$(CTX)" --preset "$(PRESET)" --vision "$(VISION)" --draft-vocab "$(DRAFT_VOCAB)" --spec "$(SPEC)" --vram-reserve-mib "$(VRAM_RESERVE)" --port "$(PORT)" --extra-args "$(EXTRA_ARGS)"

server-256k:
	@$(PYTHON) scripts/run_strata_safe.py --model "$(MODEL)" --quant "$(QUANT)" --ctx 262144 --preset "$(PRESET)" --vision "$(VISION)" --draft-vocab "$(DRAFT_VOCAB)" --spec "$(SPEC)" --vram-reserve-mib "$(VRAM_RESERVE)" --port "$(PORT)" --extra-args "$(EXTRA_ARGS)"

server-500k:
	@$(PYTHON) scripts/run_strata_safe.py --model "$(MODEL)" --quant "$(QUANT)" --ctx 512000 --preset "$(PRESET)" --vision "$(VISION)" --draft-vocab "$(DRAFT_VOCAB)" --spec "$(SPEC)" --vram-reserve-mib "$(VRAM_RESERVE)" --port "$(PORT)" --extra-args "$(EXTRA_ARGS)"

server-nemochonk:
	@$(PYTHON) scripts/run_nemochonk_safe.py --model "$(MODEL)" --quant "$(QUANT)" --ctx "$(NEMO_CTX)" --vram-reserve-mib "$(NEMO_VRAM_RESERVE)" --reasoning-budget "$(NEMO_BUDGET)" --port "$(NEMO_PORT)" --extra-args "$(EXTRA_ARGS)"

web:
	@$(PYTHON) scripts/web_chat.py --api-port "$(PORT)" --web-port "$(WEB_PORT)" --quant "$(QUANT)" --ctx "$(CTX)" --vision "$(VISION)" --ensure-server --open-browser

chat: cli

cli:
	@$(PYTHON) scripts/chat_tui.py --port "$(PORT)" --quant "$(QUANT)" --ctx "$(CTX)" --vision "$(VISION)" --ensure-server

bench:
	@$(PYTHON) scripts/bench_strata.py warm $(if $(QUANT),--quant "$(QUANT)",)

bench-full:
	@$(PYTHON) scripts/bench_strata.py compat_code $(if $(QUANT),--quant "$(QUANT)",) --checkpoints "$(CHECKPOINTS)"

quality-code:
	@$(PYTHON) scripts/coding_eval.py --api-url "$(API_URL)" --mode coding $(if $(filter on 1 true,$(THINK)),--think,) --label "coding-$(LABEL)"

context-curve:
	@$(PYTHON) scripts/coding_eval.py --api-url "$(API_URL)" --mode context-curve --checkpoints "$(CHECKPOINTS)" --label "curve-$(LABEL)"

test:
	@$(PYTHON) -m py_compile scripts/*.py tests/*.py
	@$(PYTHON) -m unittest discover -s tests -v

install-hooks:
	@chmod +x .githooks/pre-commit .githooks/commit-msg .githooks/pre-push scripts/*.py
	@git config core.hooksPath .githooks
	@echo "[hooks] Activated .githooks/pre-commit, .githooks/commit-msg, and .githooks/pre-push"

privacy-check:
	@$(PYTHON) scripts/git_guard.py --head

clean:
	@rm -rf scripts/__pycache__ tests/__pycache__
