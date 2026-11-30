---
name: fluxo-de-edicao
description: Studio híbrido de edição e motion graphics (/fluxo-de-edicao ou /fluxo-de-edição) integrando human-craft-frontend, EffectCraft (MCP :9877), Motlab, HyperFrames e FilmCraft (MCP :9876) em coedição ao vivo de 4 mãos. Use sempre ao planejar, montar, animar ou finalizar vídeos, documentários, reels e composições.
---

# Fluxo de Edição — Coedição IA + Toque Humano

Workflow mestre em 6 etapas para produzir vídeos com estética autoral, motion compositing preciso e timeline aberta ao vivo para retoque humano no **FilmCraft** e **EffectCraft**.

## Pré-requisito Obrigatório: `/human-craft-frontend` (Gates 1–3)

Antes de criar qualquer frame, legenda, card ou timeline:
1. Carregue e execute os **Gates 1, 2 e 3** da skill [`human-craft-frontend`](../human-craft-frontend/SKILL.md).
2. Grave o resultado em `00_estilo_e_rulebooks/DESIGN_SPEC.md` (3 adjetivos, superfície/material, máx. 2 neutros + 1 acento, tipografia, referências reais de `godly.website` / `awwwards.com` / `tympanus.net/codrops` / `lottiefiles.com` e mapa de layout).
3. Só avance para ingest e motion após o `DESIGN_SPEC.md` definido e aprovado.

## Matriz de Roteamento dos Motores

| Necessidade | Motor Principal | Saída para Timeline | Quando Preferir |
|---|---|---|---|
| **Corte NLE, multicam, cor e mix** | `FilmCraft` (`:9876`) | Projeto `.fcproj` + Master | Corte principal (`V1`), B-roll (`V2`), faixas `A1`–`A4` |
| **Motion AE-class, 3D/efeitos, keyframes** | `EffectCraft` (`:9877`) | `ProRes 4444` (canal Alfa) -> `V3` | Intro, lower-thirds complexos, câmeras/efeitos, `.ecproj` |
| **Canvas programático `renderAt(t)`, tracking, matte** | `Motlab` (`E:\ferramentas\motlab`) | Vídeo Alfa / stills -> `V3` | Tracking em vídeo real, beat-sync fino, viewer clicável |
| **Title cards HTML/SVG, mapas, listas** | `HyperFrames` | Frames / `.mp4` Alfa -> `V3` | Infográficos editoriais e tipografia web precisa |
| **Clonagem de efeito de vídeo/web** | `/motionclone` | `EffectCraft` / `Motlab` / `HyperFrames` | Replicar estilo de referência após re-skin autoral |

## Pipeline em 6 Etapas

### Etapa 0 — Scaffold & `DESIGN_SPEC`
- Rode `python E:\fluxo-de-edicao\scripts\scaffold_project.py <slug> --root E:\`.
- Preencha `00_estilo_e_rulebooks/DESIGN_SPEC.md` via `/human-craft-frontend`.

### Etapa 1 — Ingest & Transcrição em GPU
- Organize brutos em `01_ingest_bruto/` sem modificar originais.
- Transcreva em GPU Vulkan (`tools/gpu_asr.py`, `max_len=1` para timestamps por palavra) salvando `.srt`/`.json` em `02_decupagem_asr/`.

### Etapa 2 — Assets & Motion (`EffectCraft` / `Motlab` / `HyperFrames`)
- Se houver vídeo ou animação de referência externa, invoque [`/motionclone`](../motionclone/SKILL.md) para extrair timing e aplicar re-skin autoral antes de produzir.
- Exporte overlays com fundo transparente (`ProRes 4444` RGBA ou WebM VP9 alpha) para `05_assets_alfa/`.

### Etapa 3 — Montagem na Timeline (`FilmCraft`)
- Injete corte bruto (`V1`), B-roll/fotos (`V2`) e overlays com alfa (`V3`) via `filmcraft-bridge` (`127.0.0.1:9876`) ou `filmcraft-headless`.
- Base temporal exata do FilmCraft: `254_016_000_000` ticks por segundo. Detalhes em [references/craft-bridge-protocol.md](references/craft-bridge-protocol.md).

### Etapa 4 — Coedição em 4 Mãos (IA + Humano ao Vivo)
1. Inicie os dois apps em modo bridge com `powershell -ExecutionPolicy Bypass -File E:\fluxo-de-edicao\scripts\launch_studio.ps1 -App All`.
2. A IA monta blocos, cortes, marcações e keyframes via MCP (`filmcraft-bridge` e `effectcraft-bridge`).
3. O editor humano ajusta cortes finos, zoom-ins, ritmo ou efeitos direto na janela aberta — tudo é undoável e inspecionável via `doc_inspect` e `sequence_inspect`.

### Etapa 5 — Áudio (`-14 LUFS`) & Breakdown QA
- Normalize mix final seguindo [references/audio-and-qa-gates.md](references/audio-and-qa-gates.md) (`-14 LUFS` integrados, `-1.5 dBTP`, ducking `sidechaincompress`).
- Rode render de conferência (`render_preview` / FFprobe + Breakdown Sheet HTML) antes de declarar conclusão.
