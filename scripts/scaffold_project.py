#!/usr/bin/env python3
"""Cria a árvore padrão de diretórios e especificações para projetos do Fluxo de Edição."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

FILMCRAFT_TICKS_PER_SECOND = 254_016_000_000
VALID_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")

PROJECT_SUBDIRS = [
    "00_estilo_e_rulebooks",
    "01_ingest_bruto",
    "02_decupagem_asr",
    "03_motlab_sketches",
    "04_effectcraft_comps",
    "05_assets_alfa",
    "06_timeline_filmcraft",
    "07_audio_mix",
    "08_master_final",
]

DESIGN_SPEC_TEMPLATE = """# DESIGN_SPEC — {project_name}

> Preencha via `/human-craft-frontend` (Gates 1 a 3) ANTES de abrir EffectCraft, Motlab ou FilmCraft.

## Gate 1 — Feeling & Opinião Estética
- **3 Adjetivos:** (ex: Tátil, Documental, Contraste Frio)
- **Superfície / Material:** (ex: Papel algodão 300g, granulação 35mm sutil)
- **Paleta (máx. 2 neutros + 1 acento):**
  - Neutro base: `#111214`
  - Neutro texto/papel: `#F2EFE9`
  - Acento único: `#D97706`
- **Tipografia:** Display + Corpo + Monoespaço

## Gate 2 — Referências Reais (URLs)
- Referência 1:
- Referência 2:

## Gate 2B — Raio-X de Referência (Style Card & Anti-Slop)
- **Cortes / Ritmo (`cuts.json`):** (cortes/min, duração média/mín/máx de plano)
- **Paleta Real (`colors.json`):** (cores dominantes + acentos saturados)
- **Unidade Proporcional:** `--u: calc(H / 1080)` (1u = 1px em 1080p)
- **Signature Moves (máx. 3):**
  1.
  2.
  3.
- **O Que Este Projeto NUNCA Faz:** (regras negativas anti-slop)

## Gate 3 — Mapa de Layout & Tracks
- `V1`: Corte principal / A-roll
- `V2`: B-roll / Fotos / Documentos
- `V3`: Overlays Alfa (`ProRes 4444` vindo do EffectCraft / Motlab / HyperFrames / `editorial-16x9.html`)
- `A1`: Diálogo / Narração (`-16 LUFS` alvo individual, sidechain master)
- `A2`: Som ambiente / Vídeo original
- `A3`: Música / Trilha (`ducking -12 dB` sob fala, por tramos dramáticos)
- `A4`: SFX procedurais (`earshot-audio` / papel / whoosh — zero repetição consecutiva)

