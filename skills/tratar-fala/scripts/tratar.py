"""Prepara a fala de uma tomada de áudio ou vídeo em uma pasta nova (GPU Vulkan ASR + AMF/NVENC/QSV)."""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

RATE = 48000
FPS = 30
HOP = 480
WINDOW = 1440
GPU_ASR_PATH = Path.home() / ".gemini" / "config" / "plugins" / "super-antigravity-tjto" / "tools" / "gpu_asr.py"


def ff(*args, quiet: bool = False):
    return subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-y", *map(str, args)],
        check=True,
        stderr=subprocess.PIPE if quiet else None,
    )


def media_info(source: Path):
    data = subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(source)])
    streams = json.loads(data)["streams"]
    if not any(s["codec_type"] == "audio" for s in streams):
        raise ValueError("A gravação não contém uma faixa de áudio.")
    return next(
        (
            s
            for s in streams
            if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")
        ),
        None,
    )


def _load_gpu_asr_module():
    if not GPU_ASR_PATH.is_file():
        return None
    spec = importlib.util.spec_from_file_location("tjto_gpu_asr", str(GPU_ASR_PATH))
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _transcribe_gpu_first(wav: Path, language: str, model_size: str, termos: str | None) -> list[dict]:
    """Usa FFmpeg Vulkan (gpu_asr.py) primeiro; cai para faster_whisper CPU só se indisponível."""
    gpu_mod = _load_gpu_asr_module()
    if gpu_mod is not None and gpu_mod.ffmpeg_has_whisper_filter():
        try:
            res = gpu_mod.transcribe_audio(
                str(wav),
                language=language,
                model_size=model_size,
                gpu_mode="auto",
                word_timestamps=True,
            )
            segs = res.get("segments") or []
            words = [
                {"txt": str(s["text"]).strip(), "ini": float(s["start"]), "fim": float(s["end"])}
                for s in segs
                if str(s.get("text", "")).strip() and float(s.get("end", 0)) > float(s.get("start", 0))
            ]
            if words:
                return words
        except Exception:
            pass

    from faster_whisper import WhisperModel

    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    pcm = subprocess.check_output(
        ["ffmpeg", "-nostdin", "-v", "error", "-i", str(wav), "-ac", "1", "-ar", "16000", "-f", "f32le", "pipe:1"]
    )
    audio = np.frombuffer(pcm, dtype="<f4")
    segments, _ = model.transcribe(
        audio,
        language=language,
        initial_prompt=termos,
        word_timestamps=True,
        condition_on_previous_text=False,
    )
    return [
        {"txt": w.word.strip(), "ini": float(w.start), "fim": float(w.end)}
        for seg in segments
        for w in (seg.words or [])
        if w.word.strip() and w.end > w.start
    ]


def get_words(args, wav: Path, duration: float) -> list[dict]:
    if args.transcricao:
        words = json.loads(args.transcricao.read_text(encoding="utf-8-sig"))
    else:
        words = _transcribe_gpu_first(wav, args.idioma, args.modelo, args.termos)

    if not isinstance(words, list) or not words:
        raise ValueError("Nenhuma palavra encontrada. Confira se a faixa contém voz ou forneça --transcricao.")

    clean: list[dict] = []
    for w in words:
        start, end = float(w["ini"]), float(w["fim"])
        if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end <= duration + 0.15):
            raise ValueError(f"Tempo de palavra fora da gravação: {w!r}")
        if clean and start < clean[-1]["ini"]:
            raise ValueError("As palavras precisam estar em ordem de gravação.")
        if start < duration:
            clean.append({"txt": str(w["txt"]).strip(), "ini": start, "fim": min(end, duration)})
    if not clean:
        raise ValueError("A transcrição está fora da gravação.")
    return clean


