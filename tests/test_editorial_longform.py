#!/usr/bin/env python3
"""Testes cross-platform (unitários, negativos e end-to-end FFmpeg) para o pacote editorial 16:9/long-form."""

from __future__ import annotations

import json
import math
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))
sys.path.insert(0, str(REPO_ROOT / "skills" / "editar-video" / "scripts"))

import cutout_qa  # noqa: E402
import montar  # noqa: E402
import psd_to_collage  # noqa: E402
import scaffold_project  # noqa: E402


def _write_tone_wav(path: Path, dur_sec: float, freq: float = 220.0, *, sr: int = 48000, channels: int = 1, amp: float = 0.4) -> None:
    import struct

    frames = int(sr * dur_sec)
    buf = bytearray()
    for i in range(frames):
        val = int(max(-1.0, min(1.0, amp * math.sin(2.0 * math.pi * freq * (i / sr)))) * 32767)
        sample = struct.pack("<h", val)
        buf.extend(sample * channels)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(buf)


class TestMontarEditorialHelpers(unittest.TestCase):
    def test_caption_geometry_scales_properly_for_vertical_and_landscape(self) -> None:
        vert = montar.calcular_geometria_legenda(1080, 1920, {})
        land = montar.calcular_geometria_legenda(1920, 1080, {})
        self.assertEqual(vert["tamanho"], 66)
        self.assertEqual(land["tamanho"], 56)
        self.assertLess(land["tamanho"], vert["tamanho"])
        self.assertGreater(land["margem_lateral"], vert["margem_lateral"])

        custom = montar.calcular_geometria_legenda(1920, 1080, {"tamanho": 48, "margem": 90})
        self.assertEqual(custom["tamanho"], 48)
        self.assertEqual(custom["margem"], 90)

    def test_subtitle_suppression_prevents_duplicate_phrases(self) -> None:
        camadas = [
            {"arquivo": "a.mov", "inicio": 1.0, "fim": 2.5, "suprimirLegenda": True},
            {"arquivo": "b.mov", "inicio": 2.2, "fim": 3.0, "suprimirLegenda": True},
            {"arquivo": "c.mov", "inicio": 4.0, "fim": 5.0},
        ]
        janelas = montar.coletar_janelas_ocultas(camadas, {})
        self.assertEqual(janelas, [(1.0, 3.0)])

        janelas_globais = montar.coletar_janelas_ocultas(camadas, {"ocultarComCamadas": True})
        self.assertEqual(janelas_globais, [(1.0, 3.0), (4.0, 5.0)])

        palavras = [
            {"txt": "Antes", "ini": 0.2, "fim": 0.8},
            {"txt": "Durante", "ini": 1.2, "fim": 1.8},
            {"txt": "Depois", "ini": 3.2, "fim": 3.8},
        ]
        visiveis = montar.filtrar_palavras_ocultas(palavras, janelas)
        self.assertEqual([p["txt"] for p in visiveis], ["Antes", "Depois"])

        with tempfile.TemporaryDirectory() as tmp:
            ass_path = Path(tmp) / "legenda.ass"
            montar.legendas(
                ass_path,
                palavras,
                {"fonte": "Arial", "destaque": "#2F8F5B"},
                1920,
                1080,
                4.0,
                janelas_ocultas=janelas,
            )
            txt = ass_path.read_text(encoding="utf-8-sig")
            self.assertIn("Antes", txt)
            self.assertIn("Depois", txt)
            self.assertNotIn("Durante", txt)
            self.assertIn("Style: Fala,Arial,56,", txt)

    def test_sfx_validation_blocks_consecutive_repeats(self) -> None:
        ok = montar.validar_sfx(
            [
                {"arquivo": "sfx/hit.wav", "tempo": 2.0, "ganhoDb": -6, "tag": "hit"},
                {"arquivo": "sfx/papel.wav", "tempo": 0.5, "ganhoDb": -8, "tag": "papel"},
                {"arquivo": "sfx/hit.wav", "tempo": 3.5, "ganhoDb": -6, "tag": "hit", "permitirRepetir": True},
            ],
            dur=4.0,
        )
        self.assertEqual([s["tempo"] for s in ok], [0.5, 2.0, 3.5])

        with self.assertRaises(ValueError):
            montar.validar_sfx(
                [
                    {"arquivo": "sfx/hit.wav", "tempo": 0.5, "ganhoDb": -6},
                    {"arquivo": "SFX/HIT.WAV", "tempo": 1.5, "ganhoDb": -6},
                ],
                dur=4.0,
            )

        with self.assertRaises(ValueError):
            montar.validar_sfx(
                [
                    {"arquivo": "sfx/hit1.wav", "tempo": 0.5, "tag": "boom"},
                    {"arquivo": "sfx/hit2.wav", "tempo": 1.2, "tag": "boom"},
                ],
                dur=4.0,
            )

        with self.assertRaises(ValueError):
            montar.validar_sfx([{"arquivo": "sfx/hit.wav", "tempo": 5.0}], dur=4.0)

    def test_tramos_expression_and_chunk_planning(self) -> None:
        expr = montar.montar_expressao_volume_tramos(
            -18.0,
            [
                {"inicio": 1.0, "fim": 2.0, "modo": "silencio", "fadeSeg": 0.1},
                {"inicio": 2.5, "fim": 3.5, "modo": "tema", "fadeSeg": 0.2},
            ],
            dur=4.0,
        )
        self.assertIn("between(t,1.000,2.000)", expr)
        self.assertIn("0.000100", expr)
        self.assertIn("between(t,2.500,3.500)", expr)

        with self.assertRaises(ValueError):
            montar.montar_expressao_volume_tramos(-18.0, [{"inicio": 2.0, "fim": 1.0}], dur=4.0)

        self.assertEqual(montar.planejar_chunks(4.0, 1.5), [(0.0, 1.5), (1.5, 3.0), (3.0, 4.0)])
        self.assertEqual(montar.planejar_chunks(3.1, 1.5), [(0.0, 1.5), (1.5, 3.1)])
        with self.assertRaises(ValueError):
            montar.planejar_chunks(0.0, 1.5)


