#!/usr/bin/env python3
"""Extrai camadas de um PSD (via psd-tools) ou pasta de PNGs RGBA para colagem 2.5D com window.quadro(t)."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path
from typing import Any

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))
import cutout_qa  # noqa: E402

SAFE_SLUG_RE = re.compile(r"[^a-z0-9]+")


def slugify_layer_name(name: str, index: int) -> str:
    cleaned = SAFE_SLUG_RE.sub("_", name.strip().lower()).strip("_")
    return cleaned or f"layer_{index:02d}"


def infer_layer_role(name: str, z_index: int, total: int, cov_w: float, cov_h: float) -> str:
    """Classifica papel da camada por convenção de nome e cobertura."""
    low = name.lower()
    if any(tok in low for tok in ("bg_", "fundo", "background", "papel", "paper", "ceu", "sky")):
        return "background"
    if any(tok in low for tok in ("fg_", "frente", "foreground", "folha", "leaf", "ramo", "plant")):
        return "foreground"
    if any(tok in low for tok in ("txt_", "texto", "text", "titulo", "title", "logo")):
        return "text"
    if any(tok in low for tok in ("fx_", "glow", "brilho", "spark", "grain", "overlay", "luz")):
        return "fx"
    if any(tok in low for tok in ("rosto", "face", "retrato", "portrait", "sujeito", "subject", "pessoa")):
        return "subject"
    if z_index == 0 and cov_w >= 0.9 and cov_h >= 0.9:
        return "background"
    if total >= 4 and z_index >= total - 1:
        return "foreground"
    return "midground"


def assign_depth(role: str, z_index: int, total: int) -> float:
    """Define fator de paralaxe 2.5D (menor = mais distante, maior = primeiro plano)."""
    if role == "background":
        return 0.12
    if role == "text":
        return 0.85
    if role == "fx":
        return 1.35
    if role == "foreground":
        return 1.65
    if role == "subject":
        return 0.95
    span = max(1, total - 1)
    return round(0.45 + 0.9 * (z_index / span), 3)


def _overlap_ratio(inner_bbox: list[int], outer_bbox: list[int]) -> float:
    """Fração da área de inner_bbox coberta por outer_bbox."""
    ix0, iy0, ix1, iy1 = inner_bbox
    ox0, oy0, ox1, oy1 = outer_bbox
    inter_w = max(0, min(ix1, ox1) - max(ix0, ox0))
    inter_h = max(0, min(iy1, oy1) - max(iy0, oy0))
    inner_area = max(1, (ix1 - ix0) * (iy1 - iy0))
    return (inter_w * inter_h) / inner_area


def detect_occlusions(layers: list[dict[str, Any]], threshold: float = 0.15) -> list[dict[str, Any]]:
    """Detecta camadas à frente (Z maior) cobrindo rostos/sujeitos acima do limite."""
    warnings: list[dict[str, Any]] = []
    for idx, base in enumerate(layers):
        if base["role"] != "subject":
            continue
        for top in layers[idx + 1 :]:
            if top["role"] in ("background", "text", "fx"):
                continue
            ratio = _overlap_ratio(base["bbox"], top["bbox"])
            if ratio >= threshold:
                warnings.append(
                    {
                        "subject": base["name"],
                        "occluded_by": top["name"],
                        "overlap_ratio": round(ratio, 3),
                        "suggestion": (
                            f"Ajuste offset/escala de '{top['name']}' ou reduza Z-order para não cobrir '{base['name']}'."
                        ),
                    }
                )
    return warnings


def _crop_and_record_image(
    img: Image.Image,
    *,
    name: str,
    z_index: int,
    total: int,
    canvas_w: int,
    canvas_h: int,
    out_layers_dir: Path,
    opacity: float = 1.0,
    blend_mode: str = "normal",
    offset_x: int = 0,
    offset_y: int = 0,
) -> dict[str, Any] | None:
    rgba = img.convert("RGBA")
    alpha_bbox = rgba.getchannel("A").getbbox()
    if alpha_bbox is None:
        return None
    lx0, ly0, lx1, ly1 = alpha_bbox
    cropped = rgba.crop((lx0, ly0, lx1, ly1))
    slug = slugify_layer_name(name, z_index)
    filename = f"{z_index:02d}_{slug}.png"
    dst = out_layers_dir / filename
    cropped.save(dst)

    gx0 = offset_x + lx0
    gy0 = offset_y + ly0
    gx1 = gx0 + cropped.width
    gy1 = gy0 + cropped.height
    cov_w = cropped.width / max(1, canvas_w)
    cov_h = cropped.height / max(1, canvas_h)
    role = infer_layer_role(name, z_index, total, cov_w, cov_h)
    depth = assign_depth(role, z_index, total)

    qa = None
    if role != "background":
        qa_res = cutout_qa.inspect_cutout_image(cropped, require_grounded=False)
        qa = {
            "ok": qa_res["ok"],
            "has_alpha": qa_res["has_alpha"],
            "bottom_grounded": qa_res["bottom_grounded"],
            "edge_halo_ratio": qa_res["edge_halo_ratio"],
            "interior_hole_ratio": qa_res["interior_hole_ratio"],
            "issues": qa_res["issues"],
        }

    return {
        "id": f"{z_index:02d}_{slug}",
        "name": name,
        "z": z_index,
        "file": f"layers/{filename}",
        "bbox": [gx0, gy0, gx1, gy1],
        "size": [cropped.width, cropped.height],
        "opacity": round(max(0.0, min(1.0, opacity)), 3),
        "blend_mode": blend_mode,
        "role": role,
        "depth": depth,
        "qa": qa,
    }


def _extract_from_psd(psd_path: Path, out_layers_dir: Path) -> tuple[int, int, list[dict[str, Any]]]:
    try:
        from psd_tools import PSDImage  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "Leitura de .psd requer 'psd-tools'. Instale com: pip install psd-tools"
        ) from exc

    psd = PSDImage.open(psd_path)
    canvas_w, canvas_h = int(psd.width), int(psd.height)
    visible_layers = [layer for layer in psd.descendants() if layer.is_visible() and not layer.is_group()]
    total = len(visible_layers)
    records: list[dict[str, Any]] = []
    for z_idx, layer in enumerate(visible_layers):
        rendered = layer.composite()
        if rendered is None:
            continue
        rec = _crop_and_record_image(
            rendered,
            name=layer.name or f"layer_{z_idx:02d}",
            z_index=z_idx,
            total=total,
            canvas_w=canvas_w,
            canvas_h=canvas_h,
            out_layers_dir=out_layers_dir,
            opacity=(layer.opacity / 255.0) if layer.opacity is not None else 1.0,
            blend_mode=str(getattr(layer.blend_mode, "name", "normal")).lower(),
            offset_x=int(layer.left),
            offset_y=int(layer.top),
        )
        if rec is not None:
            records.append(rec)
    return canvas_w, canvas_h, records


def _extract_from_png_dir(
    png_dir: Path,
    out_layers_dir: Path,
    *,
    canvas_width: int | None = None,
    canvas_height: int | None = None,
) -> tuple[int, int, list[dict[str, Any]]]:
    pngs = sorted(p for p in png_dir.iterdir() if p.is_file() and p.suffix.lower() in (".png", ".webp"))
    if not pngs:
        raise ValueError(f"Nenhuma camada PNG/WebP encontrada em {png_dir}")

    meta_file = png_dir / "layers.json"
    overrides: dict[str, dict[str, Any]] = {}
    if meta_file.is_file():
        loaded = json.loads(meta_file.read_text(encoding="utf-8-sig"))
        if isinstance(loaded, dict):
            overrides = loaded

    with Image.open(pngs[0]) as first_img:
        cw = int(canvas_width or first_img.width)
        ch = int(canvas_height or first_img.height)

    total = len(pngs)
    records: list[dict[str, Any]] = []
    for z_idx, p in enumerate(pngs):
        ov = overrides.get(p.name, overrides.get(p.stem, {}))
        with Image.open(p) as im:
            rec = _crop_and_record_image(
                im,
                name=str(ov.get("name", p.stem)),
                z_index=z_idx,
                total=total,
                canvas_w=cw,
                canvas_h=ch,
                out_layers_dir=out_layers_dir,
                opacity=float(ov.get("opacity", 1.0)),
                blend_mode=str(ov.get("blend_mode", "normal")),
                offset_x=int(ov.get("x", 0)),
                offset_y=int(ov.get("y", 0)),
            )
            if rec is not None:
                if "role" in ov:
                    rec["role"] = str(ov["role"])
                if "depth" in ov:
                    rec["depth"] = float(ov["depth"])
                records.append(rec)
    return cw, ch, records


def render_collage_html(manifest: dict[str, Any], *, duration: float = 4.0) -> str:
    """Gera cena HTML 2.5D determinística (window.quadro(t)) com paralaxe e rampas de velocidade."""
    cw, ch = manifest["canvas"]["width"], manifest["canvas"]["height"]
    safe_title = html.escape(manifest.get("source_name", "Colagem 2.5D"))
    manifest_json = json.dumps(manifest, ensure_ascii=False)
    return f"""<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8" />
  <title>{safe_title} — Colagem 2.5D (window.quadro)</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: 100%; height: 100%; overflow: hidden;
      background: #f2efe9;
    }}
    .stage {{
      position: relative; width: 100vw; height: 100vh; overflow: hidden;
      background: #111214;
    }}
    .camera {{
      position: absolute; inset: 0;
      transform-origin: 50% 50%;
      will-change: transform;
    }}
    .layer {{
      position: absolute;
      transform-origin: 50% 50%;
      pointer-events: none;
      will-change: transform, opacity, filter;
    }}
    .layer.has-shadow {{
      filter: drop-shadow(0 14px 28px rgba(0, 0, 0, 0.28));
    }}
  </style>