def voiced_ranges(samples: np.ndarray, words: list[dict], margin: float, pause: float) -> list[tuple[int, int]]:
    """Distingue voz periódica e sibilantes adjacentes de pausas longas sem cortar finais de palavras."""
    if len(samples) == 0:
        raise ValueError("Áudio vazio (0 amostras).")
    if len(samples) < WINDOW:
        return [(0, len(samples))]

    frames = np.lib.stride_tricks.sliding_window_view(samples, WINDOW)[::HOP]
    win = np.hanning(WINDOW)
    freqs = np.fft.rfftfreq(WINDOW, 1 / RATE)
    loud, periodic, centroid = [], [], []
    for offset in range(0, len(frames), 192):
        block = frames[offset : offset + 192].astype(float) / 32768
        loud.extend(10 * np.log10(np.mean(block * block, axis=1) + 1e-12))
        spectrum = np.abs(np.fft.rfft(block * win))
        centroid.extend((spectrum * freqs).sum(1) / np.maximum(spectrum.sum(1), 1e-9))
        centered = block - block.mean(axis=1, keepdims=True)
        ft = np.fft.rfft(centered, n=2 * WINDOW)
        corr = np.fft.irfft(np.abs(ft) ** 2)
        periodic.extend(corr[:, RATE // 450 : RATE // 65].max(1) / np.maximum(corr[:, 0], 1e-9))

    loud_arr = np.asarray(loud)
    gate = max(-60, min(-35, float(np.percentile(loud_arr, 95)) - 24))
    voiced = (np.asarray(periodic) > 0.43) & (loud_arr > gate)
    keep = voiced.copy()
    if voiced.any():
        last = np.maximum.accumulate(np.where(voiced, np.arange(len(voiced)), -10000))
        distance = np.arange(len(keep)) - last
        keep |= (distance < 18) & (loud_arr > gate + 5)
        near_voice = np.convolve(np.pad(voiced.astype(int), (15, 15)), np.ones(31, int), mode="valid") > 0
        keep |= near_voice & (np.asarray(centroid) > 3000) & (loud_arr > gate - 3)

    changes = np.diff(np.r_[False, keep, False].astype(int))
    ranges = [
        (int(a * HOP), min(len(samples), int(b * HOP + WINDOW - HOP)))
        for a, b in zip(np.where(changes == 1)[0], np.where(changes == -1)[0])
    ]

    pos = 0
    rescued = []
    for w in words:
        a, b = round(w["ini"] * RATE), round(w["fim"] * RATE)
        while pos < len(ranges) and ranges[pos][1] <= a:
            pos += 1
        if pos == len(ranges) or ranges[pos][0] >= b:
            rescued.append((a, b))

    merged: list[list[int]] = []
    for a, b in sorted(ranges + rescued):
        if merged and a - merged[-1][1] < round(max(pause, 2 * margin) * RATE):
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])

    if not merged:
        return [(0, len(samples))]

    pad = round(margin * RATE)
    return [(max(0, a - pad), min(len(samples), b + pad)) for a, b in merged]


def make_audio(samples: np.ndarray, ranges: list[tuple[int, int]], speed: float, output: Path) -> list[dict]:
    parts: list[dict] = []
    cursor = 0
    with wave.open(str(output), "wb") as wav:
        wav.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        for start, end in ranges:
            expected = max(1, round((end - start) / speed))
            duration = expected / RATE
            fade = min(0.003, duration / 4)
            filters = (
                f"atempo={speed},apad,atrim=end_sample={expected},"
                f"afade=t=in:d={fade},afade=t=out:st={duration - fade}:d={fade}"
            )
            args = [
                "ffmpeg", "-nostdin", "-v", "error", "-f", "s16le", "-ar", str(RATE), "-ac", "1",
                "-i", "pipe:0", "-af", filters, "-f", "s16le", "pipe:1",
            ]
            block = subprocess.run(args, input=samples[start:end].tobytes(), stdout=subprocess.PIPE, check=True).stdout
            if len(block) != 2 * expected:
                raise ValueError("A duração do trecho de voz divergiu do tempo calculado.")
            wav.writeframesraw(block)
            parts.append(
                {
                    "iniBruto": start / RATE,
                    "fimBruto": end / RATE,
                    "ini": cursor / RATE,
                    "fim": (cursor + expected) / RATE,
                    "vel": speed,
                }
            )
            cursor += expected
    return parts


def remap(stamp: float, parts: list[dict]) -> float:
    for p in parts:
        if stamp <= p["iniBruto"]:
            return p["ini"]
        if stamp < p["fimBruto"]:
            return min(p["fim"], p["ini"] + (stamp - p["iniBruto"]) / p["vel"])
    return parts[-1]["fim"]


def captions(words: list[dict], parts: list[dict], speed: float) -> tuple[list[dict], list[dict]]:
    mapped, phrases, group = [], [], []
    for i, w in enumerate(words):
        start = round(remap(w["ini"], parts), 5)
        end = round(remap(w["fim"], parts), 5)
        group.append(w["txt"])
        mapped.append({"i": i, "txt": w["txt"], "ini": start, "fim": end, "frase": len(phrases)})
        last = i + 1 == len(words)
        if last or w["txt"].endswith((".", "!", "?")) or words[i + 1]["ini"] - w["fim"] > 0.5:
            phrases.append(
                {
                    "i": len(phrases),
                    "txt": " ".join(group),
                    "ini": mapped[-len(group)]["ini"],
                    "fim": end,
                    "vel": speed,
                }
            )
            group.clear()
    return mapped, phrases


def detect_video_encoder(mode: str = "auto") -> list[str]:
    """Seleciona encoder H.264 priorizando AMD AMF, NVIDIA NVENC e Intel QSV antes de CPU libx264."""
    cpu = ["-c:v", "libx264", "-preset", "fast", "-crf", "18"]
    if mode == "cpu":
        return cpu

    candidates = [
        ["-c:v", "h264_amf", "-quality", "balanced", "-rc", "cqp", "-qp_i", "19", "-qp_p", "20"],
        ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "19", "-b:v", "0"],
        ["-c:v", "h264_qsv", "-global_quality", "20"],
    ]
    for enc in candidates:
        probe = subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=256x256", "-frames:v", "1", *enc, "-f", "null", "-"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if probe.returncode == 0:
            return enc
    return cpu


