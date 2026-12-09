#!/usr/bin/env python3
"""Raio-X quantitativo de estilo de edição de vídeo (cuts, colors, contact sheets, frames e beats).

Partes quantitativas (heurística de binning RGB, grade de contact sheets e estrutura de style card)
adaptadas sob licença MIT de Jason Cooperson (`jasonc00person/claude-copy-style`), removendo
limites artificiais de duração/renders, upsells, wrappers npx/CDN e gravações no drive C:.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

try:
    from beat_sync_bridge import detect_wav_beats  # type: ignore[import-not-found]
except Exception:  # noqa: BLE001
    detect_wav_beats = None  # type: ignore[assignment]

SCHEMA_VERSION = "fluxo-de-edicao/style-xray/v1"
STYLE_XRAY_START = "<!-- STYLE_XRAY_START -->"
STYLE_XRAY_END = "<!-- STYLE_XRAY_END -->"
VALID_GPU_MODES = ("auto", "d3d11va", "cpu")
PTS_TIME_RE = re.compile(r"pts_time:([\d.]+)")
STYLE_BLOCK_RE = re.compile(
    re.escape(STYLE_XRAY_START) + r".*?" + re.escape(STYLE_XRAY_END),
    re.DOTALL,
)
DEFAULT_CACHE_TMP = Path("E:/ferramentas/.cache_env/tmp")


def _build_subprocess_env() -> dict[str, str]:
    """Constrói ambiente isolado com TEMP/TMP em E:/ferramentas/.cache_env/tmp quando disponível."""
    env = os.environ.copy()
    if Path("E:/ferramentas").exists():
        DEFAULT_CACHE_TMP.mkdir(parents=True, exist_ok=True)
        tmp_str = str(DEFAULT_CACHE_TMP)
        env["TEMP"] = tmp_str
        env["TMP"] = tmp_str
        env["TMPDIR"] = tmp_str
    return env


def classify_shape(width: int, height: int) -> str:
    """Classifica proporção do vídeo em 'square', 'landscape' ou 'vertical'."""
    if (
        isinstance(width, bool)
        or isinstance(height, bool)
        or not isinstance(width, int)
        or not isinstance(height, int)
        or width <= 0
        or height <= 0
    ):
        raise ValueError(f"Dimensões inválidas: width={width!r}, height={height!r}. Devem ser inteiros > 0.")
    if abs(width - height) / max(width, height) < 0.08:
        return "square"
    return "landscape" if width > height else "vertical"


def sheet_grid_for_shape(shape: str) -> tuple[int, int, int, int]:
    """Retorna (tile_w, tile_h, cols, rows) para contact sheets conforme orientação."""
    grids = {
        "vertical": (216, 384, 8, 4),
        "square": (288, 288, 6, 5),
        "landscape": (384, 216, 6, 5),
    }
    if shape not in grids:
        raise ValueError(f"Shape inválido: {shape!r}. Esperado vertical, square ou landscape.")
    return grids[shape]


def parse_timecode(value: str | float | int) -> float:
    """Converte segundos ('12.5', 12.5), 'MM:SS' ou 'HH:MM:SS' em segundos float >= 0."""
    if isinstance(value, bool):
        raise ValueError(f"Timecode booleano inválido: {value!r}")
    if isinstance(value, (int, float)):
        num = float(value)
        if not math.isfinite(num) or num < 0:
            raise ValueError(f"Timecode negativo ou não finito: {value!r}")
        return num
    if not isinstance(value, str):
        raise ValueError(f"Tipo inválido para timecode: {type(value).__name__}")

    raw = value.strip()
    if not raw:
        raise ValueError("Timecode vazio.")

    if ":" not in raw:
        try:
            num = float(raw)
        except ValueError as exc:
            raise ValueError(f"Timecode inválido: {value!r}") from exc
        if not math.isfinite(num) or num < 0:
            raise ValueError(f"Timecode negativo ou não finito: {value!r}")
        return num

    parts = raw.split(":")
    if len(parts) not in (2, 3):
        raise ValueError(f"Formato de timecode inválido: {value!r}")
    try:
        nums = [float(p) for p in parts]
    except ValueError as exc:
        raise ValueError(f"Timecode inválido: {value!r}") from exc
    if any((not math.isfinite(n) or n < 0) for n in nums):
        raise ValueError(f"Timecode negativo ou não finito: {value!r}")

    if len(nums) == 2:
        return nums[0] * 60.0 + nums[1]
    return nums[0] * 3600.0 + nums[1] * 60.0 + nums[2]


def parse_scene_cuts(stderr_text: str, duration: float, threshold: float) -> dict[str, Any]:
    """Extrai métricas quantitativas de cortes a partir do stderr do filtro showinfo."""
    if isinstance(duration, bool) or not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration <= 0:
        raise ValueError(f"Duração inválida para cortes: {duration!r}. Deve ser > 0.")
    if (
        isinstance(threshold, bool)
        or not isinstance(threshold, (int, float))
        or not math.isfinite(threshold)
        or not (0.0 < float(threshold) <= 1.0)
    ):
        raise ValueError(f"Threshold inválido: {threshold!r}. Deve estar em (0, 1].")

    dur = float(duration)
    raw_times: list[float] = []
    for match in PTS_TIME_RE.finditer(stderr_text or ""):
        t_val = round(float(match.group(1)), 2)
        if 0.0 < t_val < dur:
            raw_times.append(t_val)

    changes = sorted(set(raw_times))
    edges = [0.0, *changes, round(dur, 3)]
    shots = [round(edges[i + 1] - edges[i], 2) for i in range(len(edges) - 1)]
    avg_shot = dur / len(shots)

    return {
        "threshold": float(threshold),
        "duration_sec": round(dur, 3),
        "changes": changes,
        "count": len(changes),
        "per_minute": round(len(changes) / dur * 60.0, 1),
        "average_shot": round(avg_shot, 2),
        "shortest": min(shots),
        "longest": max(shots),
        "shots": shots,
    }


def _rgb_hsv_saturation_value(rgb: list[float]) -> tuple[float, float]:
    mx = max(rgb)
    mn = min(rgb)
    sat = (mx - mn) / mx if mx > 0 else 0.0
    val = mx / 255.0
    return sat, val


def _is_saturated(rgb: list[float]) -> bool:
    sat, val = _rgb_hsv_saturation_value(rgb)
    return sat > 0.45 and val > 0.35


def _rgb_to_hex(rgb: list[float]) -> str:
    r, g, b = (min(255, max(0, round(c))) for c in rgb)
    return f"#{r:02X}{g:02X}{b:02X}"


def extract_palette_from_rgb(
    rgb_bytes: bytes,
    max_main: int = 8,
    max_accents: int = 4,
    merge_dist: float = 38.0,
) -> dict[str, Any]:
    """Agrupa pixels RGB24 por quantização 4-bit + distância Euclidiana separando main e accents."""
    if not isinstance(rgb_bytes, (bytes, bytearray)) or len(rgb_bytes) == 0:
        raise ValueError("Buffer RGB vazio.")
    if len(rgb_bytes) % 3 != 0:
        raise ValueError(f"Buffer RGB inválido: tamanho {len(rgb_bytes)} não é múltiplo de 3.")
    if max_main < 1 or max_accents < 0 or merge_dist < 0:
        raise ValueError("Parâmetros max_main/max_accents/merge_dist inválidos.")

    total = len(rgb_bytes) // 3
    bins: dict[int, list[int]] = {}
    for idx in range(0, len(rgb_bytes), 3):
        r = rgb_bytes[idx]
        g = rgb_bytes[idx + 1]
        b = rgb_bytes[idx + 2]
        key = ((r >> 4) << 8) | ((g >> 4) << 4) | (b >> 4)
        bucket = bins.get(key)
        if bucket is None:
            bins[key] = [1, r, g, b]
        else:
            bucket[0] += 1
            bucket[1] += r
            bucket[2] += g
            bucket[3] += b

    raw_clusters = sorted(
        (
            {"n": n, "c": [sr / n, sg / n, sb / n]}
            for n, sr, sg, sb in bins.values()
        ),
        key=lambda item: item["n"],
        reverse=True,
    )

    merged: list[dict[str, Any]] = []
    for entry in raw_clusters:
        ec = entry["c"]
        en = entry["n"]
        target = None
        for candidate in merged:
            if math.dist(candidate["c"], ec) < merge_dist:
                target = candidate
                break
        if target is not None:
            new_n = target["n"] + en
            tc = target["c"]
            target["c"] = [
                (tc[0] * target["n"] + ec[0] * en) / new_n,
                (tc[1] * target["n"] + ec[1] * en) / new_n,
                (tc[2] * target["n"] + ec[2] * en) / new_n,
            ]
            target["n"] = new_n
        else:
            merged.append({"n": en, "c": list(ec)})

    merged.sort(key=lambda item: item["n"], reverse=True)

    main_clusters = [m for m in merged if (m["n"] / total) >= 0.01][:max_main]
    main_ids = {id(m) for m in main_clusters}

    accent_clusters = [
        m
        for m in merged
        if id(m) not in main_ids
        and (m["n"] / total) >= 0.002
        and _is_saturated(m["c"])
    ][:max_accents]

    def _serialize(cluster: dict[str, Any]) -> dict[str, Any]:
        return {
            "hex": _rgb_to_hex(cluster["c"]),
            "share": round(cluster["n"] / total * 100.0, 1),
            "saturated": bool(_is_saturated(cluster["c"])),
        }

    return {
        "main": [_serialize(m) for m in main_clusters],
        "accents": [_serialize(a) for a in accent_clusters],
    }


def _parse_fps_fraction(raw: str | None) -> float:
    if not raw or raw == "0/0":
        return 30.0
    if "/" in raw:
        num_s, den_s = raw.split("/", 1)
        den = float(den_s)
        if den <= 0:
            return 30.0
        val = float(num_s) / den
        return val if val > 0 else 30.0
    val = float(raw)
    return val if val > 0 else 30.0


def _extract_rotation(video_stream: dict[str, Any]) -> int:
    tags = video_stream.get("tags") or {}
    if "rotate" in tags:
        try:
            return int(round(float(tags["rotate"])))
        except (TypeError, ValueError):
            pass
    for sd in video_stream.get("side_data_list") or []:
        if isinstance(sd, dict) and "rotation" in sd:
            try:
                return int(round(float(sd["rotation"])))
            except (TypeError, ValueError):
                pass
    return 0


def probe_video(video_path: Path) -> dict[str, Any]:
    """Inspeciona dimensões, rotação, fps, duração e áudio via ffprobe."""
    if not video_path.is_file():
        raise FileNotFoundError(f"Vídeo não encontrado: {video_path}")

    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(video_path),
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=_build_subprocess_env(),
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe falhou para {video_path}: {proc.stderr.strip()}")

    data = json.loads(proc.stdout or "{}")
    streams = data.get("streams") or []
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if v_stream is None:
        raise ValueError(f"Nenhum stream de vídeo encontrado em {video_path}")

    width = int(v_stream.get("width") or 0)
    height = int(v_stream.get("height") or 0)
    rotation = _extract_rotation(v_stream)
    if abs(rotation) % 180 == 90:
        width, height = height, width

    fps = _parse_fps_fraction(v_stream.get("avg_frame_rate") or v_stream.get("r_frame_rate"))
    dur_raw = v_stream.get("duration") or (data.get("format") or {}).get("duration") or 0.0
    duration = float(dur_raw)
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    shape = classify_shape(width, height)

    return {
        "source": str(video_path.resolve()),
        "width": width,
        "height": height,
        "fps": round(fps, 3),
        "duration": round(duration, 3),
        "shape": shape,
        "has_audio": has_audio,
    }


def run_ffmpeg_with_gpu(
    input_args: list[str],
    tail_args: list[str],
    gpu: str = "auto",
    binary_stdout: bool = False,
) -> tuple[subprocess.CompletedProcess[Any], str]:
    """Executa FFmpeg tentando decode GPU d3d11va antes de -i com fallback seguro para CPU."""
    if gpu not in VALID_GPU_MODES:
        raise ValueError(f"Modo GPU inválido: {gpu!r}. Use {VALID_GPU_MODES}.")

    env = _build_subprocess_env()
    run_kwargs: dict[str, Any] = {
        "capture_output": True,
        "env": env,
        "check": False,
    }
    if not binary_stdout:
        run_kwargs.update({"text": True, "encoding": "utf-8", "errors": "replace"})

    if gpu in ("auto", "d3d11va"):
        gpu_cmd = ["ffmpeg", "-hwaccel", "d3d11va", *input_args, *tail_args]
        proc = subprocess.run(gpu_cmd, **run_kwargs)
        if proc.returncode == 0 or gpu == "d3d11va":
            return proc, "d3d11va"

    cpu_cmd = ["ffmpeg", *input_args, *tail_args]
    proc = subprocess.run(cpu_cmd, **run_kwargs)
    return proc, "cpu"


def _stderr_text(proc: subprocess.CompletedProcess[Any]) -> str:
    err = proc.stderr
    if isinstance(err, bytes):
        return err.decode("utf-8", errors="replace")
    return str(err or "")


def run_cuts(
    video_path: Path,
    out_dir: Path,
    start: float,
    duration: float,
    threshold: float,
    gpu: str = "auto",
) -> tuple[dict[str, Any], str]:
    """Detecta cortes e mudanças fortes de plano gravando out_dir/cuts.json."""
    input_args = ["-hide_banner", "-ss", str(start), "-i", str(video_path), "-t", str(duration)]
    tail_args = ["-vf", f"select='gt(scene,{threshold})',showinfo", "-an", "-f", "null", "-"]
    proc, hw_used = run_ffmpeg_with_gpu(input_args, tail_args, gpu=gpu, binary_stdout=False)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg cuts falhou ({hw_used}): {_stderr_text(proc)[-800:]}")

    cuts_data = parse_scene_cuts(_stderr_text(proc), duration=duration, threshold=threshold)
    cuts_data["from_sec"] = round(start, 3)
    cuts_data["hwaccel_used"] = hw_used
    (out_dir / "cuts.json").write_text(json.dumps(cuts_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return cuts_data, hw_used


def run_colors(
    video_path: Path,
    out_dir: Path,
    start: float,
    duration: float,
    shape: str,
    gpu: str = "auto",
) -> tuple[dict[str, Any], str]:
    """Amostra pixels rgb24 a 2fps e extrai paleta main vs accents para out_dir/colors.json."""
    if shape == "vertical":
        w, h = 54, 96
    elif shape == "square":
        w, h = 96, 96
    else:
        w, h = 96, 54

    input_args = ["-v", "error", "-ss", str(start), "-i", str(video_path), "-t", str(duration)]
    tail_args = ["-an", "-vf", f"fps=2,scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    proc, hw_used = run_ffmpeg_with_gpu(input_args, tail_args, gpu=gpu, binary_stdout=True)
    if proc.returncode != 0 or not proc.stdout:
        raise RuntimeError(f"FFmpeg colors falhou ({hw_used}): {_stderr_text(proc)[-800:]}")

    palette = extract_palette_from_rgb(proc.stdout)
    payload = {
        "from_sec": round(start, 3),
        "to_sec": round(start + duration, 3),
        "hwaccel_used": hw_used,
        **palette,
    }
    (out_dir / "colors.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return payload, hw_used


def run_sheet(
    video_path: Path,
    out_dir: Path,
    start: float,
    duration: float,
    shape: str,
    fps: float | None = None,
    gpu: str = "auto",
    label_prefix: str = "",
) -> tuple[dict[str, Any], str]:
    """Gera contact sheet JPG multi-fps + JSON de timestamps exatos por célula."""
    if duration <= 0:
        raise ValueError(f"Duração inválida para sheet: {duration!r}")
    fps_val = float(fps) if fps is not None else (1.0 if duration > 20.0 else 2.0 if duration > 6.0 else 6.0)
    if not (0.2 <= fps_val <= 30.0):
        raise ValueError(f"sheet fps inválido ({fps_val}). Esperado entre 0.2 e 30.0.")

    tw, th, cols, rows = sheet_grid_for_shape(shape)
    total_tiles = max(1, int(math.floor(duration * fps_val + 1e-6)))
    per_page = cols * rows
    pages_count = math.ceil(total_tiles / per_page)

    sheets_dir = out_dir / "sheets"
    sheets_dir.mkdir(parents=True, exist_ok=True)
    end_s = start + duration
    label = f"{label_prefix}{start:.1f}-{end_s:.1f}s@{fps_val:g}fps"

    for old in sheets_dir.glob(f"{label}-*.jpg"):
        old.unlink()

    vf = (
        f"fps={fps_val}:start_time=0,"
        f"scale={tw}:{th}:force_original_aspect_ratio=decrease,"
        f"pad={tw}:{th}:(ow-iw)/2:(oh-ih)/2:color=black,"
        f"tile={cols}x{rows}:padding=6:margin=6:color=white"
    )
    pattern = str(sheets_dir / f"{label}-%02d.jpg")
    input_args = ["-v", "error", "-y", "-ss", str(start), "-i", str(video_path), "-t", str(duration)]
    tail_args = ["-an", "-vf", vf, "-frames:v", str(pages_count), "-q:v", "3", pattern]
    proc, hw_used = run_ffmpeg_with_gpu(input_args, tail_args, gpu=gpu, binary_stdout=False)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg sheet falhou ({hw_used}): {_stderr_text(proc)[-800:]}")

    made = sorted(sheets_dir.glob(f"{label}-*.jpg"))
    pages_meta: list[dict[str, Any]] = []
    for p_idx, img_path in enumerate(made):
        count_on_page = min(per_page, max(0, total_tiles - p_idx * per_page))
        tiles = [round(start + (p_idx * per_page + i) / fps_val, 3) for i in range(count_on_page)]
        pages_meta.append({"sheet": str(img_path), "tiles": tiles})

    manifest = {
        "label": label,
        "fps": fps_val,
        "cols": cols,
        "rows": rows,
        "hwaccel_used": hw_used,
        "pages": pages_meta,
    }
    (sheets_dir / f"{label}.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return manifest, hw_used


def run_frames(
    video_path: Path,
    out_dir: Path,
    info: dict[str, Any],
    timestamps: list[float],
    gpu: str = "auto",
) -> list[str]:
    """Extrai PNGs full-resolution (limitados a 1920px no maior lado) em frames/at-<t>.png."""
    frames_dir = out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    w = int(info["width"])
    h = int(info["height"])
    longest = max(w, h)
    scale = 1920.0 / longest if longest > 1920 else 1.0
    out_w = max(2, int(round(w * scale / 2.0) * 2))
    out_h = max(2, int(round(h * scale / 2.0) * 2))

    written: list[str] = []
    dur = float(info["duration"])
    for ts in timestamps:
        if ts < 0 or ts > dur:
            continue
        out_file = frames_dir / f"at-{ts:.2f}s.png"
        input_args = ["-v", "error", "-y", "-ss", str(ts), "-i", str(video_path)]
        tail_args = ["-an", "-frames:v", "1", "-vf", f"scale={out_w}:{out_h}:flags=lanczos", str(out_file)]
        proc, _ = run_ffmpeg_with_gpu(input_args, tail_args, gpu=gpu, binary_stdout=False)
        if proc.returncode == 0 and out_file.is_file():
            written.append(str(out_file))
    return written


def run_audio_beats(
    video_path: Path,
    out_dir: Path,
    start: float,
    duration: float,
    fps: int,
) -> dict[str, Any] | None:
    """Extrai áudio PCM 48kHz e gera huashu_beat_map.json via beat_sync_bridge.detect_wav_beats."""
    if detect_wav_beats is None:
        return None
    wav_path = out_dir / "audio_ref.wav"
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-ss",
        str(start),
        "-i",
        str(video_path),
        "-t",
        str(duration),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "48000",
        "-c:a",
        "pcm_s16le",
        str(wav_path),
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=_build_subprocess_env(),
        check=False,
    )
    if proc.returncode != 0 or not wav_path.is_file():
        return None

    beat_map = detect_wav_beats(wav_path, fps=max(1, int(fps)))
    (out_dir / "huashu_beat_map.json").write_text(
        json.dumps(beat_map, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return beat_map


def render_style_card_markdown(
    info: dict[str, Any],
    cuts_data: dict[str, Any],
    colors_data: dict[str, Any],
    sheets: list[dict[str, Any]],
    beat_map: dict[str, Any] | None,
) -> str:
    """Renderiza Style Card PT-BR completo com métricas reais e regras negativas anti-slop."""
    height = int(info.get("height") or 1080)
    width = int(info.get("width") or 1920)
    main_hexes = ", ".join(f"`{c['hex']}` ({c['share']}%)" for c in colors_data.get("main", [])) or "(nenhuma detectada)"
    accent_hexes = ", ".join(f"`{c['hex']}` ({c['share']}%)" for c in colors_data.get("accents", [])) or "(nenhum saturado)"
    sheet_paths = ", ".join(f"`{pg['sheet']}`" for sh in sheets for pg in sh.get("pages", [])) or "(nenhum)"
    beats_line = f"{beat_map['detected_beats']} transientes detectados ({beat_map['fps']} fps)" if beat_map else "não extraído (`--with-beats` desativado ou sem faixa de áudio)"

    return "\n".join(
        [
            f"# Style Card (Raio-X de Referência) — {Path(info['source']).name}",
            "",
            f"- **Resolução / Proporção:** `{width}x{height}` (`{info['shape']}`, `{info['fps']} fps`, duração total `{info['duration']} s`)",
            f"- **Unidade Proporcional:** `--u: calc({height}px / 1080)` (escala unificada 16:9 / 9:16 / 1:1)",
            "",
            "## Ritmo & Cortes (`cuts.json`)",
            f"- **Cortes fortes / min:** `{cuts_data['per_minute']}/min` (`{cuts_data['count']}` mudanças em `{cuts_data['duration_sec']}s`)",
            f"- **Duração dos planos:** média `{cuts_data['average_shot']}s` | menor `{cuts_data['shortest']}s` | maior `{cuts_data['longest']}s`",
            f"- **Batidas de Áudio (`huashu_beat_map.json`):** {beats_line}",
            "",
            "## Paleta Real (`colors.json`)",
            f"- **Cores Dominantes (`main` >= 1%):** {main_hexes}",
            f"- **Acentos Saturados (`accents` small-but-bold):** {accent_hexes}",
            "",
            "## Inspeção Visual (`sheets`)",
            f"- **Contact Sheets gerados:** {sheet_paths}",
            "",
            "## Signature Moves (máx. 3 — preencher após revisar os sheets)",
            "1. **[Move 1]:** gatilho, duração em frames, easing observado nos sheets.",
            "2. **[Move 2]:** gatilho, duração em frames, easing observado nos sheets.",
            "3. **[Move 3]:** gatilho, duração em frames, easing observado nos sheets.",
            "",
            "## O Que Este Editor NUNCA Faz (Regras Anti-Slop)",
            "- (Listar movimentos, excessos de cor, legendas ou efeitos proibidos após inspecionar os sheets)",
            "- Re-skin autoral obrigatório: nunca copiar literalmente logo, script ou marca da referência.",
        ]
    )


def inject_into_design_spec(spec_path: Path, card_md: str) -> None:
    """Insere ou atualiza de forma idempotente o bloco delimitado no DESIGN_SPEC.md."""
    spec_path.parent.mkdir(parents=True, exist_ok=True)
    block = f"{STYLE_XRAY_START}\n{card_md.strip()}\n{STYLE_XRAY_END}"
    if spec_path.is_file():
        existing = spec_path.read_text(encoding="utf-8")
        if STYLE_BLOCK_RE.search(existing):
            updated = STYLE_BLOCK_RE.sub(lambda _: block, existing, count=1)
        else:
            sep = "\n\n" if existing.strip() else ""
            updated = existing.rstrip() + sep + block + "\n"
    else:
        updated = block + "\n"
    spec_path.write_text(updated, encoding="utf-8")


def _download_reference_url(url: str, out_dir: Path) -> Path:
    if shutil.which("yt-dlp") is None:
        raise FileNotFoundError("yt-dlp não encontrado no PATH para baixar URL de referência.")
    for old in out_dir.glob("source.*"):
        old.unlink()
    cmd = [
        "yt-dlp",
        "--no-playlist",
        "-f",
        "bv*[height<=1080]+ba/b[height<=1080]/bv*+ba/b",
        "--merge-output-format",
        "mp4",
        "-o",
        str(out_dir / "source.%(ext)s"),
        url,
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=_build_subprocess_env(),
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"yt-dlp falhou ao baixar {url}: {proc.stderr.strip()[-500:]}")
    got = sorted(p for p in out_dir.glob("source.*") if not p.name.endswith((".part", ".ytdl")))
    if not got:
        raise RuntimeError(f"yt-dlp não gerou arquivo de saída em {out_dir}")
    return got[0]


def analyze_video_style(
    video_or_url: str,
    out_dir: Path,
    from_sec: float = 0.0,
    seconds: float | None = None,
    threshold: float = 0.3,
    sheet_fps: float | None = None,
    burst_from: float | None = None,
    burst_to: float | None = None,
    burst_fps: float = 6.0,
    frames: list[float] | None = None,
    with_beats: bool = False,
    gpu: str = "auto",
    inject_spec: Path | None = None,
) -> dict[str, Any]:
    """Executa o pipeline completo de Raio-X quantitativo de estilo e grava xray_manifest.json."""
    out_dir.mkdir(parents=True, exist_ok=True)
    if re.match(r"^https?://", video_or_url.strip(), re.IGNORECASE):
        video_path = _download_reference_url(video_or_url.strip(), out_dir)
    else:
        video_path = Path(video_or_url)

    info = probe_video(video_path)
    total_dur = float(info["duration"])
    if from_sec >= total_dur:
        raise ValueError(f"--from ({from_sec}s) excede a duração do vídeo ({total_dur}s).")

    span_dur = total_dur - from_sec if seconds is None else min(float(seconds), total_dur - from_sec)
    if span_dur <= 0:
        raise ValueError(f"Duração efetiva inválida: {span_dur}s")

    cuts_data, hw_cuts = run_cuts(video_path, out_dir, from_sec, span_dur, threshold, gpu=gpu)
    colors_data, hw_colors = run_colors(video_path, out_dir, from_sec, span_dur, info["shape"], gpu=gpu)
    overview_sheet, hw_sheet = run_sheet(
        video_path, out_dir, from_sec, span_dur, info["shape"], fps=sheet_fps, gpu=gpu
    )
    sheets = [overview_sheet]

    if burst_from is not None or burst_to is not None:
        if burst_from is None or burst_to is None or burst_to <= burst_from:
            raise ValueError("--burst-from e --burst-to devem formar um intervalo válido (burst_to > burst_from).")
        burst_sheet, _ = run_sheet(
            video_path,
            out_dir,
            burst_from,
            burst_to - burst_from,
            info["shape"],
            fps=burst_fps,
            gpu=gpu,
            label_prefix="burst_",
        )
        sheets.append(burst_sheet)

    extracted_frames = run_frames(video_path, out_dir, info, frames or [], gpu=gpu)
    beat_map = (
        run_audio_beats(video_path, out_dir, from_sec, span_dur, int(round(info["fps"])))
        if (with_beats and info["has_audio"])
        else None
    )

    card_md = render_style_card_markdown(info, cuts_data, colors_data, sheets, beat_map)
    style_card_path = out_dir / "style-card.md"
    style_card_path.write_text(card_md + "\n", encoding="utf-8")

    if inject_spec is not None:
        inject_into_design_spec(inject_spec, card_md)

    manifest = {
        "schema": SCHEMA_VERSION,
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "input": video_or_url,
        "video": info,
        "analyzed_span": {"from_sec": round(from_sec, 3), "duration_sec": round(span_dur, 3)},
        "hwaccel_used": {"cuts": hw_cuts, "colors": hw_colors, "sheet": hw_sheet},
        "artifacts": {
            "cuts_json": str(out_dir / "cuts.json"),
            "colors_json": str(out_dir / "colors.json"),
            "style_card_md": str(style_card_path),
            "sheets": [sh["label"] for sh in sheets],
            "frames": extracted_frames,
            "beat_map_json": str(out_dir / "huashu_beat_map.json") if beat_map else None,
            "injected_spec": str(inject_spec) if inject_spec is not None else None,
        },
        "summary": {
            "cuts_count": cuts_data["count"],
            "cuts_per_minute": cuts_data["per_minute"],
            "main_colors": len(colors_data["main"]),
            "accent_colors": len(colors_data["accents"]),
            "detected_beats": beat_map["detected_beats"] if beat_map else 0,
        },
    }
    (out_dir / "xray_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return manifest


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Raio-X quantitativo de estilo de vídeo (cuts, colors, contact sheets e style card)."
    )
    parser.add_argument("video_or_url", help="Caminho de vídeo local ou URL http(s) compatível com yt-dlp.")
    parser.add_argument("--out-dir", type=Path, required=True, help="Diretório onde salvar artefatos do Raio-X.")
    parser.add_argument("--from", dest="from_sec", default="0", help="Início da janela analisada (s, MM:SS ou HH:MM:SS).")
    parser.add_argument("--seconds", default=None, help="Duração da janela (opcional; sem limite artificial).")
    parser.add_argument("--threshold", type=float, default=0.3, help="Sensibilidade de corte FFmpeg scene (0..1].")
    parser.add_argument("--sheet-fps", type=float, default=None, help="FPS forçado para o contact sheet geral.")
    parser.add_argument("--burst-from", default=None, help="Início do trecho em alta densidade (burst sheet).")
    parser.add_argument("--burst-to", default=None, help="Fim do trecho em alta densidade (burst sheet).")
    parser.add_argument("--burst-fps", type=float, default=6.0, help="FPS do sheet burst (padrão: 6).")
    parser.add_argument("--frames", default="", help="Lista separada por vírgula de instantes para PNG full-res.")
    parser.add_argument("--with-beats", action="store_true", help="Extrai áudio WAV e gera huashu_beat_map.json.")
    parser.add_argument("--gpu", choices=VALID_GPU_MODES, default="auto", help="Decode FFmpeg: auto, d3d11va ou cpu.")
    parser.add_argument("--inject-spec", type=Path, default=None, help="Opcional: injeta Style Card no DESIGN_SPEC.md.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    from_sec = parse_timecode(args.from_sec)
    seconds = parse_timecode(args.seconds) if args.seconds is not None else None
    burst_from = parse_timecode(args.burst_from) if args.burst_from is not None else None
    burst_to = parse_timecode(args.burst_to) if args.burst_to is not None else None
    frame_list = [parse_timecode(item) for item in args.frames.split(",") if item.strip()] if args.frames else []

    manifest = analyze_video_style(
        video_or_url=args.video_or_url,
        out_dir=args.out_dir,
        from_sec=from_sec,
        seconds=seconds,
        threshold=args.threshold,
        sheet_fps=args.sheet_fps,
        burst_from=burst_from,
        burst_to=burst_to,
        burst_fps=args.burst_fps,
        frames=frame_list,
        with_beats=args.with_beats,
        gpu=args.gpu,
        inject_spec=args.inject_spec,
    )
    print(json.dumps(manifest["summary"], indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
