#!/usr/bin/env python3
"""Testes automatizados (positivos e negativos/mutação) do repositório fluxo-de-edicao."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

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
            # Preserva configuração existente de filmcraft-bridge
            self.assertEqual(servers["filmcraft-bridge"]["command"], "custom-fc")
            self.assertIn("effectcraft-bridge", servers)
            self.assertIn("effectcraft-headless", servers)
            self.assertEqual(servers["effectcraft-bridge"]["args"], ["mcp", "--bridge", "9877"])

            # Idempotência: aplicar novamente não gera mudança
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


class TestRepoAssetsAndLocalEnvironment(unittest.TestCase):
    def test_skills_exist_in_repo_and_global_antigravity_dir(self) -> None:
        global_skills = Path.home() / ".gemini" / "config" / "skills"
        for skill_name in ("fluxo-de-edicao", "motionclone"):
            repo_skill = REPO_ROOT / "skills" / skill_name / "SKILL.md"
            glob_skill = global_skills / skill_name / "SKILL.md"
            self.assertTrue(repo_skill.is_file(), f"Falta {repo_skill}")
            self.assertTrue(glob_skill.is_file(), f"Falta {glob_skill}")
            self.assertEqual(repo_skill.read_text(encoding="utf-8"), glob_skill.read_text(encoding="utf-8"))

        for motlab_skill in ("motlab", "motlab-assets", "motlab-styles"):
            self.assertTrue((global_skills / motlab_skill / "SKILL.md").is_file(), f"Falta {motlab_skill}")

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