def render_picture(source: Path, video: dict, parts: list[dict], temp: Path, wav: Path, target: Path, enc_mode: str = "auto") -> str:
    cpu = ["-c:v", "libx264", "-preset", "fast", "-crf", "18"]
    encoder = detect_video_encoder(enc_mode)
    files = []
    for i, p in enumerate(parts):
        frames = round(p["fim"] * FPS) - round(p["ini"] * FPS)
        if frames <= 0:
            continue
        piece = temp / f"v{i:04}.mp4"
        filt = (
            f"setpts=(PTS-STARTPTS)/{p['vel']},fps={FPS},tpad=stop_mode=clone:stop_duration=0.2,"
            "pad=ceil(iw/2)*2:ceil(ih/2)*2,format=yuv420p"
        )
        args = [
            "-ss", f"{p['iniBruto']:.9f}", "-t", f"{p['fimBruto'] - p['iniBruto']:.9f}",
            "-i", source, "-map", f"0:{video['index']}", "-an", "-vf", filt, "-frames:v", str(frames),
        ]
        try:
            ff(*args, *encoder, piece, quiet=(encoder != cpu))
        except subprocess.CalledProcessError:
            if encoder == cpu:
                raise
            encoder = cpu
            ff(*args, *encoder, piece)
        files.append("file '" + piece.name + "'")

    manifest = temp / "partes.txt"
    manifest.write_text("\n".join(files), encoding="ascii")
    ff(
        "-f", "concat", "-safe", "1", "-i", manifest, "-i", wav,
        "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", target,
    )
    return encoder[1]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("fonte", type=Path)
    ap.add_argument("--saida", type=Path, default=Path("fala"))
    ap.add_argument("--vel", type=float, default=1.15)
    ap.add_argument("--margem", type=float, default=0.085)
    ap.add_argument("--pausa", type=float, default=0.32)
    ap.add_argument("--idioma", default="pt")
    ap.add_argument("--modelo", default="small")
    ap.add_argument("--termos")
    ap.add_argument("--transcricao", type=Path)
    ap.add_argument("--encoder", choices=["auto", "cpu"], default="auto")
    args = ap.parse_args()

    if not 1 <= args.vel <= 1.4 or not 0 <= args.margem <= 1 or not 0.1 <= args.pausa <= 10:
        ap.error("Use velocidade de 1 a 1.4, margem de 0 a 1 s e pausa de 0.1 a 10 s.")
    source, out = args.fonte.resolve(strict=True), args.saida.resolve()
    if out.exists():
        ap.error("A pasta de saída já existe. Escolha outra, por exemplo --saida fala-v2.")
    if not all(shutil.which(cmd) for cmd in ("ffmpeg", "ffprobe")):
        ap.error("Instale FFmpeg com FFprobe e reabra o terminal.")

    video = media_info(source)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".voz-") as scratch:
        temp = Path(scratch)
        ready = temp / "resultado"
        ready.mkdir()
        raw = temp / "original.wav"
        ff(
            "-i", source, "-map", "0:a:0", "-vn", "-af", "aresample=48000:first_pts=0",
            "-ac", "1", "-ar", str(RATE), "-c:a", "pcm_s16le", raw,
        )
        with wave.open(str(raw), "rb") as reader:
            samples = np.frombuffer(reader.readframes(reader.getnframes()), dtype="<i2")
        words = get_words(args, raw, len(samples) / RATE)
        ranges = voiced_ranges(samples, words, args.margem, args.pausa)
        wav = ready / "fala-tratada.wav"
        parts = make_audio(samples, ranges, args.vel, wav)
        mapped, phrases = captions(words, parts, args.vel)
        duration = round(parts[-1]["fim"], 5)
        try:
            rel_source = Path(os.path.relpath(source, out.parent)).as_posix()
        except ValueError:
            rel_source = source.as_posix()

        data = {
            "versao": 1,
            "fonte": rel_source,
            "temVideo": bool(video),
            "duracao": duration,
            "palavras": mapped,
            "frases": phrases,
            "trechos": parts,
        }
        (ready / "palavras.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        encoder = render_picture(source, video, parts, temp, wav, ready / "fala-tratada.mp4", args.encoder) if video else None
        kept = sum(b - a for a, b in ranges) / RATE
        notes = [
            "# Tratamento da fala",
            "",
            f"Gravação de {len(samples) / RATE:.2f} s. Após os cortes, {kept:.2f} s.",
            f"Ritmo de {args.vel}×. Resultado de {duration:.2f} s e {len(mapped)} palavras.",
            f"Margem de {args.margem:.3f} s. Pausa mínima de {args.pausa:.3f} s.",
        ]
        if encoder:
            notes.append(f"Imagem a {FPS} fps, codificada com {encoder}.")
        notes.extend(["", "Emendas para ouvir, no relógio da fala tratada:"])
        notes.extend(f"- {p['ini']:.2f} s" for p in parts[1:])
        if len(parts) == 1:
            notes.append("- A voz ficou em um único trecho.")
        (ready / "relatorio.md").write_text("\n".join(notes) + "\n", encoding="utf-8")
        ready.rename(out)
    print(f"Fala tratada em {out} ({duration:.2f} s).")


if __name__ == "__main__":
    main()
