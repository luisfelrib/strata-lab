#!/usr/bin/env python3
"""Pure-stdlib unit tests for strata-lab guardrails, bundle discovery, and Web UI."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import git_guard  # noqa: E402
import json
import model_storage as ms  # noqa: E402
import run_nemochonk_safe as rn  # noqa: E402
import run_strata_safe as rs  # noqa: E402
import setup_nemochonk as sn  # noqa: E402
import web_chat  # noqa: E402


def _gpu(
    name: str = "NVIDIA GeForce RTX 3060",
    vram_total: float = 12.0,
    vram_free: float = 11.4,
    sm: str = "8.6",
    detected: bool = True,
) -> rs.GPUInfo:
    return rs.GPUInfo(
        detected=detected,
        name=name,
        vram_total_gb=vram_total,
        vram_used_gb=round(max(0.0, vram_total - vram_free), 2),
        vram_free_gb=vram_free,
        compute_cap=sm,
        driver_version="580.196.07",
        temp_c=45,
    )


def _mem(total: float = 31.2, avail: float = 26.0) -> rs.MemoryInfo:
    return rs.MemoryInfo(ram_total_gb=total, ram_available_gb=avail)


class TestStrataLauncher(unittest.TestCase):
    def test_preset_resolution(self) -> None:
        self.assertEqual(rs.resolve_preset(_gpu(vram_total=12.0), "auto"), "12gb")
        self.assertEqual(rs.resolve_preset(_gpu(vram_total=16.0), "auto"), "16gb")
        self.assertEqual(rs.resolve_preset(_gpu(vram_total=24.0), "auto"), "24gb")
        self.assertEqual(rs.resolve_preset(_gpu(vram_total=32.0), "auto"), "32gb")
        self.assertEqual(rs.resolve_preset(_gpu(vram_total=12.0), "16gb"), "16gb")

    def test_guardrails_block_low_vram_and_warn_turing(self) -> None:
        warns, errs = rs.check_guardrails(_gpu(vram_free=11.4), _mem(), 311296, 1024)
        self.assertEqual((warns, errs), ([], []))

        # Low free VRAM (parallel app) -> hard block unless allow_unsafe
        w_busy, e_busy = rs.check_guardrails(_gpu(vram_free=5.0), _mem(), 311296, 1024, allow_unsafe=False)
        self.assertTrue(any("Insufficient free VRAM" in e for e in e_busy))
        w_u, e_u = rs.check_guardrails(_gpu(vram_free=5.0), _mem(), 311296, 1024, allow_unsafe=True)
        self.assertEqual(e_u, [])
        self.assertTrue(any("Insufficient free VRAM" in w for w in w_u))

        # SM 7.5 Turing -> explicit warning pointing to qwen4-turing-lab
        w_tur, _ = rs.check_guardrails(_gpu(name="GTX 1660 SUPER", vram_total=6.0, vram_free=5.4, sm="7.5"), _mem(), 131072, 1024, allow_unsafe=True)
        self.assertTrue(any("qwen4-turing-lab" in w for w in w_tur))

        # 16 GB RAM host -> warning about pinned ~20-23 GiB RAM
        w_ram, _ = rs.check_guardrails(_gpu(vram_free=11.4), _mem(total=15.6, avail=12.0), 311296, 1024)
        self.assertTrue(any("< 24 GiB" in w for w in w_ram))

    def test_bundle_discovery_prefers_q3kxl_over_iq4xs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bdir = Path(tmp)
            iq4 = bdir / "Qwen4-35B-A3B-UD-IQ4_XS"
            q3 = bdir / "Qwen4-35B-A3B-UD-Q3_K_XL"
            iq4.mkdir()
            (iq4 / "qwen4-bundle.json").write_text("{}", encoding="utf-8")
            self.assertEqual(rs.discover_bundle(bundles_dir=bdir), iq4)

            q3.mkdir()
            (q3 / "qwen4-bundle.json").write_text("{}", encoding="utf-8")
            self.assertEqual(rs.discover_bundle(bundles_dir=bdir), q3)
            self.assertEqual(rs.discover_bundle(quant_pref="UD-IQ4_XS", bundles_dir=bdir), iq4)

    def test_build_command_flags(self) -> None:
        cmd, _ = rs.build_strata_command(
            run_strata_sh=Path("/opt/strata/run-strata.sh"),
            model_or_bundle=Path("/opt/bundles/Qwen4-35B-A3B-UD-Q3_K_XL"),
            preset="12gb",
            host="127.0.0.1",
            port=19238,
            ctx_size=512000,
            vram_reserve_mib=1024,
            draft_pack=Path("/opt/bundles/dflash2/incoai.pack"),
            draft_vocab="en",
            vision_enabled=True,
            prepare_dir=Path("/opt/bundles"),
        )
        for req in ("--preset", "12gb", "--ctx-size", "512000", "--vram-reserve-mib", "1024", "--draft-model", "--draft-vocab", "en", "--no-api-key"):
            self.assertIn(req, cmd)
        self.assertNotIn("--no-vision", cmd)

        cmd_novis, _ = rs.build_strata_command(
            run_strata_sh=Path("/opt/strata/run-strata.sh"),
            model_or_bundle=Path("/opt/bundles/Qwen4-35B-A3B-UD-Q3_K_XL"),
            preset="12gb",
            host="127.0.0.1",
            port=19238,
            ctx_size=0,
            vram_reserve_mib=1024,
            draft_pack=None,
            draft_vocab="off",
            vision_enabled=False,
            prepare_dir=Path("/opt/bundles"),
        )
        self.assertIn("--no-vision", cmd_novis)
        self.assertNotIn("--ctx-size", cmd_novis)
        self.assertNotIn("--draft-model", cmd_novis)

    def test_web_chat_html_contains_core_ui_hooks(self) -> None:
        self.assertIn("/api/v1/chat/completions", web_chat.HTML_PAGE)
        self.assertIn("/api/telemetry", web_chat.HTML_PAGE)
        self.assertIn("reasoning_content", web_chat.HTML_PAGE)
        self.assertIn("image_url", web_chat.HTML_PAGE)
        self.assertIn("think-spinner", web_chat.HTML_PAGE)
        self.assertIn("scrollToBottomIfFollowing", web_chat.HTML_PAGE)
        self.assertIn("jumpBottomBtn", web_chat.HTML_PAGE)

    def test_git_guard_blocks_strata_artifacts(self) -> None:
        self.assertTrue(git_guard.check_path("bundles/Qwen4-35B-A3B-UD-Q3_K_XL/trunk40.gguf"))
        self.assertTrue(git_guard.check_path("engine/junie-cuda135/bin/strata-server"))
        self.assertTrue(git_guard.check_path("dflash2.pack"))
        self.assertTrue(git_guard.check_path("NemoChonk-Nano-95B-A7B-DMTP5.strata"))
        self.assertEqual(git_guard.check_path("scripts/run_strata_safe.py"), [])
        self.assertEqual(git_guard.check_path("scripts/run_nemochonk_safe.py"), [])

    def test_nemochonk_guardrails_discovery_and_profile(self) -> None:
        warns, errs = rn.check_guardrails(_gpu(vram_free=11.4), _mem(total=31.2, avail=28.0), 65536, 1400)
        self.assertEqual((warns, errs), ([], []))

        _, e_busy = rn.check_guardrails(_gpu(vram_free=6.0), _mem(), 65536, 1400, allow_unsafe=False)
        self.assertTrue(any("Insufficient free VRAM" in e for e in e_busy))

        w_ram, _ = rn.check_guardrails(_gpu(vram_free=11.4), _mem(total=15.6, avail=12.0), 65536, 1400)
        self.assertTrue(any("< 30 GiB" in w for w in w_ram))

        with tempfile.TemporaryDirectory() as tmp:
            mdir = Path(tmp) / rn.DEFAULT_MODEL_SUBDIR
            (mdir / "tokenizer").mkdir(parents=True)
            (mdir / "tokenizer" / "tekken.json").write_text("{}", encoding="utf-8")
            iq3 = mdir / "NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ3_S.gguf"
            iq2 = mdir / "NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ2_XXS.gguf"
            dmtp = mdir / rn.DMTP5_FILENAME
            iq3.write_bytes(b"x")
            dmtp.write_bytes(b"y")
            self.assertEqual(rn.discover_nemochonk_gguf(models_dir=Path(tmp)), iq3.resolve())

            iq2.write_bytes(b"z")
            self.assertEqual(rn.discover_nemochonk_gguf(models_dir=Path(tmp)), iq2.resolve())
            self.assertEqual(rn.discover_nemochonk_gguf(quant_pref="IQ3_S", models_dir=Path(tmp)), iq3.resolve())

            found_dmtp, found_tok = rn.discover_companions(iq2)
            self.assertEqual(found_dmtp, dmtp)
            self.assertEqual(found_tok, mdir / "tokenizer")

            cfg = rn.build_nemochonk_profile(
                engine_dir=Path("/opt/ncx"),
                control_dir=Path("/opt/ctrl"),
                model_gguf=iq2,
                tokenizer_dir=found_tok,
                dmtp5_path=found_dmtp,
                host="127.0.0.1",
                port=19242,
                ctx_size=65536,
                vram_reserve_mib=1400,
                reasoning_budget=4096,
            )
            self.assertEqual(cfg["arch"], "nemochonk")
            self.assertEqual(cfg["model_name"], "nemochonk-nano-95b-a7b-gsq-rco-iq2_xxs")
            self.assertEqual(cfg["vram_reserve_mib"], 1400)
            self.assertEqual(cfg["reasoning_budget_tokens"], 4096)
            self.assertEqual(cfg["nemochonk_dmtp5"], str(found_dmtp))

        self.assertIn("IQ2_XXS", sn.GSQRCO_QUANTS)
        dock = json.loads((REPO_ROOT / "dock-profile-nemochonk.json").read_text(encoding="utf-8"))
        self.assertEqual(dock["id"], "strata-nemochonk")
        self.assertEqual(dock["port"], 19242)
        self.assertIn("scripts/run_nemochonk_safe.py", dock["start_cmd"])

    def test_shared_model_storage_migrates_and_links_without_touching_gitkeep(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo_models = root / "repo" / "models"
            shared = root / "shared"
            (repo_models / "mmproj").mkdir(parents=True)
            (repo_models / ".gitkeep").write_text("", encoding="utf-8")
            (repo_models / "mmproj" / "mmproj-BF16.gguf").write_bytes(b"test")
            (shared / "UD-IQ4_XS").mkdir(parents=True)

            migrated, linked = ms.sync_repo_model_links(repo_models, shared)
            self.assertEqual(migrated, ["mmproj"])
            self.assertEqual(linked, ["UD-IQ4_XS"])
            self.assertTrue((repo_models / ".gitkeep").is_file())
            self.assertTrue((repo_models / "mmproj").is_symlink())
            self.assertTrue((shared / "mmproj" / "mmproj-BF16.gguf").is_file())


if __name__ == "__main__":
    unittest.main()