class TestCutoutQa(unittest.TestCase):
    def test_grounded_clean_cutout_passes(self) -> None:
        img = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.rectangle([20, 40, 95, 199], fill=(40, 45, 50, 255))
        res = cutout_qa.inspect_cutout_image(img, require_grounded=True)
        self.assertTrue(res["ok"], res["issues"])
        self.assertTrue(res["bottom_grounded"])
        self.assertEqual(res["recommended_layout"], "split-left")

    def test_floating_no_alpha_halo_and_hole_failures(self) -> None:
        # 1. Flutuando acima da base
        floating = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
        ImageDraw.Draw(floating).rectangle([50, 20, 150, 160], fill=(30, 30, 30, 255))
        f_res = cutout_qa.inspect_cutout_image(floating, require_grounded=True)
        self.assertFalse(f_res["ok"])
        self.assertFalse(f_res["bottom_grounded"])

        # 2. Sem canal alfa
        rgb = Image.new("RGB", (100, 100), (20, 20, 20))
        self.assertFalse(cutout_qa.inspect_cutout_image(rgb)["ok"])

        # 3. Halo branco semi-transparente nas bordas
        halo = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
        draw = ImageDraw.Draw(halo)
        draw.rectangle([50, 40, 150, 199], fill=(248, 248, 248, 120))
        draw.rectangle([60, 50, 140, 199], fill=(30, 30, 30, 255))
        h_res = cutout_qa.inspect_cutout_image(halo, require_grounded=True, max_halo_ratio=0.35)
        self.assertFalse(h_res["ok"])
        self.assertGreater(h_res["edge_halo_ratio"], 0.9)

        # 4. Buraco transparente interno na silhueta
        hole = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
        draw = ImageDraw.Draw(hole)
        draw.rectangle([30, 30, 170, 199], fill=(40, 40, 40, 255))
        draw.rectangle([80, 80, 120, 120], fill=(0, 0, 0, 0))
        hole_res = cutout_qa.inspect_cutout_image(hole, require_grounded=True, max_hole_ratio=0.02)
        self.assertFalse(hole_res["ok"])
        self.assertGreater(hole_res["interior_hole_ratio"], 0.02)

    def test_video_alpha_inspection_via_ffmpeg(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src_png = tmp_path / "cut.png"
            img = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
            ImageDraw.Draw(img).rectangle([10, 30, 80, 159], fill=(50, 60, 70, 255))
            img.save(src_png)

            mov_path = tmp_path / "cut.mov"
            subprocess.run(
                [
                    "ffmpeg", "-v", "error", "-y", "-loop", "1", "-t", "0.5",
                    "-i", str(src_png), "-c:v", "qtrle", "-pix_fmt", "argb", str(mov_path),
                ],
                check=True,
            )
            res = cutout_qa.inspect_cutout_path(mov_path, require_grounded=True)
            self.assertTrue(res["ok"], res["issues"])
            self.assertTrue(res["has_alpha"])


class TestMontarEndToEndFFmpeg(unittest.TestCase):
    def _build_fixture(self, proj: Path, dur: float = 4.0) -> None:
        (proj / "fala").mkdir(parents=True)
        (proj / "sfx").mkdir(parents=True)
        (proj / "edicao").mkdir(parents=True)
        (proj / "brutos").mkdir(parents=True)

        _write_tone_wav(proj / "fala/fala-tratada.wav", dur, 220.0, channels=1, amp=0.45)
        _write_tone_wav(proj / "brutos/trilha.wav", dur, 110.0, channels=2, amp=0.25)
        _write_tone_wav(proj / "sfx/papel.wav", 0.25, 880.0, channels=1, amp=0.35)
        _write_tone_wav(proj / "sfx/hit.wav", 0.35, 90.0, channels=1, amp=0.5)

        palavras = [
            {"txt": "Abertura", "ini": 0.1, "fim": 0.9},
            {"txt": "Editorial", "ini": 1.2, "fim": 2.0},
            {"txt": "Fechamento", "ini": 2.9, "fim": 3.8},
        ]
        (proj / "fala/palavras.json").write_text(
            json.dumps({"duracao": dur, "palavras": palavras}, ensure_ascii=False),
            encoding="utf-8",
        )

        card = Image.new("RGBA", (320, 180), (0, 0, 0, 0))
        ImageDraw.Draw(card).rectangle([20, 30, 140, 179], fill=(47, 143, 91, 220))
        card.save(proj / "edicao/card.png")

    def test_single_pass_16x9_ducking_tramos_sfx_and_validar(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp)
            self._build_fixture(proj, dur=4.0)
            plano = {
                "largura": 640,
                "altura": 360,
                "fps": 15,
                "base": None,
                "fundo": "#111214",
                "legenda": {"fonte": "DejaVu Sans", "destaque": "#2F8F5B"},
                "camadas": [
                    {
                        "arquivo": "edicao/card.png",
                        "imagem": True,
                        "inicio": 1.0,
                        "fim": 2.2,
                        "largura": 320,
                        "x": 20,
                        "y": 180,
                        "suprimirLegenda": True,
                    }
                ],
                "musica": {
                    "arquivo": "brutos/trilha.wav",
                    "ganhoDb": -14,
                    "ducking": True,
                    "tramos": [
                        {"inicio": 0.8, "fim": 1.8, "modo": "silencio", "fadeSeg": 0.1},
                        {"inicio": 2.2, "fim": 3.6, "modo": "tema", "fadeSeg": 0.15},
                    ],
                },
                "sfx": [
                    {"arquivo": "sfx/papel.wav", "tempo": 1.0, "ganhoDb": -6, "tag": "papel"},
                    {"arquivo": "sfx/hit.wav", "tempo": 2.2, "ganhoDb": -4, "tag": "hit_grave"},
                ],
            }
            (proj / "edicao/montagem.json").write_text(json.dumps(plano), encoding="utf-8")

            script = REPO_ROOT / "skills" / "editar-video" / "scripts" / "montar.py"
            val = subprocess.run(
                [sys.executable, str(script), str(proj), "--validar"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(val.returncode, 0, val.stderr)
            val_json = json.loads(val.stdout)
            self.assertTrue(val_json["ok"])
            self.assertEqual(val_json["janelas_legenda_suprimidas"], 1)
            self.assertEqual(val_json["modo_render"], "single-pass")

            run = subprocess.run(
                [sys.executable, str(script), str(proj), "--encoder", "cpu"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            out_mp4 = proj / "edicao/final/video-v01.mp4"
            self.assertTrue(out_mp4.is_file())
            probe = json.loads(
                subprocess.check_output(
                    ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(out_mp4)],
                    text=True,
                )
            )
            stream_map = {s["codec_type"]: s for s in probe["streams"]}
            self.assertEqual(set(stream_map.keys()), {"video", "audio"})
            self.assertEqual(stream_map["video"]["pix_fmt"], "yuv420p")
            self.assertEqual(int(stream_map["audio"]["sample_rate"]), 48000)
            self.assertAlmostEqual(float(probe["format"]["duration"]), 4.0, delta=0.25)

    def test_chunked_longform_render_with_loudnorm_and_cross_chunk_overlay(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp)
            self._build_fixture(proj, dur=4.0)
            plano = {
                "largura": 640,
                "altura": 360,
                "fps": 15,
                "base": None,
                "fundo": "#F2EFE9",
                "chunkSegundos": 1.5,
                "normalizar": True,
                "legenda": {"fonte": "DejaVu Sans", "cor": "#141517", "corContorno": "#F2EFE9"},
                "camadas": [
                    {
                        "arquivo": "edicao/card.png",
                        "imagem": True,
                        "inicio": 0.9,
                        "fim": 2.4,
                        "largura": 320,
                        "x": 0,
                        "y": 180,
                    }
                ],
                "musica": {"arquivo": "brutos/trilha.wav", "ganhoDb": -16, "ducking": True},
                "sfx": [{"arquivo": "sfx/papel.wav", "tempo": 0.9, "ganhoDb": -6, "tag": "papel"}],
            }
            (proj / "edicao/montagem.json").write_text(json.dumps(plano), encoding="utf-8")

            script = REPO_ROOT / "skills" / "editar-video" / "scripts" / "montar.py"
            run = subprocess.run(
                [sys.executable, str(script), str(proj), "--encoder", "cpu"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("chunks", run.stdout)
            out_mp4 = proj / "edicao/final/video-v01.mp4"
            probe = json.loads(
                subprocess.check_output(
                    ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(out_mp4)],
                    text=True,
                )
            )
            stream_map = {s["codec_type"]: s for s in probe["streams"]}
            self.assertEqual(set(stream_map.keys()), {"video", "audio"})
            self.assertEqual(int(stream_map["audio"]["sample_rate"]), 48000)
            self.assertAlmostEqual(float(probe["format"]["duration"]), 4.0, delta=0.3)

    def test_scaffold_contains_gate4_and_template_exists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            res = scaffold_project.scaffold_project("doc_longo", root=Path(tmp), width=1920, height=1080, fps=30)
            spec = (Path(res["project_dir"]) / "00_estilo_e_rulebooks/DESIGN_SPEC.md").read_text(encoding="utf-8")
            self.assertIn("Gate 4", spec)
            self.assertIn("cutout_qa.py", spec)
            self.assertIn("Polaridade por Ato", spec)
            tpl = REPO_ROOT / "skills/editar-video/templates/editorial-16x9.html"
            self.assertTrue(tpl.is_file())
            self.assertIn("window.quadro", tpl.read_text(encoding="utf-8"))

    def test_mixed_typography_caption_tags_and_injection_guard(self) -> None:
        palavras = [
            {"txt": "Colagem", "ini": 0.1, "fim": 0.4},
            {"txt": "Digital", "ini": 0.41, "fim": 0.9},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            ass_path = Path(tmp) / "mista.ass"
            montar.legendas(
                ass_path,
                palavras,
                {
                    "fonte": "Arial",
                    "fonteDestaque": "Georgia",
                    "destaque": "#2F8F5B",
                    "destaqueItalico": True,
                },
                1920,
                1080,
                2.0,
            )
            txt = ass_path.read_text(encoding="utf-8-sig")
            self.assertIn(r"\fnGeorgia\i1}Digital{\r}", txt)
            with self.assertRaises(ValueError):
                montar.legendas(
                    ass_path,
                    palavras,
                    {"fonte": "Arial", "fonteDestaque": "Bad{Font}", "destaque": "#2F8F5B"},
                    1920,
                    1080,
                    2.0,
                )


class TestPsdToCollage(unittest.TestCase):
    def test_png_folder_manifest_depth_occlusion_and_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "camadas"
            out = root / "out_25d"
            src.mkdir()

            # 00 background (full frame opaque)
            bg = Image.new("RGBA", (640, 360), (242, 239, 233, 255))
            bg.save(src / "00_bg_papel.png")

            # 01 subject face (middle box)
            face = Image.new("RGBA", (640, 360), (0, 0, 0, 0))
            ImageDraw.Draw(face).rectangle([200, 80, 360, 260], fill=(80, 80, 85, 255))
            face.save(src / "01_rosto_bela.png")

            # 02 foreground leaf overlapping > 15% of subject face
            leaf = Image.new("RGBA", (640, 360), (0, 0, 0, 0))
            ImageDraw.Draw(leaf).rectangle([240, 120, 420, 300], fill=(47, 143, 91, 255))
            leaf.save(src / "02_fg_folha.png")

            manifest = psd_to_collage.build_collage_package(src, out, duration=3.5, occlusion_threshold=0.15)
            self.assertEqual(manifest["layer_count"], 3)
            self.assertEqual(manifest["canvas"], {"width": 640, "height": 360})

            roles = [l["role"] for l in manifest["layers"]]
            depths = [l["depth"] for l in manifest["layers"]]
            self.assertEqual(roles, ["background", "subject", "foreground"])
            self.assertLess(depths[0], depths[1])
            self.assertLess(depths[1], depths[2])

            self.assertEqual(len(manifest["occlusion_warnings"]), 1)
            warn = manifest["occlusion_warnings"][0]
            self.assertEqual(warn["subject"], "01_rosto_bela")
            self.assertEqual(warn["occluded_by"], "02_fg_folha")
            self.assertGreater(warn["overlap_ratio"], 0.15)

            html_path = out / "collage_scene.html"
            self.assertTrue(html_path.is_file())
            html_text = html_path.read_text(encoding="utf-8")
            self.assertIn("window.quadro", html_text)
            self.assertIn("rampPeak", html_text)
            self.assertTrue((out / "layers/01_01_rosto_bela.png").is_file())

    def test_negative_missing_source_and_psd_dependency_guard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(FileNotFoundError):
                psd_to_collage.build_collage_package(root / "nao_existe", root / "out")

            empty_dir = root / "vazia"
            empty_dir.mkdir()
            with self.assertRaises(ValueError):
                psd_to_collage.build_collage_package(empty_dir, root / "out2")

            fake_psd = root / "arte.psd"
            fake_psd.write_bytes(b"8BPS")
            try:
                import psd_tools  # noqa: F401
            except ImportError:
                with self.assertRaises(RuntimeError) as ctx:
                    psd_to_collage.build_collage_package(fake_psd, root / "out3")
                self.assertIn("psd-tools", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
