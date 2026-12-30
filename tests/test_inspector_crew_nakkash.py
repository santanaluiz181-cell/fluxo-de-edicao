#!/usr/bin/env python3
"""Testes positivos, negativos e de mutação para frame_inspector, crew modular, nakkash_bridge e sync_pc."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import frame_inspector  # noqa: E402
import nakkash_bridge  # noqa: E402
import scaffold_project  # noqa: E402
import sync_pc  # noqa: E402


def _make_moving_video(out_path: Path, duration: float = 2.0, fps: int = 10, w: int = 320, h: int = 180) -> Path:
    """Gera vídeo sintético animado via FFmpeg (sem frames pretos nem congelados)."""
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"testsrc=duration={duration}:size={w}x{h}:rate={fps}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        str(out_path),
    ]
    subprocess.run(cmd, check=True)
    return out_path


def _make_black_frozen_video(out_path: Path, duration: float = 2.0, fps: int = 10, w: int = 320, h: int = 180) -> Path:
    """Gera vídeo preto e congelado (mutação negativa para o 06. Inspector)."""
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c=black:s={w}x{h}:r={fps}:d={duration}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        str(out_path),
    ]
    subprocess.run(cmd, check=True)
    return out_path


class TestFrameInspector(unittest.TestCase):
    def test_clean_video_passes_and_emits_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = _make_moving_video(root / "ok.mp4", duration=2.0, fps=10)
            out_dir = root / "review_ok"
            report = frame_inspector.inspect_video(video, out_dir, count=6, gpu="cpu", audio_check=True)
            self.assertEqual(report["status"], "pass")
            self.assertEqual(report["summary"]["redo"], 0)
            self.assertEqual(report["summary"]["ok"], 6)
            self.assertTrue((out_dir / "contact_sheet.png").is_file())
            self.assertTrue((out_dir / "review.md").is_file())
            self.assertTrue((out_dir / "inspection_report.json").is_file())
            self.assertFalse(report["audio_loudness"]["has_audio"])

    def test_mutation_black_frozen_triggers_redo_then_fixed_cycle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad_video = _make_black_frozen_video(root / "bad.mp4", duration=2.0, fps=10)
            bad_out = root / "review_bad"

            cli_bad = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "frame_inspector.py"),
                    str(bad_video),
                    "--out-dir",
                    str(bad_out),
                    "--frames",
                    "6",
                    "--gpu",
                    "cpu",
                    "--strict",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(cli_bad.returncode, 2, cli_bad.stderr or cli_bad.stdout)
            bad_report = json.loads((bad_out / "inspection_report.json").read_text(encoding="utf-8"))
            self.assertEqual(bad_report["status"], "redo")
            self.assertGreater(bad_report["summary"]["redo"], 0)
            all_issues = {iss for f in bad_report["frames"] for iss in f["issues"]}
            self.assertIn("black_frame", all_issues)
            self.assertIn("frozen_run", all_issues)

            # Corrige vídeo e re-inspeciona com --previous-report -> deve transicionar para FIXED
            good_video = _make_moving_video(root / "fixed.mp4", duration=2.0, fps=10)
            good_out = root / "review_fixed"
            cli_fixed = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "frame_inspector.py"),
                    str(good_video),
                    "--out-dir",
                    str(good_out),
                    "--frames",
                    "6",
                    "--gpu",
                    "cpu",
                    "--previous-report",
                    str(bad_out / "inspection_report.json"),
                    "--strict",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(cli_fixed.returncode, 0, cli_fixed.stderr or cli_fixed.stdout)
            fixed_report = json.loads((good_out / "inspection_report.json").read_text(encoding="utf-8"))
            self.assertEqual(fixed_report["status"], "pass")
            self.assertEqual(fixed_report["summary"]["fixed"], bad_report["summary"]["redo"])
            review_md = (good_out / "review.md").read_text(encoding="utf-8")
            self.assertIn("FIXED", review_md)

    def test_edge_clipping_and_flash_spike_detection(self) -> None:
        # Transparent frame with opaque block touching left edge -> edge_clipping
        clipped = np.zeros((100, 100, 4), dtype=np.uint8)
        clipped[10:90, 0:25, :] = (240, 240, 240, 255)
        res = frame_inspector.analyze_frame_array(clipped, index=2, total=4)
        self.assertIn("edge_clipping", res["issues"])

        # Full-bleed opaque frame touching all edges must NOT falsely trigger edge_clipping
        full_bleed = np.full((100, 100, 4), (120, 120, 120, 255), dtype=np.uint8)
        res_full = frame_inspector.analyze_frame_array(full_bleed, index=2, total=4)
        self.assertNotIn("edge_clipping", res_full["issues"])

        # Huge luminance jump -> flash_spike
        bright = np.full((100, 100, 4), (240, 240, 240, 255), dtype=np.uint8)
        dark = np.full((100, 100, 4), (20, 20, 20, 255), dtype=np.uint8)
        res_flash = frame_inspector.analyze_frame_array(bright, prev_rgba=dark, index=2, total=4)
        self.assertIn("flash_spike", res_flash["issues"])

    def test_negative_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(FileNotFoundError):
                frame_inspector.inspect_video(root / "missing.mp4", root / "out")

            with self.assertRaises(ValueError):
                frame_inspector.compute_sample_timestamps(10.0, count=0)

            with self.assertRaises(ValueError):
                frame_inspector.parse_flag_frames("abc")

            corrupt = root / "corrupt.json"
            corrupt.write_text("{not-json", encoding="utf-8")
            video = _make_moving_video(root / "v.mp4", duration=1.0, fps=10)
            with self.assertRaises(ValueError):
                frame_inspector.inspect_video(video, root / "out", count=3, gpu="cpu", previous_report_path=corrupt)


class TestModularCrewAndScaffold(unittest.TestCase):
    def test_modular_crew_template_offline_deterministic_and_js_valid(self) -> None:
        tpl_path = REPO_ROOT / "skills" / "editar-video" / "templates" / "modular-crew-scene.html"
        self.assertTrue(tpl_path.is_file())
        html = tpl_path.read_text(encoding="utf-8")

        for token in ("window.quadro", "window.setCrewConfig", "CREW_ASSET", "CREW_SCENE", "CREW_CAMERA", "CREW_MOTION", "CREW_BEATS"):
            self.assertIn(token, html)

        html_no_ns = html.replace("http://www.w3.org/2000/svg", "")
        self.assertNotIn("http://", html_no_ns)
        self.assertNotIn("https://", html_no_ns)
        self.assertNotIn("Math.random", html)

        if shutil.which("node"):
            scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
            self.assertTrue(scripts)
            with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
                tf.write(scripts[-1])
                js_path = Path(tf.name)
            try:
                proc = subprocess.run(["node", "--check", str(js_path)], capture_output=True, text=True, check=False)
                self.assertEqual(proc.returncode, 0, proc.stderr)
            finally:
                js_path.unlink(missing_ok=True)

    def test_scaffold_crew_style_creates_contracts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            res = scaffold_project.scaffold_project("proj_crew", root=root, style="crew")
            self.assertEqual(res["style"], "crew")
            crew_dir = Path(res["crew_dir"])
            self.assertTrue(crew_dir.is_dir())
            for fname in ("01_asset.js", "02_scene.js", "03_camera.js", "04_motion.js", "05_beats.json"):
                self.assertTrue((crew_dir / fname).is_file(), f"Falta {fname}")
            beats = json.loads((crew_dir / "05_beats.json").read_text(encoding="utf-8"))
            self.assertIsInstance(beats["beats"], list)
            spec = Path(res["design_spec"]).read_text(encoding="utf-8")
            self.assertIn("frame_inspector.py", spec)

            with self.assertRaises(ValueError):
                scaffold_project.scaffold_project("bad", root=root, style="invalid")

    def test_docs_cross_references(self) -> None:
        self.assertTrue((REPO_ROOT / "skills" / "fluxo-de-edicao" / "references" / "modular-motion-crew.md").is_file())
        self.assertTrue((REPO_ROOT / "skills" / "fluxo-de-edicao" / "references" / "nakkash-motion.md").is_file())
        for rel in (
            "README.md",
            "skills/fluxo-de-edicao/SKILL.md",
            "skills/fluxo-de-edicao/references/audio-and-qa-gates.md",
            "skills/editar-video/SKILL.md",
            "skills/editar-video/render.md",
        ):
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("frame_inspector.py", text, f"Falta frame_inspector.py em {rel}")


class TestNakkashBridge(unittest.TestCase):
    def test_presets_pass_validation_and_mutations_fail(self) -> None:
        for preset in nakkash_bridge.PRESETS:
            scene = nakkash_bridge.build_preset_scene(preset, title="Teste", subtitle="Sub")
            self.assertEqual(nakkash_bridge.validate_scene_dict(scene), [], f"Falha no preset {preset}")

        bad = nakkash_bridge.build_preset_scene("title-card")
        bad["nakkash"] = 2
        self.assertTrue(nakkash_bridge.validate_scene_dict(bad))

        bad_size = nakkash_bridge.build_preset_scene("title-card")
        bad_size["size"] = "invalid"
        self.assertTrue(nakkash_bridge.validate_scene_dict(bad_size))

        bad_fps = nakkash_bridge.build_preset_scene("title-card")
        bad_fps["fps"] = 0
        self.assertTrue(nakkash_bridge.validate_scene_dict(bad_fps))

        dup_id = nakkash_bridge.build_preset_scene("title-card")
        dup_id["layers"][1]["id"] = dup_id["layers"][0]["id"]
        self.assertTrue(any("duplicado" in e for e in nakkash_bridge.validate_scene_dict(dup_id)))

        empty_layers = nakkash_bridge.build_preset_scene("title-card")
        empty_layers["layers"] = []
        self.assertTrue(nakkash_bridge.validate_scene_dict(empty_layers))

    def test_pack_png_sequence_mov_alpha_and_mp4(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frames = root / "frames"
            frames.mkdir()
            for i in range(5):
                arr = np.zeros((120, 160, 4), dtype=np.uint8)
                x0 = 10 + i * 16
                arr[20:100, x0 : x0 + 50, :] = (242, 92, 5, 255)
                Image.fromarray(arr, mode="RGBA").save(frames / f"frame_{i:03d}.png")

            mov_out = nakkash_bridge.pack_png_sequence_ffmpeg(frames, root / "out_alpha.mov", fps=10, alpha=True)
            self.assertTrue(mov_out.is_file())
            probe_mov = subprocess.run(
                ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=pix_fmt", "-of", "default=nw=1:nk=1", str(mov_out)],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("argb", probe_mov.stdout.strip().lower())

            mp4_out = nakkash_bridge.pack_png_sequence_ffmpeg(frames, root / "out.mp4", fps=10, alpha=False, encoder="libx264")
            self.assertTrue(mp4_out.is_file())
            probe_mp4 = subprocess.run(
                ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=pix_fmt", "-of", "default=nw=1:nk=1", str(mp4_out)],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(probe_mp4.stdout.strip().lower(), "yuv420p")

            empty_dir = root / "empty"
            empty_dir.mkdir()
            with self.assertRaises(ValueError):
                nakkash_bridge.pack_png_sequence_ffmpeg(empty_dir, root / "nope.mp4")

    def test_cli_check_env_and_install_dry_run(self) -> None:
        env_proc = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "nakkash_bridge.py"), "check-env"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(env_proc.returncode, 0, env_proc.stderr)
        env_data = json.loads(env_proc.stdout)
        self.assertIn("rustc_ok_1_92", env_data)

        inst_proc = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "nakkash_bridge.py"), "install", "--dry-run"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(inst_proc.returncode, 0, inst_proc.stderr)
        self.assertEqual(json.loads(inst_proc.stdout)["mode"], "dry-run")


class TestSyncPc(unittest.TestCase):
    def test_sync_detects_drift_applies_and_ignores_pycache(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src_skills = root / "repo" / "skills"
            dst_skills = root / "global_skills"
            for name in sync_pc.MANAGED_SKILLS:
                sd = src_skills / name
                sd.mkdir(parents=True)
                (sd / "SKILL.md").write_text(f"# {name}\nhello\n", encoding="utf-8")
                pc = sd / "__pycache__"
                pc.mkdir()
                (pc / "junk.pyc").write_bytes(b"pyc")

            # Inicialmente fora de sincronia
            pre = sync_pc.sync_skills(src_skills, dst_skills, apply=False)
            self.assertFalse(pre["all_in_sync"])

            # Aplica espelhamento
            applied = sync_pc.sync_skills(src_skills, dst_skills, apply=True)
            self.assertTrue(applied["all_in_sync"])
            self.assertFalse((dst_skills / "fluxo-de-edicao" / "__pycache__").exists())

            # CRLF vs LF continua in_sync
            skill_dst = dst_skills / "fluxo-de-edicao" / "SKILL.md"
            normalized = skill_dst.read_bytes().replace(b"\r\n", b"\n")
            skill_dst.write_bytes(normalized.replace(b"\n", b"\r\n"))
            post = sync_pc.sync_skills(src_skills, dst_skills, apply=False)
            self.assertTrue(post["all_in_sync"])

            # Arquivo extra é detectado e removido no apply
            stale = dst_skills / "fluxo-de-edicao" / "stale.md"
            stale.write_text("old", encoding="utf-8")
            drift = sync_pc.sync_skills(src_skills, dst_skills, apply=False)
            self.assertFalse(drift["all_in_sync"])
            self.assertIn("stale.md", drift["skills"]["fluxo-de-edicao"]["extra_in_dst"])
            sync_pc.sync_skills(src_skills, dst_skills, apply=True)
            self.assertFalse(stale.exists())

            with self.assertRaises(FileNotFoundError):
                sync_pc.sync_skills(root / "missing_skills", dst_skills, apply=False)


if __name__ == "__main__":
    unittest.main()
