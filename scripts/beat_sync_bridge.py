#!/usr/bin/env python3
"""Relógio rítmico Huashu-Motion adaptado para FilmCraft (ticks), EffectCraft, Motlab e Earshot Audio."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
from scipy.io import wavfile

FILMCRAFT_TICKS_PER_SECOND = 254_016_000_000
SCHEMA_VERSION = "fluxo-de-edicao/beat-map/v1"


def validate_positive_int(value: int, label: str) -> int:
    """Valida inteiro estritamente positivo (rejeitando bool)."""
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{label} inválido: {value!r}. Deve ser inteiro > 0.")
    return value


def validate_bpm(bpm: float) -> float:
    """Valida tempo musical em BPM no intervalo (0, 400]."""
    if isinstance(bpm, bool) or not isinstance(bpm, (int, float)) or bpm <= 0 or bpm > 400:
        raise ValueError(f"BPM inválido: {bpm!r}. Use valor entre 0 e 400.")
    return float(bpm)


def validate_positive_float(value: float, label: str) -> float:
    """Valida float estritamente positivo (rejeitando bool)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise ValueError(f"{label} inválido: {value!r}. Deve ser > 0.")
    return float(value)


def frame_to_filmcraft_ticks(frame: int, fps: int) -> int:
    """Converte índice de quadro para ticks inteiros do FilmCraft."""
    validate_positive_int(fps, "fps")
    if isinstance(frame, bool) or not isinstance(frame, int) or frame < 0:
        raise ValueError(f"Frame inválido: {frame!r}. Deve ser inteiro >= 0.")
    return int(round(frame * FILMCRAFT_TICKS_PER_SECOND / fps))


def enrich_beat_event(
    beat_number: int,
    frame: int,
    fps: int,
    time_sec: float | None = None,
    energy: float | None = None,
    is_downbeat: bool | None = None,
) -> dict[str, Any]:
    """Enriquece um evento de batida com ticks FilmCraft, preset de spring EffectCraft e cue de SFX."""
    validate_positive_int(beat_number, "beat_number")
    validate_positive_int(fps, "fps")
    if is_downbeat is None:
        is_downbeat = (beat_number - 1) % 4 == 0

    computed_time = round(frame / fps, 3) if time_sec is None else round(float(time_sec), 3)
    item: dict[str, Any] = {
        "beat_number": beat_number,
        "frame": int(frame),
        "time_sec": computed_time,
        "filmcraft_ticks": frame_to_filmcraft_ticks(int(frame), fps),
        "is_downbeat": bool(is_downbeat),
        "suggested_motion": "hard_cut" if is_downbeat else "scale_bump",
        "spring": {"stiffness": 300, "damping": 20} if is_downbeat else {"stiffness": 180, "damping": 18},
        "sfx_cue": "impact" if is_downbeat else "pop",
    }
    if energy is not None:
        item["energy"] = round(float(energy), 3)
    return item


