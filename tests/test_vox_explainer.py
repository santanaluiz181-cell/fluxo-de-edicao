#!/usr/bin/env python3
"""Testes cross-platform para o preset Estilo Vox Explainer ('nada de bancada')."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import scaffold_project  # noqa: E402


def _extract_css_z_index(html_text: str, selector: str) -> int:
    pattern = re.compile(rf"{re.escape(selector)}\s*\{{[^}}]*z-index\s*:\s*(\d+)", re.S)
    match = pattern.search(html_text)
    if not match:
        raise AssertionError(f"z-index não encontrado para seletor {selector}")
    return int(match.group(1))


class TestVoxExplainerTemplateAndDocs(unittest.TestCase):
    def test_template_exposes_quadro_depth_order_and_color_cutout(self) -> None:
        tpl_path = REPO_ROOT / "skills" / "editar-video" / "templates" / "vox-explainer.html"
        self.assertTrue(tpl_path.is_file(), f"Falta {tpl_path}")
        html = tpl_path.read_text(encoding="utf-8")

        for token in (
            "window.quadro",
            "window.setConfig",
            "DEFAULT_CONFIG",
            "cameraPath",
            "#0a0b0d",
            "#f25c05",
            "#2a9d8f",
            "#e63946",
            "proof-headline",
            "proof-map",
            "prompt-box",
            "bbox-handle",
        ):
            self.assertIn(token, html.lower() if token.startswith("#") else html)

        # Sem CDNs externos (template 100% autocontido para animar.mjs offline)
        html_no_svg_ns = html.replace("http://www.w3.org/2000/svg", "")
        self.assertNotIn("http://", html_no_svg_ns)
        self.assertNotIn("https://", html_no_svg_ns)

        # Recorte colorido: .subject-img não pode forçar grayscale(1)
        subj_match = re.search(r"\.subject-img\s*\{([^}]*)\}", html, re.S)
        self.assertIsNotNone(subj_match)
        self.assertNotIn("grayscale", subj_match.group(1))

        # Ordem de camadas: palavra gigante ATRÁS da pessoa, prova/props à frente e UI no topo
        z_giant = _extract_css_z_index(html, ".layer-giant")
        z_subject = _extract_css_z_index(html, ".layer-subject")
        z_props = _extract_css_z_index(html, ".layer-props")
        z_ui = _extract_css_z_index(html, ".layer-ui")
        self.assertLess(z_giant, z_subject)
        self.assertLess(z_subject, z_props)
        self.assertLess(z_props, z_ui)

        # Sem Math.random() para manter renderização frame-a-frame determinística
        self.assertNotIn("Math.random", html)

        # Valida sintaxe do JavaScript inline quando Node estiver disponível
        if shutil.which("node"):
            script_match = re.search(r"<script>(.*)</script>", html, re.S)
            self.assertIsNotNone(script_match)
            with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
                tf.write(script_match.group(1))
                js_path = Path(tf.name)
            try:
                proc = subprocess.run(
                    ["node", "--check", str(js_path)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
            finally:
                js_path.unlink(missing_ok=True)

    def test_playbook_and_cross_references_exist(self) -> None:
        guide = REPO_ROOT / "skills" / "fluxo-de-edicao" / "references" / "vox-explainer-style.md"
        self.assertTrue(guide.is_file())
        guide_txt = guide.read_text(encoding="utf-8")
        for expected in ("nada de bancada", "cutout_qa.py", "vox-explainer.html", "#F25C05", "#2A9D8F", "cameraPath"):
            self.assertIn(expected, guide_txt)

        for rel in (
            "README.md",
            "skills/fluxo-de-edicao/SKILL.md",
            "skills/editar-video/SKILL.md",
            "skills/editar-video/render.md",
            "skills/roteiro/SKILL.md",
        ):
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("vox-explainer", text, f"Referência Vox ausente em {rel}")


class TestScaffoldProjectVoxStyle(unittest.TestCase):
    def test_vox_style_scaffold_and_default_compatibility(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ed_res = scaffold_project.scaffold_project("proj_editorial", root=root)
            self.assertEqual(ed_res["style"], "editorial")
            ed_manifest = json.loads(Path(ed_res["manifest"]).read_text(encoding="utf-8"))
            self.assertEqual(ed_manifest["style"], "editorial")
            ed_spec = Path(ed_res["design_spec"]).read_text(encoding="utf-8")
            self.assertIn("Gate 4", ed_spec)

            vox_res = scaffold_project.scaffold_project(
                "proj_vox",
                root=root,
                width=1080,
                height=1920,
                fps=30,
                style="vox",
            )
            self.assertEqual(vox_res["style"], "vox")
            vox_manifest = json.loads(Path(vox_res["manifest"]).read_text(encoding="utf-8"))
            self.assertEqual(vox_manifest["style"], "vox")
            self.assertEqual(vox_manifest["video"]["width"], 1080)
            self.assertEqual(vox_manifest["video"]["height"], 1920)
            vox_spec = Path(vox_res["design_spec"]).read_text(encoding="utf-8")
            for token in ("Estilo Vox", "#0A0B0D", "#F25C05", "#2A9D8F", "vox-explainer.html", "cutout_qa.py"):
                self.assertIn(token, vox_spec)

            cli = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "scripts" / "scaffold_project.py"),
                    "proj_vox_cli",
                    "--root",
                    str(root),
                    "--style",
                    "vox",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(cli.returncode, 0, cli.stderr)
            self.assertEqual(json.loads(cli.stdout)["style"], "vox")

            with self.assertRaises(ValueError):
                scaffold_project.scaffold_project("bad_style", root=root, style="desconhecido")


if __name__ == "__main__":
    unittest.main()
