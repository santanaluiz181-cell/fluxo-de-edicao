---
name: motionclone
description: Clonagem e recriação autoral de motion graphics (/motionclone) combinando /watch-video (GPU), /reanimate (captura e curvas), /human-craft-frontend (re-skin original) e reconstrução em EffectCraft, Motlab ou HyperFrames para entrega com alfa na track V3 do FilmCraft.
---

# MotionClone — Decupagem, Re-skin Autoral e Reconstrução

Transforma qualquer vídeo de referência (Instagram Reels, YouTube, captura local) ou animação web em uma versão original construída de forma programática ou compositada em `EffectCraft`, `Motlab` ou `HyperFrames`, pronta para sobreposição na track `V3` do `FilmCraft`.

## Fluxo Obrigatório em 6 Passos

### Passo 1 — Ingestão Multimodal da Referência
- **Vídeo (MP4, Reels, YouTube):** execute `/watch-video` em GPU (`tools/watch_video.py --gpu auto --ocr-dml --transcribe`) para extrair frames-chave, texto na tela (OCR) e áudio transcrito em milissegundos.
- **Página Web / UI animada:** execute os scripts da skill [`reanimate`](../reanimate/SKILL.md) (`capture.ts`, `frames.ts`, `sheet.ts`, `easing.ts`) para capturar vídeo, tiras de contato e curvas aproximadas.

### Passo 2 — Blueprint de Movimento
Documente em `.reanimate/<slug>/spec.md` e `motion_blueprint.json`:
- Duração total (ms) e FPS alvo (`30` ou `60`).
- **Beat Sheet:** timestamps de entrada, pico de ênfase, transições e saída (`±80 ms`).
- **Curvas & Dinâmica:** tipo de easing (`cubic-bezier`, spring damping/stiffness, overshoot, line-boil ou camera shake).
- **Hierarquia de Camadas:** fundo, elemento focal, tipografia cinética, SFX associados (`whoosh`, `pop`, `click`).

### Passo 3 — Re-skin Autoral Obrigatório (`/human-craft-frontend`)
**Nunca copie paleta, fonte ou marca da referência.** Antes de construir:
1. Aplique os **Gates 1–3** de [`human-craft-frontend`](../human-craft-frontend/SKILL.md) para criar identidade própria no `DESIGN_SPEC.md`.
2. Preserve a *mecânica temporal e energia cinematográfica* da referência, trocando cores, tipografia, cópia e texturas para o universo visual do projeto.

### Passo 4 — Escolha do Motor e Reconstrução
Consulte [references/motionclone-engine-matrix.md](references/motionclone-engine-matrix.md) para escolher o motor único:
- **`EffectCraft` (`:9877`)**: composições AE-class, câmera 3D, partículas/efeitos visuais, blend modes, export `ProRes 4444` alpha.
- **`Motlab` (`renderAt(t)`)**: gráficos/overlays procedurais em `<canvas>`, tracking em cima de vídeo real, beat-sync fino e ajuste via viewer clicável.
- **`HyperFrames`**: tipografia editorial complexa, cards HTML/CSS/SVG, dados e tabelas animadas.

### Passo 5 — Render Alfa + SFX + Timeline (`V3`)
1. Exporte o resultado com transparência (`ProRes 4444` RGBA ou sequência PNG -> MOV alfa) para `05_assets_alfa/`.
2. Gere SFX sincronizados aos beats com `earshot-audio` (`whoosh`, `impact`, `pop`) respeitando o budget de mix (`A4`).
3. Insira na track `V3` do `FilmCraft` (`:9876`) alinhado em ticks (`254_016_000_000 / sec`).

### Passo 6 — Auditoria Visual & Temporal
- Compare tiras de contato ou frames-chave com a referência usando `reanimate/scripts/compare.ts` (meta `motion-faithful`: eventos dentro de `±80 ms` da batida; meta `visual-original`: estética alinhada ao `DESIGN_SPEC.md`, sem cópia literal de marca/asset).
- Valide legibilidade em desktop (`1920x1080`) e vertical (`1080x1920`), garantindo ausência de clipping ou oclusão de rostos.
