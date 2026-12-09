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
            self.assertIn("blender", servers)
            self.assertEqual(servers["effectcraft-bridge"]["args"], ["mcp", "--bridge", "9877"])
            self.assertTrue(servers["blender"]["command"].endswith("rust-blender-mcp.exe"))

            again = setup_mcps.apply_to_configs([cfg], entries, backup_dir=backup_dir, apply=True)
            self.assertFalse(again[0]["changed"])
            self.assertFalse(again[0]["applied"])

            with self.assertRaises(FileNotFoundError):
                setup_mcps.build_mcp_entries(
                    tools_root=tmp_path / "sem_blender",
                    require_binaries=False,
                    include_blender=True,
                    require_blender=True,
                )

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


class TestFalaAndMontarPipeline(unittest.TestCase):
    def test_tratar_fala_and_montar_end_to_end(self) -> None:
        tratar_script = REPO_ROOT / "skills" / "tratar-fala" / "scripts" / "tratar.py"
        montar_script = REPO_ROOT / "skills" / "editar-video" / "scripts" / "montar.py"
        sys.path.insert(0, str(tratar_script.parent))
        sys.path.insert(0, str(montar_script.parent))
        import montar as montar_mod  # noqa: E402
        import tratar as tratar_mod  # noqa: E402

        sr = 48000
        dur = 3.6
        t = np.arange(int(sr * dur)) / sr
        samples = np.zeros(len(t), dtype=np.float32)
        for s0, s1 in ((0.3, 1.0), (2.3, 3.0)):
            mask = (t >= s0) & (t < s1)
            samples[mask] = 0.5 * np.sin(2 * np.pi * 220 * t[mask])

        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp)
            bruto = proj / "bruto.wav"
            wavfile.write(str(bruto), sr, (samples * 32767).astype(np.int16))

            words = [
                {"txt": "Olá", "ini": 0.32, "fim": 0.65},
                {"txt": "mundo.", "ini": 0.68, "fim": 0.98},
                {"txt": "Teste", "ini": 2.32, "fim": 2.65},
                {"txt": "final.", "ini": 2.68, "fim": 2.98},
            ]
            trans_path = proj / "transcricao.json"
            trans_path.write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")

            fala_dir = proj / "fala"
            proc_tratar = subprocess.run(
                [
                    sys.executable,
                    str(tratar_script),
                    str(bruto),
                    "--saida",
                    str(fala_dir),
                    "--vel",
                    "1.15",
                    "--transcricao",
                    str(trans_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_tratar.returncode, 0, proc_tratar.stderr)
            self.assertTrue((fala_dir / "fala-tratada.wav").is_file())
            self.assertTrue((fala_dir / "relatorio.md").is_file())
            palavras_data = json.loads((fala_dir / "palavras.json").read_text(encoding="utf-8"))
            self.assertLess(palavras_data["duracao"], 3.0)
            self.assertEqual(len(palavras_data["palavras"]), 4)

            enc = montar_mod.encoder("auto")
            self.assertEqual(enc[1], "h264_amf")
            self.assertEqual(tratar_mod.detect_video_encoder("cpu")[1], "libx264")

            edicao_dir = proj / "edicao"
            edicao_dir.mkdir(parents=True, exist_ok=True)
            montagem = {
                "largura": 320,
                "altura": 320,
                "fps": 15,
                "base": None,
                "fundo": "#151515",
                "legenda": {
                    "fonte": "Arial",
                    "tamanho": 22,
                    "cor": "#FFFFFF",
                    "destaque": "#F5BD42",
                    "corContorno": "#151515",
                    "contorno": 2,
                    "posicao": "baixo",
                    "margem": 24,
                    "palavrasPorVez": 2,
                },
                "camadas": [],
            }
            (edicao_dir / "montagem.json").write_text(json.dumps(montagem), encoding="utf-8")

            proc_montar = subprocess.run(
                [sys.executable, str(montar_script), str(proj)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_montar.returncode, 0, proc_montar.stderr)
            out_mp4 = edicao_dir / "final" / "video-v01.mp4"
            self.assertTrue(out_mp4.is_file())
            self.assertGreater(out_mp4.stat().st_size, 1000)

            probe = subprocess.run(
                ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(out_mp4)],
                capture_output=True,
                text=True,
                check=True,
            )
            codecs = {s["codec_type"] for s in json.loads(probe.stdout)["streams"]}
            self.assertEqual(codecs, {"video", "audio"})

    def test_negative_tratar_and_montar_reject_invalid_inputs(self) -> None:
        tratar_script = REPO_ROOT / "skills" / "tratar-fala" / "scripts" / "tratar.py"
        montar_script = REPO_ROOT / "skills" / "editar-video" / "scripts" / "montar.py"
        sys.path.insert(0, str(montar_script.parent))
        import montar as montar_mod  # noqa: E402

        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp)
            bruto = proj / "bruto.wav"
            wavfile.write(str(bruto), 48000, np.zeros(48000, dtype=np.int16))
            fala_dir = proj / "fala"
            fala_dir.mkdir()

            bad_vel = subprocess.run(
                [sys.executable, str(tratar_script), str(bruto), "--saida", str(proj / "fala2"), "--vel", "2.0"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(bad_vel.returncode, 0)

            occupied = subprocess.run(
                [sys.executable, str(tratar_script), str(bruto), "--saida", str(fala_dir)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(occupied.returncode, 0)

            bad_order = proj / "bad_words.json"
            bad_order.write_text(
                json.dumps([{"txt": "B", "ini": 0.5, "fim": 0.8}, {"txt": "A", "ini": 0.1, "fim": 0.4}]),
                encoding="utf-8",
            )
            bad_ts = subprocess.run(
                [
                    sys.executable,
                    str(tratar_script),
                    str(bruto),
                    "--saida",
                    str(proj / "fala3"),
                    "--transcricao",
                    str(bad_order),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(bad_ts.returncode, 0)

            with self.assertRaises(ValueError):
                montar_mod.cor("#GGGGGG")
            with self.assertRaises(ValueError):
                montar_mod.montar(proj, {"largura": 321, "altura": 320, "fps": 15}, "cpu")

            wavfile.write(str(fala_dir / "fala-tratada.wav"), 48000, np.zeros(48000, dtype=np.int16))
            (fala_dir / "palavras.json").write_text(
                json.dumps({"duracao": 9.9, "palavras": []}),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                montar_mod.montar(proj, {"largura": 320, "altura": 320, "fps": 15}, "cpu")


class TestRepoAssetsAndLocalEnvironment(unittest.TestCase):
    @staticmethod
    def _split_skill_frontmatter(text: str) -> tuple[str, str]:
        lines = text.splitlines()
        if len(lines) >= 3 and lines[0].strip() == "---":
            for idx in range(1, len(lines)):
                if lines[idx].strip() == "---":
                    name_val = ""
                    for fm in lines[1:idx]:
                        if fm.strip().startswith("name:"):
                            name_val = fm.split(":", 1)[1].strip().strip("\"'")
                            break
                    body = "\n".join(lines[idx + 1 :]).strip()
                    return name_val, body
        return "", text.strip()

    def test_skills_exist_in_repo_and_global_antigravity_dir(self) -> None:
        global_skills = Path.home() / ".gemini" / "config" / "skills"
        for skill_name in ("fluxo-de-edicao", "motionclone", "roteiro", "tratar-fala", "editar-video"):
            repo_skill = REPO_ROOT / "skills" / skill_name / "SKILL.md"
            glob_skill = global_skills / skill_name / "SKILL.md"
            self.assertTrue(repo_skill.is_file(), f"Falta {repo_skill}")
            self.assertTrue(glob_skill.is_file(), f"Falta {glob_skill}")
            repo_name, repo_body = self._split_skill_frontmatter(repo_skill.read_text(encoding="utf-8"))
            glob_name, glob_body = self._split_skill_frontmatter(glob_skill.read_text(encoding="utf-8"))
            self.assertEqual(repo_name, glob_name, f"Frontmatter name divergiu em {skill_name}")
            self.assertEqual(repo_body, glob_body, f"Corpo Markdown divergiu em {skill_name}")

        for rel_script in (
            "tratar-fala/scripts/tratar.py",
            "editar-video/scripts/montar.py",
            "editar-video/scripts/animar.mjs",
        ):
            repo_sc = REPO_ROOT / "skills" / rel_script
            glob_sc = global_skills / rel_script
            self.assertTrue(repo_sc.is_file(), f"Falta {repo_sc}")
            self.assertTrue(glob_sc.is_file(), f"Falta {glob_sc}")
            self.assertEqual(repo_sc.read_text(encoding="utf-8"), glob_sc.read_text(encoding="utf-8"))

        fluxo_content = (REPO_ROOT / "skills" / "fluxo-de-edicao" / "SKILL.md").read_text(encoding="utf-8")
        for ref in ("huashu-motion", "/roteiro", "/tratar-fala", "/editar-video", "style_xray.py"):
            self.assertIn(ref, fluxo_content)

        mc_content = (REPO_ROOT / "skills" / "motionclone" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("LPengYang/MotionClone", mc_content)
        self.assertIn("huashu-motion", mc_content)

        for required_global in ("motlab", "huashu-motion", "langextract", "blender-desmontando"):
            self.assertTrue((global_skills / required_global / "SKILL.md").is_file(), f"Falta {required_global}")

        motlab_skills = Path("E:/ferramentas/motlab/skills")
        for extra_skill in ("motlab-assets", "motlab-styles"):
            found = (global_skills / extra_skill / "SKILL.md").is_file() or (motlab_skills / extra_skill / "SKILL.md").is_file()
            self.assertTrue(found, f"Falta {extra_skill} no escopo global e em {motlab_skills}")

    def test_effectcraft_binaries_and_global_mcps_registered(self) -> None:
        self.assertTrue(Path("E:/ferramentas/effectcraft/effectcraft.exe").is_file())
        self.assertTrue(Path("E:/ferramentas/effectcraft/effectcraft-cli.exe").is_file())
        self.assertTrue(Path("E:/ferramentas/motlab/bin/motlab.js").is_file())
        self.assertTrue(Path("E:/ferramentas/rust-blender-mcp/rust-blender-mcp.exe").is_file())

        for cfg_path in setup_mcps.DEFAULT_CONFIG_PATHS:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            servers = data["mcpServers"]
            for required in ("filmcraft-bridge", "filmcraft-headless", "effectcraft-bridge", "effectcraft-headless", "blender"):
                self.assertIn(required, servers, f"{required} ausente em {cfg_path}")

    def test_install_blender_mcp_platform_matrix_and_dry_run(self) -> None:
        import install_blender_mcp  # noqa: WPS433

        self.assertEqual(install_blender_mcp.select_release_asset("Windows", "AMD64"), "rust-blender-mcp-x86_64-pc-windows-msvc.zip")
        self.assertEqual(install_blender_mcp.select_release_asset("Linux", "x86_64"), "rust-blender-mcp-x86_64-unknown-linux-gnu.tar.gz")
        self.assertEqual(install_blender_mcp.select_release_asset("Linux", "aarch64"), "rust-blender-mcp-aarch64-unknown-linux-gnu.tar.gz")
        self.assertEqual(install_blender_mcp.select_release_asset("Darwin", "x86_64"), "rust-blender-mcp-x86_64-apple-darwin.tar.gz")
        with self.assertRaises(ValueError):
            install_blender_mcp.select_release_asset("Plan9", "mips")

        installer = REPO_ROOT / "scripts" / "install_blender_mcp.py"
        dry = subprocess.run(
            [sys.executable, str(installer), "--dry-run", "--tools-root", "E:/ferramentas"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(dry.returncode, 0, dry.stderr)
        plan = json.loads(dry.stdout)
        self.assertTrue(plan["dry_run"])
        self.assertIn("rust-blender-mcp", plan["asset"])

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

        bl = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-App", "Blender", "-DryRun"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(bl.returncode, 0, bl.stderr)
        bl_plan = json.loads(bl.stdout)
        self.assertIsInstance(bl_plan, list)
        self.assertEqual(bl_plan[0]["App"], "Blender")
        self.assertTrue(bl_plan[0]["Exe"].lower().endswith("blender.exe"))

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


class TestStyleXray(unittest.TestCase):
    def test_classify_shape_timecode_cuts_and_palette_mutation(self) -> None:
        import style_xray  # noqa: WPS433

        self.assertEqual(style_xray.classify_shape(1920, 1080), "landscape")
        self.assertEqual(style_xray.classify_shape(1080, 1920), "vertical")
        self.assertEqual(style_xray.classify_shape(1080, 1080), "square")
        with self.assertRaises(ValueError):
            style_xray.classify_shape(0, 1080)

        self.assertAlmostEqual(style_xray.parse_timecode("1:05.5"), 65.5)
        self.assertAlmostEqual(style_xray.parse_timecode("01:02:03"), 3723.0)
        with self.assertRaises(ValueError):
            style_xray.parse_timecode("-1")

        stderr_sample = (
            "[Parsed_showinfo_1] n:0 pts:12 pts_time:0.800000\n"
            "[Parsed_showinfo_1] n:1 pts:36 pts_time:2.400000\n"
        )
        cuts = style_xray.parse_scene_cuts(stderr_sample, duration=4.0, threshold=0.3)
        self.assertEqual(cuts["count"], 2)
        self.assertEqual(cuts["changes"], [0.8, 2.4])
        self.assertEqual(cuts["shots"], [0.8, 1.6, 1.6])
        self.assertEqual(cuts["per_minute"], 30.0)
        with self.assertRaises(ValueError):
            style_xray.parse_scene_cuts(stderr_sample, duration=0.0, threshold=0.3)
        with self.assertRaises(ValueError):
            style_xray.parse_scene_cuts(stderr_sample, duration=4.0, threshold=1.5)

        # Paleta sintética: 80% base escura (#101216), 18% neutro claro (#ECEAE4), 2% acento saturado (#F5D018 -> threshold accent ou main, testar 0.5% accent < 1%)
        dark = bytes([16, 18, 22]) * 800
        light = bytes([236, 234, 228]) * 195
        accent = bytes([245, 208, 24]) * 5  # 0.5%: < 1% (não entra em main), >= 0.2% & saturado (entra em accents)
        pal = style_xray.extract_palette_from_rgb(dark + light + accent)
        self.assertGreaterEqual(len(pal["main"]), 2)
        self.assertEqual(len(pal["accents"]), 1)
        self.assertTrue(pal["accents"][0]["saturated"])

        # Mutação negativa: troca acento saturado por cinza neutro -> não aparece em accents
        neutral_gray = bytes([128, 128, 128]) * 5
        pal_mutated = style_xray.extract_palette_from_rgb(dark + light + neutral_gray)
        self.assertEqual(pal_mutated["accents"], [])

        # Negativos de buffer inválido
        with self.assertRaises(ValueError):
            style_xray.extract_palette_from_rgb(b"")
        with self.assertRaises(ValueError):
            style_xray.extract_palette_from_rgb(b"\x10\x20")

    def test_style_xray_end_to_end_and_idempotency(self) -> None:
        script = REPO_ROOT / "scripts" / "style_xray.py"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ref_mp4 = root / "ref.mp4"
            out_dir = root / "xray_out"
            spec_md = root / "DESIGN_SPEC.md"
            spec_md.write_text("# DESIGN_SPEC — Demo\n\n## Gate 1\n- Teste\n", encoding="utf-8")

            gen = subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=#101216:s=320x180:d=1.2:r=15",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=#EAE6DF:s=320x180:d=1.2:r=15",
                    "-f",
                    "lavfi",
                    "-i",
                    "aevalsrc=0.02*sin(2*PI*220*t)+if(lt(mod(t\\,0.5)\\,0.06)\\,0.75*sin(2*PI*440*t)\\,0):d=2.4:s=48000",
                    "-filter_complex",
                    "[0:v][1:v]concat=n=2:v=1:a=0[v]",
                    "-map",
                    "[v]",
                    "-map",
                    "2:a",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    "-shortest",
                    str(ref_mp4),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            self.assertEqual(gen.returncode, 0, gen.stderr)

            common_args = [
                sys.executable,
                str(script),
                str(ref_mp4),
                "--out-dir",
                str(out_dir),
                "--frames",
                "0.4,1.8",
                "--with-beats",
                "--gpu",
                "cpu",
                "--inject-spec",
                str(spec_md),
            ]
            run1 = subprocess.run(common_args, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
            self.assertEqual(run1.returncode, 0, run1.stderr)
            summary = json.loads(run1.stdout)
            self.assertGreaterEqual(summary["cuts_count"], 1)
            self.assertGreaterEqual(summary["main_colors"], 2)

            cuts_json = json.loads((out_dir / "cuts.json").read_text(encoding="utf-8"))
            self.assertGreaterEqual(cuts_json["count"], 1)
            colors_json = json.loads((out_dir / "colors.json").read_text(encoding="utf-8"))
            self.assertGreaterEqual(len(colors_json["main"]), 2)
            self.assertTrue(list((out_dir / "sheets").glob("*.jpg")))
            self.assertTrue(list((out_dir / "sheets").glob("*.json")))
            self.assertEqual(len(list((out_dir / "frames").glob("*.png"))), 2)
            self.assertTrue((out_dir / "huashu_beat_map.json").is_file())

            card = (out_dir / "style-card.md").read_text(encoding="utf-8")
            self.assertIn("O Que Este Editor NUNCA Faz", card)
            self.assertIn("--u: calc(", card)

            # Idempotência na segunda injeção no DESIGN_SPEC.md
            run2 = subprocess.run(common_args, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
            self.assertEqual(run2.returncode, 0, run2.stderr)
            spec_text = spec_md.read_text(encoding="utf-8")
            self.assertEqual(spec_text.count("<!-- STYLE_XRAY_START -->"), 1)
            self.assertEqual(spec_text.count("<!-- STYLE_XRAY_END -->"), 1)

            # Negativo CLI: arquivo inexistente
            bad = subprocess.run(
                [sys.executable, str(script), str(root / "missing.mp4"), "--out-dir", str(out_dir)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            self.assertNotEqual(bad.returncode, 0)


if __name__ == "__main__":
    unittest.main()
