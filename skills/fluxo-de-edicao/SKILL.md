---
name: fluxo-de-edicao
description: Studio híbrido de edição e motion graphics (/fluxo-de-edicao ou /fluxo-de-edição) integrando roteiro, tratar-fala (WSOLA + Vulkan GPU ASR), editar-video (montar.py + animar.mjs em AMD h264_amf), human-craft-frontend, huashu-motion, EffectCraft (MCP :9877), Motlab, HyperFrames, MotionClone e FilmCraft (MCP :9876) em coedição ao vivo de 4 mãos. Use sempre ao roteirizar, limpar fala, montar, animar ou finalizar vídeos e documentários.
---

# Fluxo de Edição — Coedição IA + Toque Humano

Workflow mestre para produzir vídeos falados, reels e documentários: do **roteiro na voz do criador** (`/roteiro`), passando pela **cirurgia de pausas + WSOLA** (`/tratar-fala`), até a **montagem rápida em `h264_amf`** (`/editar-video`) ou a **timeline aberta ao vivo em 4 mãos** no **FilmCraft + EffectCraft + Motlab**.

## Pré-requisitos Obrigatórios (`perfil.md` / `DESIGN_SPEC.md`)

Antes de gerar legendas, animações ou timeline:
1. Carregue e execute os **Gates 1, 2 e 3** da skill [`human-craft-frontend`](../human-craft-frontend/SKILL.md).
2. Grave o estilo visual em `00_estilo_e_rulebooks/DESIGN_SPEC.md` (e, para vídeos falados recorrentes, mantenha preferências em `~/.gemini/meu-video/perfil.md` e `~/.gemini/meu-video/estilo.md`).
3. Só avance para animação/edição após definir posição segura de legenda e identidade autoral.

## Matriz de Roteamento dos Motores