</head>
<body>
  <div id="stage" class="stage">
    <div id="camera" class="camera"></div>
  </div>
  <script>
    const MANIFEST = {manifest_json};
    const DEFAULT_CFG = {{
      duration: {duration},
      rampCurve: "easeInOutQuart", // "easeOutExpo" | "easeInOutQuart" | "rampPeak"
      parallaxAmp: 28,             // px de deslocamento relativo no canvas de origem
      entryOffsetPx: 42,           // entrada sutil com rampa de velocidade (evita linear)
      zoomPush: 0.055,             // aproximação 2.5D ao longo da cena
      highlightLayer: null,        // ex.: "rosto_bela" ou "beija_flor" (destaca e suaviza demais)
      hideLayers: [],              // ex.: ["fg_folha"] para remover oclusão sem reexportar PSD
      offsets: {{}},                 // ex.: {{"fg_folha": {{"x": -120, "y": 40, "scale": 0.9}}}}
      transparentBg: false
    }};

    const clamp01 = v => Math.max(0, Math.min(1, v));
    const CURVES = {{
      easeOutExpo: x => {{
        const t = clamp01(x);
        return t === 1 ? 1 : 1 - Math.pow(2, -10 * t);
      }},
      easeInOutQuart: x => {{
        const t = clamp01(x);
        return t < 0.5 ? 8 * t * t * t * t : 1 - Math.pow(-2 * t + 2, 4) / 2;
      }},
      // Curva de rampa de velocidade (tipo AE speed graph): arranca rápido, segura no meio e fecha suave
      rampPeak: x => {{
        const t = clamp01(x);
        return t < 0.35
          ? 0.72 * (1 - Math.pow(1 - t / 0.35, 3))
          : 0.72 + 0.28 * (1 - Math.pow(1 - (t - 0.35) / 0.65, 2));
      }}
    }};

    const camera = document.getElementById("camera");
    const stage = document.getElementById("stage");
    let els = [];

    function buildLayers() {{
      const cfg = Object.assign({{}}, DEFAULT_CFG, window.COLLAGE_CONFIG || {{}});
      stage.style.background = cfg.transparentBg ? "transparent" : "#111214";
      camera.innerHTML = "";
      const sx = (window.innerWidth || {cw}) / MANIFEST.canvas.width;
      const sy = (window.innerHeight || {ch}) / MANIFEST.canvas.height;
      const fitScale = Math.max(sx, sy);
      const padX = ((window.innerWidth || {cw}) - MANIFEST.canvas.width * fitScale) / 2;
      const padY = ((window.innerHeight || {ch}) - MANIFEST.canvas.height * fitScale) / 2;

      els = MANIFEST.layers.map((layer, idx) => {{
        const img = document.createElement("img");
        img.src = layer.file;
        img.alt = layer.name;
        img.className = "layer" + (layer.role !== "background" ? " has-shadow" : "");
        const [x0, y0, x1, y1] = layer.bbox;
        const w = (x1 - x0) * fitScale;
        const h = (y1 - y0) * fitScale;
        const ov = (cfg.offsets && (cfg.offsets[layer.name] || cfg.offsets[layer.id])) || {{}};
        const left = padX + (x0 + (ov.x || 0)) * fitScale;
        const top = padY + (y0 + (ov.y || 0)) * fitScale;
        img.style.left = `${{left}}px`;
        img.style.top = `${{top}}px`;
        img.style.width = `${{w}}px`;
        img.style.height = `${{h}}px`;
        img.style.zIndex = String(ov.z ?? (idx + 1));
        camera.appendChild(img);
        return {{ img, layer, ov, fitScale, idx }};
      }});
      return cfg;
    }}

    let activeCfg = buildLayers();

    window.setCollageConfig = function setCollageConfig(partial) {{
      window.COLLAGE_CONFIG = Object.assign({{}}, window.COLLAGE_CONFIG || {{}}, partial || {{}});
      activeCfg = buildLayers();
    }};

    window.quadro = function quadro(tRaw) {{
      const t = Math.max(0, Number(tRaw) || 0);
      const cfg = activeCfg;
      const dur = Math.max(0.2, Number(cfg.duration) || 4.0);
      const norm = clamp01(t / dur);
      const curve = CURVES[cfg.rampCurve] || CURVES.easeInOutQuart;
      const eased = curve(norm);

      // Movimento global de câmera + micro-respiro determinístico
      const camScale = 1.02 + cfg.zoomPush * eased;
      const panX = Math.sin(t * 0.72) * 8;
      const panY = Math.cos(t * 0.56) * 5;
      camera.style.transform = `translate3d(${{panX.toFixed(2)}}px, ${{panY.toFixed(2)}}px, 0) scale(${{camScale.toFixed(4)}})`;

      els.forEach(({{ img, layer, ov, fitScale, idx }}) => {{
        const hidden = (cfg.hideLayers || []).includes(layer.name) || (cfg.hideLayers || []).includes(layer.id);
        if (hidden) {{
          img.style.opacity = "0";
          return;
        }}
        const d = Number(layer.depth) || 1.0;
        const enterDelay = Math.min(0.45, idx * 0.06);
        const enterP = CURVES.easeOutExpo((t - enterDelay) / 0.55);
        const driftX = Math.sin(t * (0.65 + d * 0.12) + idx) * cfg.parallaxAmp * d * 0.25 * fitScale;
        const driftY = (1 - enterP) * cfg.entryOffsetPx * d * 0.45 * fitScale + Math.cos(t * 0.52 + idx) * 4 * d * fitScale;
        const isHero = cfg.highlightLayer && (layer.name === cfg.highlightLayer || layer.id === cfg.highlightLayer);
        const dimOthers = Boolean(cfg.highlightLayer) && !isHero && layer.role !== "background";
        const heroBoost = isHero ? 1.06 : 1.0;
        const sc = (ov.scale || 1.0) * (1.0 + (d - 0.5) * 0.025 * eased) * heroBoost;

        img.style.opacity = (layer.opacity * enterP * (dimOthers ? 0.55 : 1.0)).toFixed(3);
        img.style.transform = `translate3d(${{driftX.toFixed(2)}}px, ${{driftY.toFixed(2)}}px, 0) scale(${{sc.toFixed(4)}})`;
        if (dimOthers) {{
          img.style.filter = "blur(2.4px) saturate(0.75) drop-shadow(0 12px 24px rgba(0,0,0,0.22))";
        }} else if (layer.role !== "background") {{
          img.style.filter = "drop-shadow(0 14px 28px rgba(0,0,0,0.30))";
        }} else {{
          img.style.filter = "none";
        }}
      }});
    }};

    window.quadro(0);
  </script>
