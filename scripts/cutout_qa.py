#!/usr/bin/env python3
"""Validador objetivo de recortes (cutouts) com canal alfa: grounding, halo e buracos internos."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from collections import deque
from pathlib import Path
from typing import Any

from PIL import Image

VIDEO_EXTENSIONS = {".mov", ".mp4", ".webm", ".mkv", ".avi"}


def _extract_video_frame(video_path: Path, timestamp_sec: float | None, tmp_dir: Path) -> Path:
    """Extrai um frame RGBA PNG de um vídeo com canal alfa para inspeção."""
    if timestamp_sec is None:
        probe = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=nw=1:nk=1",
                str(video_path),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        duration = float(probe.stdout.strip())
        timestamp_sec = max(0.0, duration * 0.5)
    out_png = tmp_dir / "frame.png"
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-ss",
            f"{timestamp_sec:.3f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-pix_fmt",
            "rgba",
            str(out_png),
        ],
        check=True,
    )
    if not out_png.is_file():
        raise RuntimeError(f"Falha ao extrair frame de {video_path}")
    return out_png


def _get_pixels(image: Image.Image) -> list[Any]:
    """Compatível com Pillow 12+/14+ (get_flattened_data) e versões anteriores (getdata)."""
    getter = getattr(image, "get_flattened_data", None)
    return list(getter() if getter is not None else image.getdata())


def _compute_interior_hole_ratio(alpha_img: Image.Image, opaque_threshold: int = 180) -> float:
    """Estima fração de pixels transparentes presos dentro da silhueta via flood-fill da borda."""
    max_side = 256
    w, h = alpha_img.size
    if max(w, h) > max_side:
        scale = max_side / max(w, h)
        small = alpha_img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.NEAREST)
    else:
        small = alpha_img

    sw, sh = small.size
    data = _get_pixels(small)
    opaque = [a >= opaque_threshold for a in data]
    exterior = [False] * (sw * sh)
    queue: deque[int] = deque()

    def try_seed(idx: int) -> None:
        if not opaque[idx] and not exterior[idx]:
            exterior[idx] = True
            queue.append(idx)

    for x in range(sw):
        try_seed(x)
        try_seed((sh - 1) * sw + x)
    for y in range(sh):
        try_seed(y * sw)
        try_seed(y * sw + (sw - 1))

    while queue:
        idx = queue.popleft()
        x = idx % sw
        y = idx // sw
        if x > 0:
            try_seed(idx - 1)
        if x + 1 < sw:
            try_seed(idx + 1)
        if y > 0:
            try_seed(idx - sw)
        if y + 1 < sh:
            try_seed(idx + sw)

    opaque_count = sum(1 for flag in opaque if flag)
    if opaque_count == 0:
        return 0.0
    hole_count = sum(1 for i in range(sw * sh) if not opaque[i] and not exterior[i])
    return hole_count / (opaque_count + hole_count)


def inspect_cutout_image(
    img: Image.Image,
    *,
    require_grounded: bool = False,
    bottom_tolerance_px: int | None = None,
    max_halo_ratio: float = 0.35,
    max_hole_ratio: float = 0.02,
) -> dict[str, Any]:
    """Analisa uma imagem PIL e retorna métricas objetivas de qualidade de recorte."""
    if not 0.0 <= max_halo_ratio <= 1.0:
        raise ValueError("max_halo_ratio deve estar entre 0 e 1.")
    if not 0.0 <= max_hole_ratio <= 1.0:
        raise ValueError("max_hole_ratio deve estar entre 0 e 1.")

    rgba = img.convert("RGBA")
    w, h = rgba.size
    if w <= 0 or h <= 0:
        raise ValueError("Imagem com dimensões inválidas.")

    raw_has_alpha = img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info
    alpha_band = rgba.getchannel("A")
    rgba_pixels = _get_pixels(rgba)

    opaque_count = 0
    transparent_count = 0
    semi_count = 0
    bright_halo_count = 0
    x0, y0, x1, y1 = w, h, -1, -1

    for idx, (r, g, b, a) in enumerate(rgba_pixels):
        if a <= 20:
            transparent_count += 1
        elif a >= 200:
            opaque_count += 1
        else:
            semi_count += 1
            luma = 0.2126 * r + 0.7152 * g + 0.0722 * b
            sat_delta = max(r, g, b) - min(r, g, b)
            if luma >= 210 and sat_delta <= 35:
                bright_halo_count += 1

        if a >= 20:
            px = idx % w
            py = idx // w
            if px < x0:
                x0 = px
            if py < y0:
                y0 = py
            if px > x1:
                x1 = px
            if py > y1:
                y1 = py

    has_real_alpha = raw_has_alpha and opaque_count > 0 and transparent_count > 0
    issues: list[str] = []
    if not raw_has_alpha:
        issues.append("Imagem não possui canal alfa (use PNG/WebP RGBA ou MOV com alfa).")
    elif opaque_count == 0:
        issues.append("Imagem totalmente transparente (sem sujeito).")
    elif transparent_count == 0:
        issues.append("Canal alfa 100% opaco (recorte não aplicado).")

    if x1 < 0:
        return {
            "ok": False,
            "width": w,
            "height": h,
            "has_alpha": has_real_alpha,
            "bbox": None,
            "bottom_gap_px": h,
            "bottom_grounded": False,
            "edge_halo_ratio": 0.0,
            "interior_hole_ratio": 0.0,
            "aspect_coverage": {"width": 0.0, "height": 0.0},
            "recommended_layout": "center-title",
            "issues": issues,
        }

    tol = bottom_tolerance_px if bottom_tolerance_px is not None else max(4, int(h * 0.015))
    bottom_gap_px = (h - 1) - y1
    bottom_grounded = bottom_gap_px <= tol
    if require_grounded and not bottom_grounded:
        issues.append(
            f"Recorte flutuando: faixa vazia inferior de {bottom_gap_px}px (tolerância {tol}px)."
        )

    edge_halo_ratio = (bright_halo_count / semi_count) if semi_count > 0 else 0.0
    if has_real_alpha and semi_count >= 25 and edge_halo_ratio > max_halo_ratio:
        issues.append(
            f"Possível halo claro nas bordas ({edge_halo_ratio:.1%} > limite {max_halo_ratio:.1%})."
        )

    hole_ratio = _compute_interior_hole_ratio(alpha_band) if has_real_alpha else 0.0
    if has_real_alpha and hole_ratio > max_hole_ratio:
        issues.append(
            f"Buracos internos detectados na silhueta ({hole_ratio:.2%} > limite {max_hole_ratio:.2%})."
        )

    cov_w = round((x1 - x0 + 1) / w, 4)
    cov_h = round((y1 - y0 + 1) / h, 4)
    center_x = ((x0 + x1) / 2.0) / w
    if center_x < 0.42:
        layout = "split-left"
    elif center_x > 0.58:
        layout = "split-right"
    else:
        layout = "center-title" if cov_w > 0.65 else "split-left"

    return {
        "ok": len(issues) == 0,
        "width": w,
        "height": h,
        "has_alpha": has_real_alpha,
        "bbox": [x0, y0, x1, y1],
        "bottom_gap_px": bottom_gap_px,
        "bottom_tolerance_px": tol,
        "bottom_grounded": bottom_grounded,
        "edge_halo_ratio": round(edge_halo_ratio, 4),
        "interior_hole_ratio": round(hole_ratio, 4),
        "aspect_coverage": {"width": cov_w, "height": cov_h},
        "recommended_layout": layout,
        "issues": issues,
    }


def inspect_cutout_path(
    path: Path,
    *,
    timestamp_sec: float | None = None,
    require_grounded: bool = False,
    bottom_tolerance_px: int | None = None,
    max_halo_ratio: float = 0.35,
    max_hole_ratio: float = 0.02,
) -> dict[str, Any]:
    """Carrega imagem ou frame de vídeo com canal alfa e executa inspeção de recorte."""
    if not path.is_file():
        raise FileNotFoundError(f"Arquivo não encontrado: {path}")

    if path.suffix.lower() in VIDEO_EXTENSIONS:
        with tempfile.TemporaryDirectory() as tmp:
            frame_png = _extract_video_frame(path, timestamp_sec, Path(tmp))
            with Image.open(frame_png) as img:
                result = inspect_cutout_image(
                    img,
                    require_grounded=require_grounded,
                    bottom_tolerance_px=bottom_tolerance_px,
                    max_halo_ratio=max_halo_ratio,
                    max_hole_ratio=max_hole_ratio,
                )
    else:
        with Image.open(path) as img:
            result = inspect_cutout_image(
                img,
                require_grounded=require_grounded,
                bottom_tolerance_px=bottom_tolerance_px,
                max_halo_ratio=max_halo_ratio,
                max_hole_ratio=max_hole_ratio,
            )

    result["file"] = str(path)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arquivo", type=Path, help="Imagem (PNG/WebP) ou vídeo com canal alfa.")
    parser.add_argument("--time", type=float, default=None, help="Segundo para extrair frame de vídeo.")
    parser.add_argument("--require-grounded", action="store_true", help="Falha se o recorte não tocar a base.")
    parser.add_argument("--bottom-tolerance", type=int, default=None, help="Tolerância em pixels até a borda inferior.")
    parser.add_argument("--max-halo-ratio", type=float, default=0.35, help="Limite de borda semi-transparente clara.")
    parser.add_argument("--max-hole-ratio", type=float, default=0.02, help="Limite de buracos internos na silhueta.")
    args = parser.parse_args()

    report = inspect_cutout_path(
        args.arquivo,
        timestamp_sec=args.time,
        require_grounded=args.require_grounded,
        bottom_tolerance_px=args.bottom_tolerance,
        max_halo_ratio=args.max_halo_ratio,
        max_hole_ratio=args.max_hole_ratio,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