| Etapa / Necessidade | Skill / Motor | Saída para Pipeline | Quando Preferir |
|---|---|---|---|
| **Roteiro falável antes da câmera** | [`/roteiro`](../roteiro/SKILL.md) | `roteiro.md` (parágrafos curtos) | Antes de gravar, mantendo a voz do criador |
| **Cirurgia de pausas + WSOLA + palavras** | [`/tratar-fala`](../tratar-fala/SKILL.md) | `fala-tratada.{wav,mp4}` + `palavras.json` | Limpar respirações sem cortar sibilantes (`ggml_vulkan`) |
| **Montagem talking-head + karaokê ASS** | [`/editar-video`](../editar-video/SKILL.md) | `edicao/final/video-v01.mp4` (`h264_amf`) | Entrega ágil com legendas palavra-a-palavra e HTML alfa |
| **Corte NLE, multicam, cor e mix 4-mãos** | `FilmCraft` (`:9876`) | Projeto `.fcproj` + Master | Corte fino humano (`V1`), B-roll (`V2`), alfa (`V3`), `A1`–`A4` |
| **Motion AE-class, 3D/efeitos, keyframes** | `EffectCraft` (`:9877`) | `ProRes 4444` (canal Alfa) -> `V3` | Intro, lower-thirds complexos, câmeras/efeitos, `.ecproj` |
| **Canvas `renderAt(t)`, tracking, matte** | `Motlab` (`E:\ferramentas\motlab`) | Vídeo Alfa / stills -> `V3` | Tracking em vídeo real, beat-sync fino, viewer clicável |
| **Cenas 3D ao vivo (26 tools + Undo)** | `rust-blender-mcp` (`blender` + Blender 4.2+/5.x) | `.blend` / frames Alfa -> `V2`/`V3` | Montar e iterar cenas 3D em 4 mãos antes do render final (`/blender-desmontando`) |
| **Title cards HTML/SVG, mapas, listas** | `HyperFrames` | Frames / `.mp4` Alfa -> `V3` | Infográficos editoriais e tipografia web precisa |
| **Relógio rítmico e detecção de batidas** | `/huashu-motion` (`scripts/beat_sync_bridge.py`) | `huashu_beat_map.json` + `markers.csv` | Cortes no beat, springs de downbeat/upbeat e cues SFX |
| **Raio-X quantitativo de referência** | `scripts/style_xray.py` (`--with-beats --inject-spec`) | `cuts.json`, `colors.json`, `sheets/*.jpg`, `style-card.md` | Medir cortes/min, paleta hex real e contact sheets multi-fps antes do `DESIGN_SPEC` |
| **Direção Editorial `16:9` / Long-Form** | [`editorial-direction-16x9.md`](references/editorial-direction-16x9.md) + `editorial-16x9.html` | Beat-sheet, polaridade claro/escuro e cenas `V3` | Vídeos longos em ondas, assimetria 60/40, *blur-in* e som por tramos |
| **Estilo Vox Explainer ("Nada de Bancada")** | [`vox-explainer-style.md`](references/vox-explainer-style.md) + `vox-explainer.html` | Cenas `9:16`/`16:9` com dot-grid, recorte colorido, palavra gigante atrás e prova | Explicativos ágeis, listas numeradas, mapas (`#2A9D8F`), manchetes e câmera 2.5D |
| **Colagem Digital 2.5D (PSD → Código)** | [`collage-psd-25d.md`](references/collage-psd-25d.md) + `scripts/psd_to_collage.py` | `layers/*.png`, `collage_manifest.json`, `collage_scene.html` | Separar PSD/PNGs em camadas com paralaxe, *speed ramps* e checagem de oclusão de rosto |
| **QA Objetivo de Recortes (Alfa)** | `scripts/cutout_qa.py` (`--require-grounded`) | Relatório JSON (`ok`, `bottom_grounded`, halo, buracos) | Travar cutouts flutuando, com halo claro ou furos antes do render |
| **Frame Inspector QA (`06. Inspector`)** | `scripts/frame_inspector.py` (`--strict`) | `contact_sheet.png`, `inspection_report.json`, `review.md` | Auditar 16–36 frames pós-render (`empty`/`black`/`edge_clipping`/`flash_spike`/`frozen_run`) com ciclo `REDO → FIXED` |
| **Crew Modular 6-Papéis (`--style crew`)** | [`modular-motion-crew.md`](references/modular-motion-crew.md) + `modular-crew-scene.html` | `01_asset.js`..`04_motion.js`, `05_beats.json`, `06_review/review.md` | Isolar personagem, cenário, câmera, animação, som e QA em contratos separados |
| **Nakkash Rust JSON Motion (Opcional)** | [`nakkash-motion.md`](references/nakkash-motion.md) + `scripts/nakkash_bridge.py` | `.json` → `.mp4` / `.mov` alfa (`--via-png`) | Lower-thirds, title cards e variações em lote sem Chromium (`nakkash check` determinístico) |
| **Sync & Auditoria Local do PC** | `scripts/sync_pc.py` (`--check` / `--apply`) | Relatório JSON (git, skills, MCPs, binários) | Manter `E:\fluxo-de-edicao` e `~/.gemini/config/skills/` sincronizados em 1 comando |
| **Clonagem de movimento (vídeo + UI)** | [`/motionclone`](../motionclone/SKILL.md) | `V1`/`V2` (CUDA) ou `V3` (local RX 6600) | Replicar câmera/objeto (`LPengYang`) ou motion UI (`/reanimate`) |

## Pipeline Integrado em 6 Etapas