</body>
</html>
"""


def build_collage_package(
    source: Path,
    out_dir: Path,
    *,
    duration: float = 4.0,
    occlusion_threshold: float = 0.15,
    canvas_width: int | None = None,
    canvas_height: int | None = None,
) -> dict[str, Any]:
    """Processa PSD ou diretório de PNGs e gera layers/, collage_manifest.json e collage_scene.html."""
    if not source.exists():
        raise FileNotFoundError(f"Fonte não encontrada: {source}")
    if duration <= 0:
        raise ValueError("duration deve ser positivo.")
    if not 0.0 < occlusion_threshold <= 1.0:
        raise ValueError("occlusion_threshold deve estar entre (0, 1].")

    out_layers = out_dir / "layers"
    out_layers.mkdir(parents=True, exist_ok=True)

    if source.is_file() and source.suffix.lower() == ".psd":
        cw, ch, layers = _extract_from_psd(source, out_layers)
    elif source.is_dir():
        cw, ch, layers = _extract_from_png_dir(
            source,
            out_layers,
            canvas_width=canvas_width,
            canvas_height=canvas_height,
        )
    else:
        raise ValueError("Informe um arquivo .psd ou um diretório contendo camadas PNG/WebP.")

    occlusions = detect_occlusions(layers, threshold=occlusion_threshold)
    manifest: dict[str, Any] = {
        "schema": "fluxo-de-edicao/collage-25d/v1",
        "source": str(source),
        "source_name": source.name,
        "canvas": {"width": cw, "height": ch},
        "layer_count": len(layers),
        "layers": layers,
        "occlusion_warnings": occlusions,
    }
    manifest_path = out_dir / "collage_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    scene_path = out_dir / "collage_scene.html"
    scene_path.write_text(render_collage_html(manifest, duration=duration), encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fonte", type=Path, help="Arquivo .psd ou pasta com camadas PNG/WebP (ordem alfabética Z).")
    parser.add_argument("--out-dir", type=Path, required=True, help="Diretório de saída do pacote 2.5D.")
    parser.add_argument("--duration", type=float, default=4.0, help="Duração padrão da cena HTML (s).")
    parser.add_argument("--occlusion-threshold", type=float, default=0.15, help="Limite de sobreposição sobre rostos.")
    parser.add_argument("--width", type=int, default=None, help="Largura manual do canvas (somente para pasta PNG).")
    parser.add_argument("--height", type=int, default=None, help="Altura manual do canvas (somente para pasta PNG).")
    args = parser.parse_args()

    manifest = build_collage_package(
        args.fonte,
        args.out_dir,
        duration=args.duration,
        occlusion_threshold=args.occlusion_threshold,
        canvas_width=args.width,
        canvas_height=args.height,
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
