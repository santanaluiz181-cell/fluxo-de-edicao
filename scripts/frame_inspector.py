#!/usr/bin/env python3
"""Gate 06. Inspector: contact-sheet QA pós-render com ciclo redo -> fixed."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

SCHEMA_VERSION = "fluxo-de-edicao/frame-inspector/v1"
DEFAULT_CACHE_TMP = Path("E:/ferramentas/.cache_env/tmp")
VALID_GPU_MODES = ("auto", "d3d11va", "cpu")

ISSUE_ROLE_MAP = {
    "empty_frame": "Builder / Camera",
    "black_frame": "Builder / Lighting",
    "edge_clipping": "Designer / Camera",
    "flash_spike": "Animator / Lighting",
    "frozen_run": "Animator",
    "manual_flag": "Human Review",
}

STATUS_COLORS = {
    "ok": (34, 197, 94),       # #22C55E
    "fixed": (56, 189, 248),   # #38BDF8
    "redo": (239, 68, 68),     # #EF4444
}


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


def _write_text_atomic(target: Path, content: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    tmp_path.write_text(content, encoding="utf-8")
    os.replace(tmp_path, target)


def _save_image_atomic(img: Image.Image, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_name(f".{target.name}.{os.getpid()}.tmp.png")
    img.save(tmp_path, format="PNG")
    os.replace(tmp_path, target)


def format_timestamp(seconds: float) -> str:
    sec = max(0.0, float(seconds))
    mins = int(sec // 60)
    rem = sec - mins * 60
    return f"{mins:02d}:{rem:05.2f}"


def parse_flag_frames(raw: str | None) -> set[int]:
    """Converte string '2,5,9' em conjunto de índices 1-based."""
    if raw is None or not str(raw).strip():
        return set()
    flags: set[int] = set()
    for part in str(raw).split(","):
        token = part.strip()
        if not token:
            continue
        if not token.isdigit():
            raise ValueError(f"Índice inválido em --flag-frames: {token!r}")
        idx = int(token)
        if idx < 1:
            raise ValueError(f"Índice em --flag-frames deve ser >= 1: {idx}")
        flags.add(idx)
    return flags


def parse_timestamps(raw: str | None) -> list[float] | None:
    """Converte string '0.2,1.0,2.5' em lista de timestamps em segundos."""
    if raw is None or not str(raw).strip():
        return None
    out: list[float] = []
    for part in str(raw).split(","):
        token = part.strip()
        if not token:
            continue
        try:
            val = float(token)
        except ValueError as exc:
            raise ValueError(f"Timestamp inválido em --timestamps: {token!r}") from exc
        if not math.isfinite(val) or val < 0.0:
            raise ValueError(f"Timestamp negativo ou não finito: {token!r}")
        out.append(val)
    if not out:
        raise ValueError("Lista --timestamps vazia.")
    return out


def compute_sample_timestamps(
    duration: float,
    count: int = 16,
    explicit: list[float] | None = None,
    fps: float | None = None,
) -> list[float]:
    """Calcula timestamps ordenados e únicos dentro de [0, max(0, duration - margem_do_ultimo_frame)]."""
    if isinstance(duration, bool) or not math.isfinite(float(duration)) or float(duration) <= 0.0:
        raise ValueError(f"Duração inválida: {duration!r}. Deve ser > 0.")
    if isinstance(count, bool) or not isinstance(count, int) or not (1 <= count <= 64):
        raise ValueError(f"count inválido: {count!r}. Use inteiro entre 1 e 64.")

    dur = float(duration)
    margin = 0.05
    if fps is not None and math.isfinite(float(fps)) and float(fps) > 0.0:
        margin = max(margin, 1.15 / float(fps))
    upper = max(0.0, dur - margin)

    if explicit is not None:
        if not explicit:
            raise ValueError("Lista explícita de timestamps vazia.")
        cleaned: list[float] = []
        for t in explicit:
            if not math.isfinite(float(t)) or float(t) < 0.0:
                raise ValueError(f"Timestamp explícito inválido: {t!r}")
            cleaned.append(round(min(max(0.0, float(t)), upper), 3))
        unique_sorted = sorted(set(cleaned))
        if not unique_sorted:
            raise ValueError("Nenhum timestamp válido restou após normalização.")
        return unique_sorted

    if count == 1 or upper == 0.0:
        return [round(upper * 0.5, 3)]

    step = upper / float(count - 1) if count > 1 else 0.0
    vals = [round(min(upper, i * step), 3) for i in range(count)]
    return sorted(set(vals)) if len(set(vals)) == len(vals) else vals


def _compute_edge_occupancy(rgba: np.ndarray) -> dict[str, float]:
    """Mede fração de pixels visíveis (alfa > 24 e não-quase-preto) na faixa externa de 2%."""
    h, w = rgba.shape[:2]
    band_y = max(1, int(round(h * 0.02)))
    band_x = max(1, int(round(w * 0.02)))

    alpha = rgba[:, :, 3]
    luma = 0.2126 * rgba[:, :, 0] + 0.7152 * rgba[:, :, 1] + 0.0722 * rgba[:, :, 2]
    visible = (alpha > 24) & (luma > 8.0)

    return {
        "top": round(float(visible[:band_y, :].mean()), 4),
        "bottom": round(float(visible[h - band_y :, :].mean()), 4),
        "left": round(float(visible[:, :band_x].mean()), 4),
        "right": round(float(visible[:, w - band_x :].mean()), 4),
    }


def analyze_frame_array(
    rgba: np.ndarray,
    prev_rgba: np.ndarray | None = None,
    *,
    index: int = 1,
    total: int = 16,
    allow_fade_ends: bool = False,
    allow_bottom_grounded: bool = False,
) -> dict[str, Any]:
    """Analisa métricas visuais de um frame RGBA e aponta defeitos objetivos."""
    if rgba.ndim != 3 or rgba.shape[2] != 4:
        raise ValueError(f"Frame RGBA esperado (H, W, 4), recebido shape={getattr(rgba, 'shape', None)}")

    arr = rgba.astype(np.float32)
    alpha = arr[:, :, 3]
    opaque_mask = alpha > 16.0
    opaque_ratio = float(opaque_mask.mean())

    luma = 0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2]
    if opaque_mask.any():
        active_luma = luma[opaque_mask]
        mean_luma = float(active_luma.mean())
        std_luma = float(active_luma.std())
    else:
        mean_luma = 0.0
        std_luma = 0.0

    edge_occupancy = _compute_edge_occupancy(arr)

    delta_luma: float | None = None
    mad_prev: float | None = None
    if prev_rgba is not None and prev_rgba.shape == rgba.shape:
        prev_arr = prev_rgba.astype(np.float32)
        prev_alpha = prev_arr[:, :, 3]
        prev_mask = prev_alpha > 16.0
        prev_luma = 0.2126 * prev_arr[:, :, 0] + 0.7152 * prev_arr[:, :, 1] + 0.0722 * prev_arr[:, :, 2]
        prev_mean = float(prev_luma[prev_mask].mean()) if prev_mask.any() else 0.0
        delta_luma = round(mean_luma - prev_mean, 3)
        mad_prev = round(float(np.abs(arr - prev_arr).mean()), 3)

    is_endpoint = index == 1 or index == total
    issues: list[str] = []

    if opaque_ratio < 0.005:
        if not (allow_fade_ends and is_endpoint):
            issues.append("empty_frame")
    elif mean_luma < 4.0 and std_luma < 2.0:
        if not (allow_fade_ends and is_endpoint):
            issues.append("black_frame")

    # Edge clipping só dispara em frames com fundo transparente / recorte (evita falso positivo em footage full-bleed)
    if 0.02 <= opaque_ratio <= 0.92:
        clipped_edges = [
            side
            for side, occ in edge_occupancy.items()
            if occ > 0.35 and not (allow_bottom_grounded and side == "bottom")
        ]
        if clipped_edges:
            issues.append("edge_clipping")

    if delta_luma is not None and abs(delta_luma) > 85.0:
        issues.append("flash_spike")

    return {
        "index": index,
        "mean_luma": round(mean_luma, 3),
        "std_luma": round(std_luma, 3),
        "opaque_ratio": round(opaque_ratio, 4),
        "edge_occupancy": edge_occupancy,
        "delta_luma": delta_luma,
        "mad_prev": mad_prev,
        "issues": issues,
        "status": "redo" if issues else "ok",
    }


def detect_frozen_runs(
    frames: list[dict[str, Any]],
    max_frozen: int = 3,
    mad_threshold: float = 0.4,
) -> list[int]:
    """Detecta sequências congeladas (mad_prev <= threshold) de comprimento >= max_frozen."""
    if max_frozen < 2:
        raise ValueError(f"max_frozen deve ser >= 2, recebido {max_frozen!r}")
    if not frames:
        return []

    flagged: list[int] = []
    run: list[dict[str, Any]] = []

    def flush_run() -> None:
        if len(run) >= max_frozen:
            for item in run:
                if "frozen_run" not in item["issues"]:
                    item["issues"].append("frozen_run")
                item["status"] = "redo"
                flagged.append(int(item["index"]))

    for item in frames:
        mad = item.get("mad_prev")
        if mad is not None and float(mad) <= mad_threshold:
            run.append(item)
        else:
            flush_run()
            run = []
    flush_run()
    return sorted(set(flagged))


def reconcile_previous_report(
    frames: list[dict[str, Any]],
    previous_report: dict[str, Any] | None,
) -> None:
    """Atualiza status (ok / redo / fixed) comparando com o relatório anterior."""
    prev_redo_indices: set[int] = set()
    if previous_report is not None:
        if not isinstance(previous_report, dict):
            raise ValueError("previous_report deve ser um objeto JSON válido.")
        prev_frames = previous_report.get("frames", [])
        if not isinstance(prev_frames, list):
            raise ValueError("Campo 'frames' inválido em previous_report.")
        for entry in prev_frames:
            if isinstance(entry, dict) and entry.get("status") == "redo":
                idx = entry.get("index")
                if isinstance(idx, int):
                    prev_redo_indices.add(idx)

    for item in frames:
        issues = item.get("issues") or []
        if issues:
            item["status"] = "redo"
        elif int(item["index"]) in prev_redo_indices:
            item["status"] = "fixed"
        else:
            item["status"] = "ok"


def _make_checkerboard(width: int, height: int, cell: int = 12) -> Image.Image:
    """Gera fundo xadrez escuro discreto para revelar canal alfa no contact sheet."""
    yy, xx = np.indices((height, width))
    grid = ((xx // cell) + (yy // cell)) % 2
    arr = np.empty((height, width, 4), dtype=np.uint8)
    arr[grid == 0] = (24, 26, 32, 255)
    arr[grid == 1] = (38, 42, 50, 255)
    return Image.fromarray(arr, mode="RGBA")


def render_contact_sheet(
    frame_paths: list[Path],
    frames: list[dict[str, Any]],
    out_path: Path,
    cols: int | None = None,
    tile_w: int = 320,
) -> Path:
    """Compõe contact-sheet com bordas coloridas (OK verde, FIXED azul, REDO vermelho)."""
    if not frame_paths or len(frame_paths) != len(frames):
        raise ValueError("frame_paths e frames devem ser não-vazios e ter mesmo tamanho.")
    if tile_w < 64:
        raise ValueError(f"tile_w inválido: {tile_w!r}")

    n = len(frame_paths)
    num_cols = cols if (cols is not None and cols >= 1) else max(1, math.ceil(math.sqrt(n)))
    num_rows = math.ceil(n / num_cols)

    with Image.open(frame_paths[0]) as sample:
        sw, sh = sample.size
    tile_h = max(64, int(round(tile_w * (sh / max(1, sw)))))
    header_h = 26
    pad = 10

    sheet_w = pad + num_cols * (tile_w + pad)
    sheet_h = pad + num_rows * (tile_h + header_h + pad)
    sheet = Image.new("RGBA", (sheet_w, sheet_h), (12, 13, 16, 255))
    draw = ImageDraw.Draw(sheet)

    checker_base = _make_checkerboard(tile_w, tile_h)

    for i, (fpath, meta) in enumerate(zip(frame_paths, frames)):
        row = i // num_cols
        col = i % num_cols
        x0 = pad + col * (tile_w + pad)
        y0 = pad + row * (tile_h + header_h + pad)

        status = str(meta.get("status", "ok")).lower()
        color = STATUS_COLORS.get(status, STATUS_COLORS["ok"])
        border_w = 4 if status == "redo" else 2

        draw.rectangle([x0, y0, x0 + tile_w, y0 + header_h], fill=(22, 24, 30, 255))
        ts = format_timestamp(float(meta.get("timestamp_sec", 0.0)))
        idx = int(meta.get("index", i + 1))
        label = f"#{idx:02d}  {ts}  [{status.upper()}]"
        draw.text((x0 + 8, y0 + 7), label, fill=color + (255,))

        with Image.open(fpath) as raw_img:
            tile_img = raw_img.convert("RGBA").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        composed = Image.alpha_composite(checker_base, tile_img)
        sheet.paste(composed, (x0, y0 + header_h))

        draw.rectangle(
            [x0, y0, x0 + tile_w, y0 + header_h + tile_h],
            outline=color + (255,),
            width=border_w,
        )

    _save_image_atomic(sheet.convert("RGB"), out_path)
    return out_path


def _suggested_roles(issues: list[str]) -> str:
    roles: list[str] = []
    for code in issues:
        role = ISSUE_ROLE_MAP.get(code, "Human Review")
        if role not in roles:
            roles.append(role)
    return ", ".join(roles) if roles else "—"


def write_review_markdown(report: dict[str, Any], out_path: Path) -> Path:
    """Grava review.md no formato 06. Inspector com resumo, REDO, FIXED e signoff humano."""
    summary = report["summary"]
    frames = report["frames"]
    redo_frames = [f for f in frames if f["status"] == "redo"]
    fixed_frames = [f for f in frames if f["status"] == "fixed"]

    lines = [
        f"# 06. Inspector — Review (`{Path(report['video']).name}`)",
        "",
        f"- **Status geral:** `{report['status'].upper()}`",
        f"- **Schema:** `{report['schema']}`",
        f"- **Gerado em:** `{report['generated_utc']}`",
        f"- **Decode usado:** `{report.get('hwaccel_used', 'cpu')}`",
        f"- **Contact sheet:** `{report['contact_sheet']}`",
        "",
        "## Resumo",
        "",
        "| Métrica | Valor |",
        "|---|---|",
        f"| Duração | `{report['duration_sec']:.2f} s` |",
        f"| Resolução | `{report['width']}x{report['height']}` |",
        f"| Frames inspecionados | `{summary['total']}` |",
        f"| OK | `{summary['ok']}` |",
        f"| FIXED | `{summary['fixed']}` |",
        f"| REDO | `{summary['redo']}` |",
    ]

    audio = report.get("audio_loudness")
    if isinstance(audio, dict):
        if audio.get("has_audio"):
            lines.append(
                f"| Áudio EBU R128 | `{audio.get('input_i')} LUFS` / TP `{audio.get('input_tp')} dBTP` (`{'OK' if audio.get('ok') else 'FORA'}`) |"
            )
        else:
            lines.append("| Áudio EBU R128 | `sem trilha de áudio` |")

    lines.extend(["", "## Frames REDO (corrigir antes do handoff)", ""])
    if redo_frames:
        lines.append("| Frame | Timecode | Defeitos | Papel sugerido |")
        lines.append("|---|---|---|---|")
        for f in redo_frames:
            ts = format_timestamp(float(f["timestamp_sec"]))
            issues_str = ", ".join(f["issues"])
            lines.append(f"| `#{f['index']:02d}` | `{ts}` | `{issues_str}` | {_suggested_roles(f['issues'])} |")
    else:
        lines.append("_Nenhum frame marcado como `REDO`._")

    lines.extend(["", "## Frames FIXED (recuperados desde o último review)", ""])
    if fixed_frames:
        for f in fixed_frames:
            lines.append(f"- `#{f['index']:02d}` (`{format_timestamp(float(f['timestamp_sec']))}`) → **FIXED**")
    else:
        lines.append("_Nenhum frame transicionou de `REDO` para `FIXED` nesta rodada._")

    lines.extend([
        "",
        "## Handoff Humano",
        "",
        "- [ ] Contact sheet revisado visualmente.",
        "- [ ] Todos os itens `REDO` corrigidos e re-inspecionados com `--previous-report`.",
        "- [ ] Pronto para entrega no master / timeline 4-mãos.",
        "",
    ])

    _write_text_atomic(out_path, "\n".join(lines))
    return out_path


def probe_video(video_path: Path) -> dict[str, Any]:
    """Lê duração, dimensões e FPS do vídeo via ffprobe."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height,avg_frame_rate,r_frame_rate:format=duration",
        "-of",
        "json",
        str(video_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, env=_build_subprocess_env(), check=True)
    data = json.loads(proc.stdout)
    streams = data.get("streams") or []
    if not streams:
        raise ValueError(f"Nenhum stream de vídeo encontrado em: {video_path}")
    width = int(streams[0]["width"])
    height = int(streams[0]["height"])
    fps: float | None = None
    for rate_key in ("avg_frame_rate", "r_frame_rate"):
        raw_rate = str(streams[0].get(rate_key) or "").strip()
        if "/" in raw_rate:
            num_s, den_s = raw_rate.split("/", 1)
            try:
                num, den = float(num_s), float(den_s)
                if den > 0 and num > 0:
                    fps = num / den
                    break
            except ValueError:
                pass
    duration_raw = data.get("format", {}).get("duration")
    if duration_raw is None:
        raise ValueError(f"Não foi possível ler duração de: {video_path}")
    duration = float(duration_raw)
    if duration <= 0.0:
        raise ValueError(f"Duração não positiva em {video_path}: {duration}")
    return {"width": width, "height": height, "duration": duration, "fps": fps}