### Etapa 0 — Ideia, Roteiro (`/roteiro`) & `DESIGN_SPEC`
- Se ainda não gravou, estruture a fala em [`/roteiro`](../roteiro/SKILL.md) e salve `roteiro.md` (em `16:9` long-form, inclua a tabela visual por frase seguindo [references/editorial-direction-16x9.md](references/editorial-direction-16x9.md); para explicativos ágeis, use `--style vox` e [references/vox-explainer-style.md](references/vox-explainer-style.md)).
- Crie a árvore padrão com `python E:\fluxo-de-edicao\scripts\scaffold_project.py <slug> --root E:\` (opcional `--style vox` ou `--style crew`) e preencha `00_estilo_e_rulebooks/DESIGN_SPEC.md`.
- **Etapa 0B (Raio-X de Referência):** quando houver vídeo de referência, execute `python E:\fluxo-de-edicao\scripts\style_xray.py "<video_ou_url>" --out-dir 00_estilo_e_rulebooks/xray --with-beats --inject-spec 00_estilo_e_rulebooks/DESIGN_SPEC.md` para extrair `cuts.json`, `colors.json`, contact sheets e *Style Card*, aplicando re-skin autoral obrigatório (nunca copiar marca, logo ou roteiro da referência).

### Etapa 1 — Cirurgia de Fala (`/tratar-fala`) & Relógio Rítmico (`/huashu-motion`)
- Trate o take bruto em `01_ingest_bruto/` com `tratar.py` (GPU Vulkan ASR + WSOLA `1.15x` sem alterar o timbre) gerando `fala-tratada.wav`, `fala-tratada.mp4` (`h264_amf`) e `palavras.json`.
- Se houver trilha musical com batida marcada, gere o mapa rítmico via `beat_sync_bridge.py --wav ... --markers-csv ...`.

### Etapa 2 — Assets, Animações HTML & Motion (`animar.mjs` / `EffectCraft` / `Motlab` / `MotionClone`)
- Animações leves baseadas na fala (`window.quadro(t)`): renderize `.mov` transparente via `editar-video/scripts/animar.mjs` (templates prontos: `editorial-16x9.html`, `vox-explainer.html` e `modular-crew-scene.html` para cenas modulares em 6 papéis).
- Lower-thirds/title cards em lote sem browser: use `scripts/nakkash_bridge.py` (`init` → `check` → `render --via-png`, guia em [references/nakkash-motion.md](references/nakkash-motion.md)).
- Colagens em camadas a partir de `.psd` ou pasta de PNGs: rode `python E:\fluxo-de-edicao\scripts\psd_to_collage.py <fonte> --out-dir 03_motlab_sketches\<slug>` (gera paralaxe 2.5D, *speed ramps* e alerta de oclusão de rosto; guia em [references/collage-psd-25d.md](references/collage-psd-25d.md)).
- Antes de injetar recortes, rode `python E:\fluxo-de-edicao\scripts\cutout_qa.py <arquivo> --require-grounded`.
- Clones complexos ou motion AE-class: invoque [`/motionclone`](../motionclone/SKILL.md), `EffectCraft` (`:9877`) ou `Motlab`, exportando `ProRes 4444` Alfa para `05_assets_alfa/`.

### Etapa 3 — Fast-Cut (`/editar-video`) OU Timeline 4-Mãos (`FilmCraft`)
- **Caminho Rápido / Chunked (`montar.py`):** escreva `edicao/montagem.json` (suporta `16:9` proporcional, `suprimirLegenda`, `musica.ducking` + `tramos`, `sfx` anti-repetição e `chunkSegundos` para vídeos longos), valide com `--validar` e execute `editar-video/scripts/montar.py`.
- **Caminho Studio Completo (Documentários / Reels Avançados):** injete `fala-tratada.mp4`, B-roll (`V2`) e overlays alfa (`V3`) no **FilmCraft** (`127.0.0.1:9876`) usando `254_016_000_000` ticks/s ([craft-bridge-protocol.md](references/craft-bridge-protocol.md)).

### Etapa 4 — Coedição em 4 Mãos (IA + Humano ao Vivo)
1. Suba o estúdio com `powershell -ExecutionPolicy Bypass -File E:\fluxo-de-edicao\scripts\launch_studio.ps1 -App All`.
2. A IA monta blocos, cortes no beat e keyframes via MCP (`filmcraft-bridge` e `effectcraft-bridge`).
3. O editor humano ajusta zoom-ins, ritmo e cortes na GUI aberta — sempre chame `doc_inspect` antes de novo lote MCP.

### Etapa 5 — Áudio (`-14 LUFS`) & Breakdown QA
- Normalize o master conforme [references/audio-and-qa-gates.md](references/audio-and-qa-gates.md) (`-14 LUFS`, `-1.5 dBTP`, ducking `sidechaincompress`, tramos dramáticos e anti-repetição de SFX).
- Confira enquadramento de legendas, bordas/grounding de camadas alfa e duração via `ffprobe` / `cutout_qa.py` / `render_preview` antes do `DONE`.
- **Gate `06. Inspector` pós-render:** rode `python E:\fluxo-de-edicao\scripts\frame_inspector.py "<master_ou_overlay>" --out-dir "06_review" --frames 16 --strict` (com `--audio-check` no master final). Se algum frame vier `REDO`, corrija apenas o papel apontado em `review.md` e re-execute com `--previous-report "06_review\inspection_report.json"` até transicionar para `FIXED` / `pass`.
