#!/usr/bin/env python3
"""Testes automatizados (positivos e negativos/mutação) do repositório fluxo-de-edicao."""

from __future__ import annotations

import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from scipy.io import wavfile

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import beat_sync_bridge  # noqa: E402
import motionclone_runner  # noqa: E402
import scaffold_project  # noqa: E402
import setup_mcps  # noqa: E402


class TestScaffoldProject(unittest.TestCase):
    def test_scaffold_creates_expected_structure_and_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            res = scaffold_project.scaffold_project("minidoc_teste", root=root, fps=30)
            proj = Path(res["project_dir"])
            self.assertTrue(proj.is_dir())
            for sub in scaffold_project.PROJECT_SUBDIRS:
                self.assertTrue((proj / sub).is_dir(), f"Falta subpasta {sub}")

            spec = proj / "00_estilo_e_rulebooks" / "DESIGN_SPEC.md"
            manifest_path = proj / "project_manifest.json"
            self.assertTrue(spec.is_file())
            self.assertTrue(manifest_path.is_file())

            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["video"]["filmcraft_ticks_per_second"], 254_016_000_000)
            self.assertEqual(manifest["bridges"]["filmcraft_port"], 9876)
            self.assertEqual(manifest["bridges"]["effectcraft_port"], 9877)

            # Edita DESIGN_SPEC.md e garante que segunda execução sem --force preserva alteração
            spec.write_text("# Customizado\n", encoding="utf-8")
            scaffold_project.scaffold_project("minidoc_teste", root=root, fps=30, force=False)
            self.assertEqual(spec.read_text(encoding="utf-8"), "# Customizado\n")

    def test_negative_invalid_project_names_and_fps_raise_value_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            invalid_names = ["", "   ", "..", "../fora", "a/b", "a\\b", "-comeca_hifen", "nome com espaco"]
            for bad in invalid_names:
                with self.subTest(bad=bad):
                    with self.assertRaises(ValueError):
                        scaffold_project.scaffold_project(bad, root=root)

            with self.assertRaises(ValueError):
                scaffold_project.scaffold_project("ok_slug", root=root, fps=0)


class TestSetupMcps(unittest.TestCase):
    def test_dry_run_does_not_write_and_apply_preserves_servers_with_backup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cfg = tmp_path / "antigravity" / "mcp_config.json"
            cfg.parent.mkdir(parents=True, exist_ok=True)
            cfg.write_text(
                json.dumps(
                    {
                        "mcpServers": {
                            "everything": {"command": "python", "args": []},
                            "filmcraft-bridge": {"command": "custom-fc", "args": ["--bridge", "9876"]},
                        }
                    }
                ),
                encoding="utf-8",
            )
            backup_dir = tmp_path / "backups"
            entries = setup_mcps.build_mcp_entries(
                tools_root=Path("E:/ferramentas"),
                require_binaries=False,
            )

            dry = setup_mcps.apply_to_configs([cfg], entries, backup_dir=backup_dir, apply=False)
            self.assertTrue(dry[0]["changed"])
            self.assertFalse(dry[0]["applied"])
            self.assertFalse(backup_dir.exists())

            applied = setup_mcps.apply_to_configs([cfg], entries, backup_dir=backup_dir, apply=True)
            self.assertTrue(applied[0]["applied"])
            self.assertIsNotNone(applied[0]["backup"])
            self.assertTrue(Path(applied[0]["backup"]).is_file())

            saved = json.loads(cfg.read_text(encoding="utf-8"))
            servers = saved["mcpServers"]
            self.assertIn("everything", servers)
            self.assertEqual(servers["filmcraft-bridge"]["command"], "custom-fc")
            self.assertIn("effectcraft-bridge", servers)
            self.assertIn("effectcraft-headless", servers)
            self.assertEqual(servers["effectcraft-bridge"]["args"], ["mcp", "--bridge", "9877"])

            again = setup_mcps.apply_to_configs([cfg], entries, backup_dir=backup_dir, apply=True)
            self.assertFalse(again[0]["changed"])
            self.assertFalse(again[0]["applied"])

    def test_negative_invalid_ports_missing_binaries_and_corrupt_json(self) -> None:
        for bad_port in (0, -1, 65536):
            with self.subTest(bad_port=bad_port):
                with self.assertRaises(ValueError):
                    setup_mcps.validate_port(bad_port, "test")

        with self.assertRaises(ValueError):
            setup_mcps.build_mcp_entries(
                tools_root=Path("E:/ferramentas"),
                filmcraft_port=9876,
                effectcraft_port=9876,
                require_binaries=False,
            )

        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                setup_mcps.validate_binaries(Path(tmp), require_binaries=True)

            bad_cfg = Path(tmp) / "bad.json"
            bad_cfg.write_text('["not-an-object"]', encoding="utf-8")
            with self.assertRaises(ValueError):
                setup_mcps.load_mcp_config(bad_cfg)