def check_audio_loudness(video_path: Path) -> dict[str, Any]:
    """Mede loudness integrado e true peak via FFmpeg loudnorm (opcional)."""
    env = _build_subprocess_env()
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=codec_name",
            "-of",
            "default=nw=1:nk=1",
            str(video_path),
        ],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    if probe.returncode != 0 or not probe.stdout.strip():
        return {"has_audio": False, "input_i": None, "input_tp": None, "ok": True}

    proc = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            "-i",
            str(video_path),
            "-af",
            "loudnorm=I=-14:TP=-1.5:LRA=7:print_format=json",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    match = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", proc.stderr, re.DOTALL)
    if not match:
        return {"has_audio": True, "input_i": None, "input_tp": None, "ok": False}

    stats = json.loads(match.group(0))
    try:
        input_i = float(stats["input_i"])
        input_tp = float(stats["input_tp"])
    except (KeyError, ValueError, TypeError):
        return {"has_audio": True, "input_i": None, "input_tp": None, "ok": False}

    ok = math.isfinite(input_i) and math.isfinite(input_tp) and (-16.0 <= input_i <= -12.0) and (input_tp <= -1.0)
    return {
        "has_audio": True,
        "input_i": round(input_i, 2),
        "input_tp": round(input_tp, 2),
        "ok": ok,
    }