## Gate 4 — Formato, Macro-Ritmo & Recortes (`16:9` / Long-Form)
- **Aspecto & Duração:** `16:9` (`1920x1080`, padrão long-form) ou `9:16` (`1080x1920`, curto)
- **Macro-Ritmo:** Hook (0–45 s, 1,5–2,8 s/ideia) -> Corpo (4–8 s/plano com respiro) -> Abertura de capítulo / Clímax (alta densidade) -> Fecho
- **Polaridade por Ato:** Claro (`#F2EFE9`: arquivo/prova/explicação) vs. Escuro (`#111214`: pergunta/segredo/nome-chave/revelação)
- **Recortes & Grounding:** validar cutouts com `cutout_qa.py --require-grounded` (sujeito ancorado na borda inferior, zero halo/buraco)
- **Anti-duplicação:** ativar `suprimirLegenda: true` ou `ocultarComCamadas: true` sempre que houver tipografia cinética em `V3`
- **Curva Sonora (tramos):** Problema (`pulso`) -> Segredo (queda grave) -> Pergunta (`silencio`) -> Revelação (`tema` + *riser*) -> Nome-chave (1 impacto único) -> Pedido (retorno)
"""


def validate_project_name(name: str) -> str:
    """Valida slug seguro de projeto, bloqueando vazios, espaços e path traversal."""
    if not isinstance(name, str) or not name:
        raise ValueError("Nome do projeto não pode ser vazio.")
    if "/" in name or "\\" in name or ".." in name:
        raise ValueError(f"Nome inválido (separadores ou '..' proibidos): {name!r}")
    if not VALID_NAME_RE.match(name):
        raise ValueError(
            f"Nome inválido: {name!r}. Use apenas letras, números, '-' ou '_' (começando por letra/número)."
        )
    return name


def resolve_project_dir(root: Path, name: str) -> Path:
    """Resolve diretório do projeto garantindo confinamento estrito sob root."""
    safe_name = validate_project_name(name)
    resolved_root = root.resolve()
    target = (resolved_root / safe_name).resolve()
    try:
        target.relative_to(resolved_root)
    except ValueError as exc:
        raise ValueError(f"Diretório alvo escapou de {resolved_root}: {target}") from exc
    return target


def build_manifest(project_name: str, fps: int = 30, width: int = 1920, height: int = 1080) -> dict[str, Any]:
    """Gera manifesto estrutural compatível com FilmCraft e EffectCraft."""
    if fps <= 0 or width <= 0 or height <= 0:
        raise ValueError("fps, width e height devem ser inteiros positivos.")
    return {
        "schema": "fluxo-de-edicao/v1",
        "project": project_name,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "video": {
            "width": width,
            "height": height,
            "fps": fps,
            "filmcraft_ticks_per_second": FILMCRAFT_TICKS_PER_SECOND,
            "ticks_per_frame": FILMCRAFT_TICKS_PER_SECOND // fps,
        },
        "audio": {
            "sample_rate": 48000,
            "target_lufs": -14.0,
            "true_peak_db": -1.5,
        },
        "bridges": {
            "filmcraft_port": 9876,
            "effectcraft_port": 9877,
        },
        "directories": list(PROJECT_SUBDIRS),
    }


def scaffold_project(
    name: str,
    root: Path,
    fps: int = 30,
    width: int = 1920,
    height: int = 1080,
    force: bool = False,
) -> dict[str, Any]:
    """Cria pastas padrão, DESIGN_SPEC.md e project_manifest.json."""
    target = resolve_project_dir(root, name)
    created_dirs: list[str] = []

    target.mkdir(parents=True, exist_ok=True)
    for rel in PROJECT_SUBDIRS:
        sub = target / rel
        if not sub.exists():
            created_dirs.append(rel)
        sub.mkdir(parents=True, exist_ok=True)

    spec_path = target / "00_estilo_e_rulebooks" / "DESIGN_SPEC.md"
    if force or not spec_path.exists():
        spec_path.write_text(DESIGN_SPEC_TEMPLATE.format(project_name=name), encoding="utf-8")

    manifest_path = target / "project_manifest.json"
    manifest = build_manifest(name, fps=fps, width=width, height=height)
    if force or not manifest_path.exists():
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    return {
        "project_dir": str(target),
        "created_dirs": created_dirs,
        "design_spec": str(spec_path),
        "manifest": str(manifest_path),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Inicializa estrutura padrão de projeto audiovisual Fluxo de Edição.")
    parser.add_argument("name", help="Slug do projeto (ex: minidoc_empresa_2026).")
    parser.add_argument("--root", type=Path, default=Path("E:/"), help="Diretório pai onde o projeto será criado.")
    parser.add_argument("--fps", type=int, default=30, help="Taxa de quadros alvo (padrão: 30).")
    parser.add_argument("--width", type=int, default=1920, help="Largura do frame (padrão: 1920).")
    parser.add_argument("--height", type=int, default=1080, help="Altura do frame (padrão: 1080).")
    parser.add_argument("--force", action="store_true", help="Sobrescreve DESIGN_SPEC.md e project_manifest.json.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    summary = scaffold_project(
        name=args.name,
        root=args.root,
        fps=args.fps,
        width=args.width,
        height=args.height,
        force=args.force,
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