class TestBeatSyncBridge(unittest.TestCase):
    def test_bpm_beat_map_ticks_and_markers_csv(self) -> None:
        bmap = beat_sync_bridge.generate_bpm_beats(bpm=120, duration_sec=4.0, fps=30)
        self.assertEqual(bmap["detected_beats"], 8)
        self.assertEqual(bmap["ticks_per_frame"], 254_016_000_000 // 30)

        first = bmap["beat_timeline"][0]
        second = bmap["beat_timeline"][1]
        fifth = bmap["beat_timeline"][4]
        self.assertTrue(first["is_downbeat"])
        self.assertEqual(first["suggested_motion"], "hard_cut")
        self.assertEqual(first["sfx_cue"], "impact")
        self.assertEqual(first["spring"], {"stiffness": 300, "damping": 20})

        self.assertFalse(second["is_downbeat"])
        self.assertEqual(second["suggested_motion"], "scale_bump")
        self.assertEqual(second["sfx_cue"], "pop")
        self.assertEqual(second["frame"], 15)
        self.assertEqual(second["filmcraft_ticks"], 15 * (254_016_000_000 // 30))
        self.assertTrue(fifth["is_downbeat"])

        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "markers.csv"
            beat_sync_bridge.export_markers_csv(bmap, csv_path)
            with csv_path.open("r", encoding="utf-8", newline="") as fh:
                rows = list(csv.reader(fh))
            self.assertEqual(rows[0], ["Name", "TimeSec", "Frame", "FilmCraftTicks", "Color", "Motion", "SfxCue"])
            self.assertEqual(len(rows), 9)
            self.assertEqual(rows[1][4], "Red")
            self.assertEqual(rows[2][4], "Blue")

    def test_wav_transient_detection_and_silent_wav(self) -> None:
        sr = 16000
        dur = 3.2
        samples = np.zeros(int(sr * dur), dtype=np.float32)
        for sec in (0.5, 1.5, 2.5):
            idx = int(sec * sr)
            samples[idx : idx + int(0.04 * sr)] = 0.85

        with tempfile.TemporaryDirectory() as tmp:
            wav_path = Path(tmp) / "beats.wav"
            wavfile.write(str(wav_path), sr, (samples * 32767).astype(np.int16))
            res = beat_sync_bridge.detect_wav_beats(wav_path, fps=30)
            self.assertEqual(res["detected_beats"], 3)
            frames = [b["frame"] for b in res["beat_timeline"]]
            for target in (15, 45, 75):
                self.assertTrue(any(abs(f - target) <= 2 for f in frames), f"Esperado pico perto de frame {target}, obtido {frames}")

            silent_path = Path(tmp) / "silent.wav"
            wavfile.write(str(silent_path), sr, np.zeros(sr * 2, dtype=np.int16))
            silent_res = beat_sync_bridge.detect_wav_beats(silent_path, fps=30)
            self.assertEqual(silent_res["detected_beats"], 0)

    def test_enrich_from_huashu_json(self) -> None:
        raw = {
            "bpm": 120,
            "fps": 30,
            "duration_sec": 2.0,
            "total_frames": 60,
            "beat_timeline": [
                {"beat_number": 1, "frame": 0, "time_sec": 0.0, "is_downbeat": True},
                {"beat_number": 2, "frame": 15, "time_sec": 0.5, "is_downbeat": False},
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            jpath = Path(tmp) / "huashu_raw.json"
            jpath.write_text(json.dumps(raw), encoding="utf-8")
            enriched = beat_sync_bridge.enrich_huashu_json(jpath)
            self.assertEqual(enriched["detected_beats"], 2)
            self.assertEqual(enriched["beat_timeline"][1]["filmcraft_ticks"], 15 * (254_016_000_000 // 30))
            self.assertEqual(enriched["beat_timeline"][1]["sfx_cue"], "pop")

    def test_negative_invalid_inputs(self) -> None:
        for bad_bpm in (0, -10, 401):
            with self.subTest(bad_bpm=bad_bpm):
                with self.assertRaises(ValueError):
                    beat_sync_bridge.generate_bpm_beats(bpm=bad_bpm, duration_sec=4.0, fps=30)

        with self.assertRaises(ValueError):
            beat_sync_bridge.generate_bpm_beats(bpm=120, duration_sec=0, fps=30)
        with self.assertRaises(ValueError):
            beat_sync_bridge.generate_bpm_beats(bpm=120, duration_sec=4.0, fps=0)

        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                beat_sync_bridge.detect_wav_beats(Path(tmp) / "nao_existe.wav", fps=30)
            bad_json = Path(tmp) / "corrupt.json"
            bad_json.write_text('{"fps": 30}', encoding="utf-8")
            with self.assertRaises(ValueError):
                beat_sync_bridge.enrich_huashu_json(bad_json)


class TestMotionCloneRunner(unittest.TestCase):
    def test_prepare_t2v_and_i2v_jobs_and_repo_exists(self) -> None:
        mc_dir = Path("E:/ferramentas/MotionClone")
        self.assertTrue((mc_dir / "t2v_video_sample.py").is_file())
        self.assertTrue((mc_dir / "i2v_video_sample.py").is_file())

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            ref_vid = tmp_path / "ref.mp4"
            ref_vid.write_bytes(b"fake-mp4-header")
            cond_img = tmp_path / "cond.png"
            cond_img.write_bytes(b"fake-png-header")

            t2v_jsonl = tmp_path / "t2v.jsonl"
            t2v_rep = motionclone_runner.prepare_job(
                mode="t2v_camera",
                video_path=ref_vid,
                new_prompt="Aerial sweep over historic church",
                out_jsonl=t2v_jsonl,
                seed=77,
                motionclone_dir=mc_dir,
            )
            self.assertIn("t2v_video_sample.py", t2v_rep["command"])
            self.assertEqual(t2v_rep["entry"]["seed"], 77)
            self.assertTrue(t2v_rep["environment"]["repo_present"])

            i2v_jsonl = tmp_path / "i2v.jsonl"
            i2v_rep = motionclone_runner.prepare_job(
                mode="i2v_rgb",
                video_path=ref_vid,
                new_prompt="Pastor walking gently in courtyard",
                out_jsonl=i2v_jsonl,
                condition_image=cond_img,
                motionclone_dir=mc_dir,
            )
            self.assertIn("i2v_video_sample.py", i2v_rep["command"])
            saved_line = json.loads(i2v_jsonl.read_text(encoding="utf-8").strip())
            self.assertEqual(saved_line["condition_image_paths"], [str(cond_img).replace("\\", "/")])

    def test_negative_invalid_mode_missing_files_and_execute_without_cuda(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            ref_vid = tmp_path / "ref.mp4"
            ref_vid.write_bytes(b"fake")

            with self.assertRaises(ValueError):
                motionclone_runner.prepare_job(
                    mode="modo_inexistente",
                    video_path=ref_vid,
                    new_prompt="test",
                    out_jsonl=tmp_path / "bad.jsonl",
                )
            with self.assertRaises(ValueError):
                motionclone_runner.prepare_job(
                    mode="t2v_camera",
                    video_path=ref_vid,
                    new_prompt="   ",
                    out_jsonl=tmp_path / "bad.jsonl",
                )
            with self.assertRaises(ValueError):
                motionclone_runner.prepare_job(
                    mode="i2v_rgb",
                    video_path=ref_vid,
                    new_prompt="valid prompt",
                    out_jsonl=tmp_path / "bad.jsonl",
                    condition_image=None,
                )
            with self.assertRaises(FileNotFoundError):
                motionclone_runner.prepare_job(
                    mode="t2v_camera",
                    video_path=tmp_path / "ausente.mp4",
                    new_prompt="valid prompt",
                    out_jsonl=tmp_path / "bad.jsonl",
                )

            # Sem NVIDIA CUDA / checkpoints, --execute deve abortar com RuntimeError (fail-fast)
            rep = motionclone_runner.prepare_job(
                mode="t2v_camera",
                video_path=ref_vid,
                new_prompt="valid prompt",
                out_jsonl=tmp_path / "ok.jsonl",
            )
            if not rep["environment"]["ready_for_local_inference"]:
                with self.assertRaises(RuntimeError):
                    motionclone_runner.execute_job(rep)


class TestRepoAssetsAndLocalEnvironment(unittest.TestCase):
    def test_skills_exist_in_repo_and_global_antigravity_dir(self) -> None:
        global_skills = Path.home() / ".gemini" / "config" / "skills"
        for skill_name in ("fluxo-de-edicao", "motionclone"):
            repo_skill = REPO_ROOT / "skills" / skill_name / "SKILL.md"
            glob_skill = global_skills / skill_name / "SKILL.md"
            self.assertTrue(repo_skill.is_file(), f"Falta {repo_skill}")
            self.assertTrue(glob_skill.is_file(), f"Falta {glob_skill}")
            content = repo_skill.read_text(encoding="utf-8")
            self.assertEqual(content, glob_skill.read_text(encoding="utf-8"))
            self.assertIn("huashu-motion", content)

        mc_content = (REPO_ROOT / "skills" / "motionclone" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("LPengYang/MotionClone", mc_content)

        for extra_skill in ("motlab", "motlab-assets", "motlab-styles", "huashu-motion"):
            self.assertTrue((global_skills / extra_skill / "SKILL.md").is_file(), f"Falta {extra_skill}")

    def test_effectcraft_binaries_and_global_mcps_registered(self) -> None:
        self.assertTrue(Path("E:/ferramentas/effectcraft/effectcraft.exe").is_file())
        self.assertTrue(Path("E:/ferramentas/effectcraft/effectcraft-cli.exe").is_file())
        self.assertTrue(Path("E:/ferramentas/motlab/bin/motlab.js").is_file())

        for cfg_path in setup_mcps.DEFAULT_CONFIG_PATHS:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            servers = data["mcpServers"]
            for required in ("filmcraft-bridge", "filmcraft-headless", "effectcraft-bridge", "effectcraft-headless"):
                self.assertIn(required, servers, f"{required} ausente em {cfg_path}")

    def test_launch_studio_dry_run_and_negative_port_collision(self) -> None:
        script = REPO_ROOT / "scripts" / "launch_studio.ps1"
        ok = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-App", "All", "-DryRun"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(ok.returncode, 0, ok.stderr)
        plan = json.loads(ok.stdout)
        apps = {item["App"]: item for item in plan}
        self.assertEqual(apps["FilmCraft"]["Port"], 9876)
        self.assertEqual(apps["EffectCraft"]["Port"], 9877)

        fail = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script),
                "-App",
                "All",
                "-FilmCraftPort",
                "9877",
                "-EffectCraftPort",
                "9877",
                "-DryRun",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(fail.returncode, 0)


if __name__ == "__main__":
    unittest.main()
