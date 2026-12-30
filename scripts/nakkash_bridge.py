#!/usr/bin/env python3
"""Ponte opcional para Nakkash (engine Rust de motion graphics via JSON DSL)."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

DEFAULT_INSTALL_ROOT = Path("E:/ferramentas/nakkash")
DEFAULT_CARGO_TARGET = Path("E:/ferramentas/.cache_env/cargo_target")
DEFAULT_CACHE_TMP = Path("E:/ferramentas/.cache_env/tmp")

PRESETS = ("title-card", "lower-third", "vertical-916")
VISUAL_LAYER_KEYS = ("rect", "text", "image", "svg", "path", "group", "video")
SIZE_RE = re.compile(r"^(\d+)x(\d+)$")
RUSTC_VER_RE = re.compile(r"rustc\s+(\d+)\.(\d+)")


def _build_env(cargo_target: Path | None = None) -> dict[str, str]:
    env = os.environ.copy()
    if Path("E:/ferramentas").exists():
        DEFAULT_CACHE_TMP.mkdir(parents=True, exist_ok=True)
        tmp_str = str(DEFAULT_CACHE_TMP)
        env["TEMP"] = tmp_str
        env["TMP"] = tmp_str
        env["TMPDIR"] = tmp_str
    if cargo_target is not None:
        cargo_target.mkdir(parents=True, exist_ok=True)
        env["CARGO_TARGET_DIR"] = str(cargo_target)
    return env


def _write_json_atomic(target: Path, payload: dict[str, Any]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    tmp_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp_path, target)


def _exe_name() -> str:
    return "nakkash.exe" if sys.platform.startswith("win") else "nakkash"


def find_nakkash_binary(install_root: Path = DEFAULT_INSTALL_ROOT) -> Path | None:
    """Procura o binário nakkash no install_root, ~/.cargo/bin ou PATH."""
    exe = _exe_name()
    candidates = [
        install_root / "bin" / exe,
        Path.home() / ".cargo" / "bin" / exe,
    ]
    for path in candidates:
        if path.is_file():
            return path
    which = shutil.which("nakkash")
    return Path(which) if which else None


def _parse_rustc_version() -> tuple[str | None, bool]:
    rustc = shutil.which("rustc")
    if not rustc:
        return None, False
    proc = subprocess.run([rustc, "--version"], capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return None, False
    ver_str = proc.stdout.strip()
    m = RUSTC_VER_RE.search(ver_str)
    if not m:
        return ver_str, False
    major, minor = int(m.group(1)), int(m.group(2))
    return ver_str, (major, minor) >= (1, 92)


def _probe_ffmpeg_encoders() -> dict[str, bool]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return {"ffmpeg": False, "h264_amf": False, "qtrle": False, "prores_ks": False, "libx264": False}
    proc = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True, check=False)
    out = proc.stdout + "\n" + proc.stderr
    return {
        "ffmpeg": True,
        "h264_amf": "h264_amf" in out,
        "qtrle": "qtrle" in out,
        "prores_ks": "prores_ks" in out,
        "libx264": "libx264" in out,
    }


def check_environment(install_root: Path = DEFAULT_INSTALL_ROOT) -> dict[str, Any]:
    """Audita disponibilidade de nakkash, Rust >= 1.92, Cargo e encoders FFmpeg."""
    binary = find_nakkash_binary(install_root)
    rustc_ver, rustc_ok = _parse_rustc_version()
    encoders = _probe_ffmpeg_encoders()
    return {
        "platform": sys.platform,
        "nakkash_bin": str(binary) if binary else None,
        "nakkash_installed": binary is not None,
        "cargo": shutil.which("cargo"),
        "rustc_version": rustc_ver,
        "rustc_ok_1_92": rustc_ok,
        "ffmpeg": encoders,
        "windows_note": (
            "No Windows, use 'render --via-png' para empacotar frames PNG em MP4 (h264_amf/libx264) ou MOV alfa (qtrle/prores_ks) via FFmpeg."
            if sys.platform.startswith("win")
            else None
        ),
    }


def build_preset_scene(
    preset: str,
    *,
    title: str | None = None,
    subtitle: str | None = None,
    accent: str = "#F25C05",
    bg: str = "#0B0D12",
    fps: int = 30,
    dur: str = "4s",
) -> dict[str, Any]:
    """Gera cena JSON válida no schema oficial lefinehq/nakkash v1.2.0."""
    if preset not in PRESETS:
        raise ValueError(f"Preset inválido: {preset!r}. Use {', '.join(PRESETS)}.")
    if isinstance(fps, bool) or not isinstance(fps, int) or fps <= 0:
        raise ValueError(f"fps inválido: {fps!r}")
    if not str(dur).strip():
        raise ValueError("dur não pode ser vazio.")

    if preset == "title-card":
        return {
            "nakkash": 1,
            "size": "1920x1080",
            "fps": fps,
            "dur": dur,
            "bg": bg,
            "layers": [
                {
                    "id": "card",
                    "rect": "1240x600 r40",
                    "fill": "#141923",
                    "at": "center center",
                    "3d": True,
                    "in": "swing-in 18f out-back",
                    "out": "fade 10f ease-in",
                    "mblur": True,
                },
                {
                    "id": "title",
                    "text": title or "Fluxo de Edicao",
                    "font": "Inter Variable 112 800",
                    "fill": "#F5F3EE",
                    "at": "center 490",
                    "span": f"8f-{dur}",
                    "offset": "8f",
                    "in": "slam 12f out-expo",
                    "out": "fade 10f ease-in",
                    "mblur": True,
                },
                {
                    "id": "rule",
                    "rect": "240x8 r4",
                    "fill": accent,
                    "at": "center 590",
                    "span": f"14f-{dur}",
                    "offset": "14f",
                    "in": "pop 10f out-back",
                    "out": "fade 10f ease-in",
                },
                {
                    "id": "subtitle",
                    "text": subtitle or "Motion graphics declarativo em Rust",
                    "font": "Inter Variable 44 500",
                    "fill": "#C9D2DA",
                    "at": "center 670",
                    "span": f"18f-{dur}",
                    "offset": "18f",
                    "in": "fade-up word 24px 10f out-cubic stagger 3f",
                    "out": "fade 10f ease-in",
                },
            ],
        }

    if preset == "lower-third":
        return {
            "nakkash": 1,
            "size": "1920x1080",
            "fps": fps,
            "dur": dur,
            "bg": bg,
            "layers": [
                {
                    "id": "plate",
                    "rect": "780x150 r12",
                    "fill": "#101418",
                    "opacity": 0.92,
                    "anim": {"scale-x": [["0f", 0, "out-expo"], ["14f", 1], ["3.4s", 1, "in-expo"], [dur, 0]]},
                    "anchor": [0, 75],
                    "position": [120, 860],
                    "mblur": True,
                },
                {
                    "id": "accent",
                    "rect": "10x150",
                    "fill": accent,
                    "at": "125 860",
                    "span": f"0s-{dur}",
                    "in": "fade 6f",
                    "out": "fade 6f",
                },
                {
                    "id": "name",
                    "text": title or "Luiz Antonio",
                    "font": "Inter Variable 62 700",
                    "fill": "#FFFFFF",
                    "anchor": [0, 0],
                    "position": [170, 858],
                    "span": f"8f-{dur}",
                    "offset": "8f",
                    "in": "fade-right 40px 12f out-cubic",
                    "out": "fade-left 30px 8f ease-in",
                },
                {
                    "id": "role",
                    "text": subtitle or "Jornalismo & Motion em Codigo",
                    "font": "Inter Variable 32 500",
                    "fill": "#C9D2DA",
                    "anchor": [0, 0],
                    "position": [172, 910],
                    "span": f"12f-{dur}",
                    "offset": "12f",
                    "in": "fade-right 30px 12f out-cubic",
                    "out": "fade-left 30px 8f ease-in",
                },
            ],
        }

    # vertical-916
    return {
        "nakkash": 1,
        "size": "1080x1920",
        "fps": fps,
        "dur": dur,
        "bg": bg,
        "layers": [
            {
                "id": "badge",
                "rect": "320x56 r28",
                "fill": accent,
                "at": "center 680",
                "span": f"0s-{dur}",
                "in": "pop 10f out-back",
                "out": "fade 8f ease-in",
            },
            {
                "id": "headline",
                "text": title or "Pausa Rapida",
                "font": "Inter Variable 96 800",
                "fill": "#F5F3EE",
                "at": "center 880",
                "span": f"6f-{dur}",
                "offset": "6f",
                "in": "slam 12f out-expo",
                "out": "fade 10f ease-in",
                "mblur": True,
            },
            {
                "id": "subline",
                "text": subtitle or "Cenas declarativas em 9:16",
                "font": "Inter Variable 42 500",
                "fill": "#C9D2DA",
                "at": "center 1020",
                "span": f"14f-{dur}",
                "offset": "14f",
                "in": "fade-up word 20px 10f out-cubic stagger 3f",
                "out": "fade 10f ease-in",
            },
        ],
    }


def validate_scene_dict(data: dict[str, Any]) -> list[str]:
    """Valida contrato estrutural básico de uma cena Nakkash JSON (retorna lista de erros)."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["Raiz da cena deve ser um objeto JSON."]

    if data.get("nakkash") != 1 or isinstance(data.get("nakkash"), bool):
        errors.append("Campo 'nakkash' deve ser exatamente o inteiro 1.")

    size = data.get("size")
    if not isinstance(size, str):
        errors.append("Campo 'size' deve ser string no formato 'WxH'.")
    else:
        m = SIZE_RE.match(size.strip())
        if not m or int(m.group(1)) <= 0 or int(m.group(2)) <= 0:
            errors.append(f"Campo 'size' inválido: {size!r} (esperado WxH positivo).")

    fps = data.get("fps")
    if isinstance(fps, bool) or not isinstance(fps, int) or fps <= 0:
        errors.append(f"Campo 'fps' inválido: {fps!r} (esperado inteiro > 0).")

    dur = data.get("dur")
    if not isinstance(dur, str) or not dur.strip():
        errors.append(f"Campo 'dur' inválido: {dur!r} (esperado string não vazia, ex: '4s').")

    layers = data.get("layers")
    if not isinstance(layers, list) or not layers:
        errors.append("Campo 'layers' deve ser uma lista não vazia.")
        return errors

    seen_ids: set[str] = set()
    for i, layer in enumerate(layers):
        if not isinstance(layer, dict):
            errors.append(f"layers[{i}] deve ser um objeto JSON.")
            continue
        lid = layer.get("id")
        if not isinstance(lid, str) or not lid.strip():
            errors.append(f"layers[{i}].id ausente ou vazio.")
        elif lid in seen_ids:
            errors.append(f"ID de camada duplicado: {lid!r}.")
        else:
            seen_ids.add(lid)
        if not any(k in layer for k in VISUAL_LAYER_KEYS):
            errors.append(
                f"layers[{i}] ({lid!r}) não contém propriedade visual ({'/'.join(VISUAL_LAYER_KEYS)})."
            )
    return errors