def detect_wav_beats(wav_path: Path, fps: int = 30, threshold_factor: float = 1.4) -> dict[str, Any]:
    """Detecta transientes de áudio WAV via envelope RMS de 50 ms mapeado por quadro."""
    validate_positive_int(fps, "fps")
    validate_positive_float(threshold_factor, "threshold_factor")
    if not wav_path.is_file():
        raise FileNotFoundError(f"Arquivo WAV não encontrado: {wav_path}")

    samplerate, data = wavfile.read(str(wav_path))
    if samplerate <= 0:
        raise ValueError(f"Sample rate inválido no WAV {wav_path}: {samplerate}")

    arr = np.asarray(data, dtype=np.float32)
    if arr.ndim > 1:
        arr = arr.mean(axis=1)

    hop_size = max(1, int(samplerate / fps))
    window_size = max(1, int(samplerate * 0.05))
    total_frames = int(len(arr) // hop_size)
    if total_frames < 3:
        return {
            "schema": SCHEMA_VERSION,
            "source_mode": "wav",
            "audio_file": str(wav_path),
            "fps": fps,
            "filmcraft_ticks_per_second": FILMCRAFT_TICKS_PER_SECOND,
            "ticks_per_frame": FILMCRAFT_TICKS_PER_SECOND // fps,
            "total_frames": total_frames,
            "duration_sec": round(total_frames / fps, 3),
            "detected_beats": 0,
            "beat_timeline": [],
        }

    frame_energies = np.empty(total_frames, dtype=np.float32)
    for i in range(total_frames):
        start = i * hop_size
        end = min(start + window_size, len(arr))
        chunk = arr[start:end]
        frame_energies[i] = float(np.sqrt(np.mean(chunk * chunk))) if len(chunk) > 0 else 0.0

    mean_energy = float(np.mean(frame_energies))
    std_energy = float(np.std(frame_energies))
    if mean_energy <= 1e-9 or std_energy <= 1e-9:
        return {
            "schema": SCHEMA_VERSION,
            "source_mode": "wav",
            "audio_file": str(wav_path),
            "fps": fps,
            "filmcraft_ticks_per_second": FILMCRAFT_TICKS_PER_SECOND,
            "ticks_per_frame": FILMCRAFT_TICKS_PER_SECOND // fps,
            "total_frames": total_frames,
            "duration_sec": round(total_frames / fps, 3),
            "detected_beats": 0,
            "beat_timeline": [],
        }

    threshold = mean_energy + (std_energy * threshold_factor)
    min_distance_frames = max(1, int(fps * 0.25))
    last_beat = -min_distance_frames
    beat_timeline: list[dict[str, Any]] = []

    for f in range(1, total_frames - 1):
        val = float(frame_energies[f])
        if val > threshold and val >= float(frame_energies[f - 1]) and val > float(frame_energies[f + 1]):
            if f - last_beat >= min_distance_frames:
                beat_idx = len(beat_timeline) + 1
                rel_energy = val / mean_energy
                beat_timeline.append(
                    enrich_beat_event(
                        beat_number=beat_idx,
                        frame=f,
                        fps=fps,
                        energy=rel_energy,
                    )
                )
                last_beat = f

    return {
        "schema": SCHEMA_VERSION,
        "source_mode": "wav",
        "audio_file": str(wav_path),
        "fps": fps,
        "filmcraft_ticks_per_second": FILMCRAFT_TICKS_PER_SECOND,
        "ticks_per_frame": FILMCRAFT_TICKS_PER_SECOND // fps,
        "total_frames": total_frames,
        "duration_sec": round(total_frames / fps, 3),
        "detected_beats": len(beat_timeline),
        "beat_timeline": beat_timeline,
    }


def generate_bpm_beats(bpm: float, duration_sec: float = 15.0, fps: int = 30) -> dict[str, Any]:
    """Gera mapa rítmico determinístico a partir de BPM e duração."""
    bpm_val = validate_bpm(bpm)
    dur_val = validate_positive_float(duration_sec, "duration")
    fps_val = validate_positive_int(fps, "fps")

    seconds_per_beat = 60.0 / bpm_val
    total_beats = int(dur_val / seconds_per_beat)
    beat_timeline: list[dict[str, Any]] = []

    for idx in range(total_beats):
        t = idx * seconds_per_beat
        frame = int(round(t * fps_val))
        beat_timeline.append(
            enrich_beat_event(
                beat_number=idx + 1,
                frame=frame,
                fps=fps_val,
                time_sec=t,
                is_downbeat=(idx % 4 == 0),
            )
        )

    return {
        "schema": SCHEMA_VERSION,
        "source_mode": "bpm",
        "bpm": bpm_val,
        "fps": fps_val,
        "filmcraft_ticks_per_second": FILMCRAFT_TICKS_PER_SECOND,
        "ticks_per_frame": FILMCRAFT_TICKS_PER_SECOND // fps_val,
        "total_frames": int(round(dur_val * fps_val)),
        "duration_sec": round(dur_val, 3),
        "detected_beats": len(beat_timeline),
        "beat_timeline": beat_timeline,
    }


def enrich_huashu_json(json_path: Path, fps_override: int | None = None) -> dict[str, Any]:
    """Enriquece um JSON gerado pelo huashu_motion.py padrão com ticks FilmCraft e presets."""
    if not json_path.is_file():
        raise FileNotFoundError(f"JSON Huashu-Motion não encontrado: {json_path}")

    raw = json.loads(json_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not isinstance(raw.get("beat_timeline"), list):
        raise ValueError(f"JSON inválido (esperado objeto com lista 'beat_timeline'): {json_path}")

    fps = validate_positive_int(fps_override if fps_override is not None else raw.get("fps", 30), "fps")
    enriched_timeline: list[dict[str, Any]] = []
    for i, item in enumerate(raw["beat_timeline"], start=1):
        if not isinstance(item, dict) or "frame" not in item:
            raise ValueError(f"Entrada de beat inválida no índice {i - 1} em {json_path}")
        frame = int(item["frame"])
        is_downbeat = item.get("is_downbeat")
        enriched_timeline.append(
            enrich_beat_event(
                beat_number=int(item.get("beat_number", i)),
                frame=frame,
                fps=fps,
                time_sec=item.get("time_sec"),
                energy=item.get("energy"),
                is_downbeat=bool(is_downbeat) if is_downbeat is not None else None,
            )
        )

    return {
        "schema": SCHEMA_VERSION,
        "source_mode": "huashu_json",
        "source_file": str(json_path),
        "fps": fps,
        "filmcraft_ticks_per_second": FILMCRAFT_TICKS_PER_SECOND,
        "ticks_per_frame": FILMCRAFT_TICKS_PER_SECOND // fps,
        "total_frames": int(raw.get("total_frames", 0)),
        "duration_sec": float(raw.get("duration_sec", 0.0)),
        "detected_beats": len(enriched_timeline),
        "beat_timeline": enriched_timeline,
    }


def export_markers_csv(beat_map: dict[str, Any], csv_path: Path) -> Path:
    """Exporta marcadores rítmicos em CSV pronto para importação/referência na timeline."""
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["Name", "TimeSec", "Frame", "FilmCraftTicks", "Color", "Motion", "SfxCue"])
        for item in beat_map.get("beat_timeline", []):
            is_downbeat = bool(item.get("is_downbeat"))
            name = f"{'DOWN' if is_downbeat else 'BEAT'}_{int(item['beat_number']):03d}"
            color = "Red" if is_downbeat else "Blue"
            writer.writerow(
                [
                    name,
                    item["time_sec"],
                    item["frame"],
                    item["filmcraft_ticks"],
                    color,
                    item["suggested_motion"],
                    item["sfx_cue"],
                ]
            )
    return csv_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Huashu-Motion Bridge para FilmCraft, EffectCraft, Motlab e Earshot Audio."
    )
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--wav", type=Path, help="Áudio WAV para detecção de transientes.")
    src.add_argument("--bpm", type=float, help="BPM fixo para grade rítmica determinística.")
    src.add_argument("--from-huashu-json", type=Path, help="Enriquece um huashu_beat_map.json existente.")

    parser.add_argument("--duration", type=float, default=15.0, help="Duração em segundos (modo --bpm).")
    parser.add_argument("--fps", type=int, default=30, help="Taxa de quadros do projeto (padrão: 30).")
    parser.add_argument(
        "--threshold-factor",
        type=float,
        default=1.4,
        help="Multiplicador de desvio padrão sobre média RMS para detectar transientes (padrão: 1.4).",
    )
    parser.add_argument("--out", type=Path, default=Path("huashu_beat_map.json"), help="Caminho do JSON de saída.")
    parser.add_argument("--markers-csv", type=Path, help="Opcional: exporta marcadores rítmicos em CSV.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.wav is not None:
        beat_map = detect_wav_beats(args.wav, fps=args.fps, threshold_factor=args.threshold_factor)
    elif args.bpm is not None:
        beat_map = generate_bpm_beats(args.bpm, duration_sec=args.duration, fps=args.fps)
    else:
        beat_map = enrich_huashu_json(args.from_huashu_json, fps_override=args.fps)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(beat_map, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    csv_written: str | None = None
    if args.markers_csv is not None:
        export_markers_csv(beat_map, args.markers_csv)
        csv_written = str(args.markers_csv)

    print(
        json.dumps(
            {
                "out": str(args.out),
                "markers_csv": csv_written,
                "detected_beats": beat_map["detected_beats"],
                "fps": beat_map["fps"],
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