def _extract_single_frame(
    video_path: Path,
    timestamp_sec: float,
    out_png: Path,
    gpu: str,
) -> str:
    """Extrai um único frame RGBA com suporte d3d11va e fallback automático para CPU."""
    env = _build_subprocess_env()
    attempts: list[tuple[str, list[str]]] = []
    if gpu in ("auto", "d3d11va"):
        attempts.append(("d3d11va", ["-hwaccel", "d3d11va"]))
    attempts.append(("cpu", []))

    last_err = ""
    for mode_name, hw_args in attempts:
        cmd = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            *hw_args,
            "-ss",
            f"{timestamp_sec:.3f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-pix_fmt",
            "rgba",
            str(out_png),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, env=env, check=False)
        if proc.returncode == 0 and out_png.is_file() and out_png.stat().st_size > 0:
            return mode_name
        last_err = proc.stderr.strip() or f"returncode={proc.returncode}"
    raise RuntimeError(f"Falha ao extrair frame em {timestamp_sec:.3f}s de {video_path}: {last_err}")


def inspect_video(
    video_path: Path,
    out_dir: Path,
    *,
    count: int = 16,
    cols: int | None = None,
    timestamps: list[float] | None = None,
    gpu: str = "auto",
    allow_fade_ends: bool = False,
    allow_bottom_grounded: bool = False,
    max_frozen: int = 3,
    flag_frames: set[int] | None = None,
    previous_report_path: Path | None = None,
    audio_check: bool = False,
) -> dict[str, Any]:
    """Executa inspeção completa pós-render e gera contact sheet, JSON e review.md."""
    if gpu not in VALID_GPU_MODES:
        raise ValueError(f"Modo --gpu inválido: {gpu!r}. Use {', '.join(VALID_GPU_MODES)}.")
    if not video_path.is_file():
        raise FileNotFoundError(f"Vídeo não encontrado: {video_path}")

    previous_report: dict[str, Any] | None = None
    if previous_report_path is not None:
        if not previous_report_path.is_file():
            raise FileNotFoundError(f"previous_report não encontrado: {previous_report_path}")
        try:
            previous_report = json.loads(previous_report_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"previous_report JSON corrompido ({previous_report_path}): {exc}") from exc
        if not isinstance(previous_report, dict):
            raise ValueError(f"previous_report inválido (raiz não é objeto JSON): {previous_report_path}")

    meta = probe_video(video_path)
    sample_ts = compute_sample_timestamps(meta["duration"], count=count, explicit=timestamps, fps=meta.get("fps"))

    out_dir.mkdir(parents=True, exist_ok=True)
    frames_dir = out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    frame_paths: list[Path] = []
    frame_reports: list[dict[str, Any]] = []
    prev_rgba: np.ndarray | None = None
    hwaccel_used = "cpu"
    manual_flags = flag_frames or set()

    for idx, ts in enumerate(sample_ts, start=1):
        frame_path = frames_dir / f"frame_{idx:02d}.png"
        used_mode = _extract_single_frame(video_path, ts, frame_path, gpu=gpu)
        if idx == 1:
            hwaccel_used = used_mode
        elif used_mode == "cpu":
            hwaccel_used = "cpu"

        with Image.open(frame_path) as img:
            rgba = np.asarray(img.convert("RGBA"))

        entry = analyze_frame_array(
            rgba,
            prev_rgba,
            index=idx,
            total=len(sample_ts),
            allow_fade_ends=allow_fade_ends,
            allow_bottom_grounded=allow_bottom_grounded,
        )
        entry["timestamp_sec"] = ts
        entry["file"] = str(frame_path)
        if idx in manual_flags and "manual_flag" not in entry["issues"]:
            entry["issues"].append("manual_flag")
            entry["status"] = "redo"

        frame_paths.append(frame_path)
        frame_reports.append(entry)
        prev_rgba = rgba

    detect_frozen_runs(frame_reports, max_frozen=max_frozen)
    reconcile_previous_report(frame_reports, previous_report)

    contact_sheet_path = out_dir / "contact_sheet.png"
    render_contact_sheet(frame_paths, frame_reports, contact_sheet_path, cols=cols)

    redo_count = sum(1 for f in frame_reports if f["status"] == "redo")
    fixed_count = sum(1 for f in frame_reports if f["status"] == "fixed")
    ok_count = sum(1 for f in frame_reports if f["status"] == "ok")

    audio_info = check_audio_loudness(video_path) if audio_check else None

    report: dict[str, Any] = {
        "schema": SCHEMA_VERSION,
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "video": str(video_path.resolve()),
        "width": meta["width"],
        "height": meta["height"],
        "duration_sec": round(meta["duration"], 3),
        "hwaccel_used": hwaccel_used,
        "status": "redo" if redo_count > 0 else "pass",
        "summary": {
            "total": len(frame_reports),
            "ok": ok_count,
            "fixed": fixed_count,
            "redo": redo_count,
        },
        "contact_sheet": str(contact_sheet_path.resolve()),
        "review_md": str((out_dir / "review.md").resolve()),
        "audio_loudness": audio_info,
        "frames": frame_reports,
    }

    report_path = out_dir / "inspection_report.json"
    _write_text_atomic(report_path, json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    write_review_markdown(report, out_dir / "review.md")
    report["report_json"] = str(report_path.resolve())
    return report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="06. Inspector: QA pós-render via contact sheet e review.md.")
    parser.add_argument("video", type=Path, help="Caminho do vídeo renderizado (.mp4/.mov/.webm).")
    parser.add_argument("--out-dir", type=Path, required=True, help="Diretório de saída do relatório.")
    parser.add_argument("--frames", type=int, default=16, help="Número de frames amostrados (1..64, padrão: 16).")
    parser.add_argument("--cols", type=int, default=None, help="Colunas do contact sheet (padrão: auto).")
    parser.add_argument("--timestamps", type=str, default=None, help="Lista manual de timestamps em segundos (ex: 0.2,1.0,2.5).")
    parser.add_argument("--gpu", choices=VALID_GPU_MODES, default="auto", help="Decode de frames (auto/d3d11va/cpu).")
    parser.add_argument("--allow-fade-ends", action="store_true", help="Ignora frame preto/vazio no primeiro e último frame.")
    parser.add_argument("--allow-bottom-grounded", action="store_true", help="Permite recorte encostado na borda inferior.")
    parser.add_argument("--max-frozen", type=int, default=3, help="Frames consecutivos iguais para sinalizar frozen_run.")
    parser.add_argument("--flag-frames", type=str, default=None, help="Índices 1-based marcados manualmente (ex: 2,5).")
    parser.add_argument("--previous-report", type=Path, default=None, help="Relatório anterior para transições redo -> fixed.")
    parser.add_argument("--audio-check", action="store_true", help="Audita loudness EBU R128 via FFmpeg loudnorm.")
    parser.add_argument("--strict", action="store_true", help="Retorna código 2 se houver frames REDO.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    report = inspect_video(
        args.video,
        args.out_dir,
        count=args.frames,
        cols=args.cols,
        timestamps=parse_timestamps(args.timestamps),
        gpu=args.gpu,
        allow_fade_ends=args.allow_fade_ends,
        allow_bottom_grounded=args.allow_bottom_grounded,
        max_frozen=args.max_frozen,
        flag_frames=parse_flag_frames(args.flag_frames),
        previous_report_path=args.previous_report,
        audio_check=args.audio_check,
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if args.strict and report["status"] == "redo":
        return 2
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