def _natural_sort_key(path: Path) -> list[Any]:
    return [int(tok) if tok.isdigit() else tok.lower() for tok in re.split(r"(\d+)", path.name)]


def pack_png_sequence_ffmpeg(
    frames_dir: Path,
    output_path: Path,
    *,
    fps: int = 30,
    alpha: bool = False,
    audio_path: Path | None = None,
    encoder: str = "auto",
) -> Path:
    """Empacota sequência PNG em MOV alfa (qtrle/prores_ks) ou MP4 (h264_amf/libx264) via FFmpeg."""
    if not frames_dir.is_dir():
        raise FileNotFoundError(f"Diretório de frames PNG não encontrado: {frames_dir}")
    pngs = sorted(frames_dir.glob("*.png"), key=_natural_sort_key)
    if not pngs:
        raise ValueError(f"Nenhum frame .png encontrado em: {frames_dir}")
    if isinstance(fps, bool) or not isinstance(fps, int) or fps <= 0:
        raise ValueError(f"fps inválido: {fps!r}")
    if audio_path is not None and not audio_path.is_file():
        raise FileNotFoundError(f"Áudio não encontrado: {audio_path}")

    env = _build_env()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    encoders = _probe_ffmpeg_encoders()
    if not encoders["ffmpeg"]:
        raise RuntimeError("FFmpeg não encontrado no PATH.")

    list_file = frames_dir / ".ffmpeg_concat_list.txt"
    frame_dur = 1.0 / float(fps)
    lines: list[str] = []
    for png in pngs:
        posix = str(png.resolve()).replace("\\", "/").replace("'", "'\\''")
        lines.append(f"file '{posix}'")
        lines.append(f"duration {frame_dur:.6f}")
    # Repete o último frame para o demuxer concat preservar a duração final exata
    last_posix = str(pngs[-1].resolve()).replace("\\", "/").replace("'", "'\\''")
    lines.append(f"file '{last_posix}'")
    list_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    try:
        cmd = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(list_file),
        ]
        if audio_path is not None:
            cmd.extend(["-i", str(audio_path)])

        suffix = output_path.suffix.lower()
        if alpha or suffix == ".mov":
            chosen = encoder if encoder != "auto" else ("qtrle" if encoders["qtrle"] else "prores_ks")
            if chosen == "prores_ks":
                cmd.extend(["-r", str(fps), "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le"])
            else:
                cmd.extend(["-r", str(fps), "-c:v", "qtrle", "-pix_fmt", "argb"])
        else:
            chosen = encoder if encoder != "auto" else ("h264_amf" if encoders["h264_amf"] else "libx264")
            cmd.extend(["-r", str(fps), "-c:v", chosen, "-pix_fmt", "yuv420p"])
            if chosen == "h264_amf":
                cmd.extend(["-quality", "balanced"])
            else:
                cmd.extend(["-preset", "veryfast", "-crf", "20"])

        if audio_path is not None:
            cmd.extend(["-c:a", "aac", "-ar", "48000", "-shortest"])
        else:
            cmd.append("-an")

        cmd.append(str(output_path))
        proc = subprocess.run(cmd, capture_output=True, text=True, env=env, check=False)
        if proc.returncode != 0 and encoder == "auto" and not alpha and suffix != ".mov" and "h264_amf" in cmd:
            # Fallback para libx264 apenas se encoder hardware AMF recusar a resolução/sessão
            fallback_cmd = [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(list_file),
            ]
            if audio_path is not None:
                fallback_cmd.extend(["-i", str(audio_path)])
            fallback_cmd.extend(["-r", str(fps), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", "20"])
            if audio_path is not None:
                fallback_cmd.extend(["-c:a", "aac", "-ar", "48000", "-shortest"])
            else:
                fallback_cmd.append("-an")
            fallback_cmd.append(str(output_path))
            proc = subprocess.run(fallback_cmd, capture_output=True, text=True, env=env, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg falhou ao empacotar frames PNG: {proc.stderr.strip()}")
    finally:
        list_file.unlink(missing_ok=True)

    return output_path


def _load_scene_file(scene_path: Path) -> dict[str, Any]:
    if not scene_path.is_file():
        raise FileNotFoundError(f"Cena não encontrada: {scene_path}")
    data = json.loads(scene_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Cena inválida (raiz não é objeto JSON): {scene_path}")
    return data


def cmd_check(args: argparse.Namespace) -> int:
    data = _load_scene_file(args.scene)
    errors = validate_scene_dict(data)
    binary = find_nakkash_binary(args.root)

    cli_result: dict[str, Any] | None = None
    if binary is not None:
        proc = subprocess.run([str(binary), "check", str(args.scene)], capture_output=True, text=True, env=_build_env(), check=False)
        cli_result = {"returncode": proc.returncode, "stdout": proc.stdout.strip(), "stderr": proc.stderr.strip()}
        if proc.returncode != 0:
            errors.append(f"nakkash check falhou (rc={proc.returncode}): {proc.stdout.strip() or proc.stderr.strip()}")
    elif args.require_binary:
        raise FileNotFoundError("Binário nakkash não encontrado. Rode 'nakkash_bridge.py install --apply'.")

    payload = {
        "scene": str(args.scene),
        "schema_ok": len(errors) == 0,
        "errors": errors,
        "nakkash_bin": str(binary) if binary else None,
        "nakkash_check": cli_result,
    }
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0 if not errors else 2


def cmd_render(args: argparse.Namespace) -> int:
    data = _load_scene_file(args.scene)
    if not args.skip_check:
        errors = validate_scene_dict(data)
        if errors:
            raise ValueError("Validação falhou: " + "; ".join(errors))

    binary = find_nakkash_binary(args.root)
    if binary is None:
        raise FileNotFoundError("Binário nakkash não encontrado. Rode 'nakkash_bridge.py install --apply'.")

    fps = int(data["fps"])
    env = _build_env()
    out_path: Path = args.out
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if args.via_png or args.alpha or sys.platform.startswith("win"):
        with tempfile.TemporaryDirectory(prefix="nakkash_png_") as tmp_dir:
            frames_dir = Path(tmp_dir) / "frames"
            frames_dir.mkdir(parents=True, exist_ok=True)
            proc = subprocess.run(
                [str(binary), "render", str(args.scene), "--out", str(frames_dir)],
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"nakkash render falhou: {proc.stderr.strip() or proc.stdout.strip()}")
            pack_png_sequence_ffmpeg(
                frames_dir,
                out_path,
                fps=fps,
                alpha=args.alpha,
                audio_path=args.audio,
            )
    else:
        proc = subprocess.run(
            [str(binary), "render", str(args.scene), "--out", str(out_path)],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"nakkash render falhou: {proc.stderr.strip() or proc.stdout.strip()}")

    result: dict[str, Any] = {
        "ok": True,
        "output": str(out_path.resolve()),
        "via_png": bool(args.via_png or args.alpha or sys.platform.startswith("win")),
        "alpha": bool(args.alpha),
    }

    if args.inspect:
        inspector_script = Path(__file__).resolve().parent / "frame_inspector.py"
        review_dir = out_path.parent / f"{out_path.stem}_review"
        ins = subprocess.run(
            [sys.executable, str(inspector_script), str(out_path), "--out-dir", str(review_dir), "--frames", "12"],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        result["inspect_rc"] = ins.returncode
        result["review_dir"] = str(review_dir.resolve())

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def cmd_install(args: argparse.Namespace) -> int:
    env_info = check_environment(args.root)
    cmd = [
        "cargo",
        "install",
        "--locked",
        "nakkash",
        "--root",
        str(args.root),
    ]
    plan = {
        "mode": "apply" if args.apply else "dry-run",
        "install_root": str(args.root),
        "cargo_target_dir": str(args.cargo_target),
        "command": cmd,
        "environment": env_info,
    }
    if not args.apply:
        print(json.dumps(plan, indent=2, ensure_ascii=False))
        return 0

    if not env_info["cargo"] or not env_info["rustc_ok_1_92"]:
        raise RuntimeError(f"Rust >= 1.92 e Cargo são obrigatórios (detectado: {env_info['rustc_version']!r}).")

    args.root.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        cmd,
        env=_build_env(cargo_target=args.cargo_target),
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"cargo install nakkash falhou (exit={proc.returncode}).")

    binary = find_nakkash_binary(args.root)
    if args.with_skills_dir and binary is not None:
        args.with_skills_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [str(binary), "skill", "install", "--to", "project"],
            cwd=str(args.with_skills_dir),
            env=_build_env(),
            check=False,
        )
    print(json.dumps({"ok": True, "nakkash_bin": str(binary) if binary else None}, indent=2, ensure_ascii=False))
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Bridge opcional para Nakkash (Rust JSON motion engine).")
    parser.add_argument("--root", type=Path, default=DEFAULT_INSTALL_ROOT, help="Diretório de instalação do nakkash.")
    sub = parser.add_subparsers(dest="command", required=True)

    root_parent = argparse.ArgumentParser(add_help=False)
    root_parent.add_argument("--root", type=Path, default=argparse.SUPPRESS, help="Diretório de instalação do nakkash.")

    sub.add_parser("check-env", parents=[root_parent], help="Verifica nakkash, Rust >= 1.92, Cargo e encoders FFmpeg.")

    p_init = sub.add_parser("init", help="Cria cena JSON a partir de um preset.")
    p_init.add_argument("preset", choices=PRESETS)
    p_init.add_argument("--out", type=Path, required=True)
    p_init.add_argument("--title", default=None)
    p_init.add_argument("--subtitle", default=None)
    p_init.add_argument("--accent", default="#F25C05")
    p_init.add_argument("--bg", default="#0B0D12")
    p_init.add_argument("--fps", type=int, default=30)
    p_init.add_argument("--dur", default="4s")

    p_check = sub.add_parser("check", parents=[root_parent], help="Valida schema JSON e roda 'nakkash check' se instalado.")
    p_check.add_argument("scene", type=Path)
    p_check.add_argument("--require-binary", action="store_true")

    p_render = sub.add_parser("render", parents=[root_parent], help="Renderiza cena Nakkash (via PNG+FFmpeg no Windows).")
    p_render.add_argument("scene", type=Path)
    p_render.add_argument("--out", type=Path, required=True)
    p_render.add_argument("--via-png", action="store_true")
    p_render.add_argument("--alpha", action="store_true")
    p_render.add_argument("--audio", type=Path, default=None)
    p_render.add_argument("--inspect", action="store_true")
    p_render.add_argument("--skip-check", action="store_true")

    p_inst = sub.add_parser("install", parents=[root_parent], help="Planeja ou executa 'cargo install --locked nakkash'.")
    mode = p_inst.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    p_inst.add_argument("--cargo-target", type=Path, default=DEFAULT_CARGO_TARGET)
    p_inst.add_argument("--with-skills-dir", type=Path, default=None)

    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command == "check-env":
        print(json.dumps(check_environment(args.root), indent=2, ensure_ascii=False))
        return 0
    if args.command == "init":
        scene = build_preset_scene(
            args.preset,
            title=args.title,
            subtitle=args.subtitle,
            accent=args.accent,
            bg=args.bg,
            fps=args.fps,
            dur=args.dur,
        )
        _write_json_atomic(args.out, scene)
        print(json.dumps({"ok": True, "preset": args.preset, "scene": str(args.out)}, indent=2, ensure_ascii=False))
        return 0
    if args.command == "check":
        return cmd_check(args)
    if args.command == "render":
        return cmd_render(args)
    if args.command == "install":
        return cmd_install(args)
    raise ValueError(f"Comando desconhecido: {args.command}")


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
