# Fluxo de Edição — Studio Híbrido (IA + Toque Humano)

Arquitetura de produção audiovisual e motion graphics para coedição em 4 mãos entre agente de IA e editor humano em Windows (`E:\ferramentas`), unindo as **três skills de fala/edição de Felipe Martins** (`/roteiro`, `/tratar-fala`, `/editar-video`) com **FilmCraft**, **EffectCraft**, **Motlab**, **Huashu-Motion**, **HyperFrames**, **Reanimate**, **LPengYang/MotionClone**, **Watch-Video** e **Human-Craft Frontend**.

## Arquitetura do Ecossistema

| Camada | Ferramenta / Skill | Papel no Fluxo | Canal / Saída |
|---|---|---|---|
| **Roteiro Falável** | [`/roteiro`](skills/roteiro/SKILL.md) | Estrutura ideia em fala gravável na voz do criador antes da câmera | `roteiro.md` |
| **Cirurgia de Fala** | [`/tratar-fala`](skills/tratar-fala/SKILL.md) (`tratar.py`) | Corta pausas protegendo sibilantes (`>3 kHz`), aplica WSOLA + Vulkan ASR | `fala-tratada.{wav,mp4}` + `palavras.json` |
| **Montagem Talking-Head** | [`/editar-video`](skills/editar-video/SKILL.md) (`montar.py` + `animar.mjs`) | Legendas ASS karaokê (`destaque`), camadas `.mov` alfa (`window.quadro(t)`) em `h264_amf` | `edicao/final/video-v01.mp4` |
| **Direção Estética** | `/human-craft-frontend` | Gates 1–3 (`DESIGN_SPEC.md`, referências reais, mapa de layout) | Bloqueio anti-slop antes de gerar assets |
| **Raio-X de Referência** | [`scripts/style_xray.py`](scripts/style_xray.py) (`d3d11va`) | Mede `cuts/min`, paleta hex (`main`/`accents`), contact sheets e beats | `cuts.json`, `colors.json`, `style-card.md` |
| **Relógio Rítmico** | `/huashu-motion` (`scripts/beat_sync_bridge.py`) | Analisa WAV/BPM e gera batidas com `filmcraft_ticks`, springs e SFX cues | `huashu_beat_map.json` + `markers.csv` |
| **MotionClone Trilha A (Vídeo IA)** | `LPengYang/MotionClone` (`scripts/motionclone_runner.py`) | Clonagem generativa de câmera/objeto (`T2V`/`I2V`/`Sketch`) | `.jsonl` local (RX 6600) para CUDA/Colab -> `V1`/`V2` |
| **MotionClone Trilha B (UI / Gráfico)** | `/reanimate` + `/watch-video` + `/human-craft-frontend` | Decupa vídeo/web e re-estiliza para motores locais (100% RX 6600) | `EffectCraft` / `Motlab` / `HyperFrames` -> `V3` |
| **Motion Compositor** | `EffectCraft` (`v0.26.0` Rust) | Composições AE-class, 3D/efeitos, keyframes, export `ProRes 4444` alpha | MCP Bridge `127.0.0.1:9877` / `.ecproj` |
| **3D Studio Live (4-Mãos)** | `EL4CTEO/rust-blender-mcp` + Blender `4.2+`/`5.3` | 26 tools tipadas, undo transacional e visão viewport | MCP `blender` (`E:\ferramentas\rust-blender-mcp`) |
| **Motion Canvas / Tracking** | `Motlab` (`staryone/motlab`) | `renderAt(t)` em `<canvas>`, beat-sync, object tracking, matte e viewer clicável | Sequência / Vídeo Alfa -> Track `V3` |
| **HTML Motion / Documental** | `HyperFrames` | Title cards, mapas, lower-thirds data-driven em HTML/CSS/SVG | Render frame-a-frame determinístico |
| **NLE Timeline 4-Mãos** | `FilmCraft` (Rust NLE) | Corte bruto, B-roll (`V1`/`V2`), inserts Alfa (`V3`), áudio (`A1`–`A4`), cores | MCP Bridge `127.0.0.1:9876` / `.fcproj` |
| **Direção Editorial `16:9` / Long-Form** | [`editorial-direction-16x9.md`](skills/fluxo-de-edicao/references/editorial-direction-16x9.md) + [`editorial-16x9.html`](skills/editar-video/templates/editorial-16x9.html) | Macro-ritmo em ondas, assimetria 60/40, polaridade claro/escuro e *blur-in* | Beats `V3` (`16:9`/`9:16`) via `animar.mjs` |
| **Estilo Vox Explainer ("Nada de Bancada")** | [`vox-explainer-style.md`](skills/fluxo-de-edicao/references/vox-explainer-style.md) + [`vox-explainer.html`](skills/editar-video/templates/vox-explainer.html) | Dot-grid preto, recorte colorido, palavra gigante laranja atrás, mapa/manchete e câmera 2.5D | Explicativos `9:16`/`16:9` via `animar.mjs` |
| **Colagem Digital 2.5D (PSD → Código)** | [`collage-psd-25d.md`](skills/fluxo-de-edicao/references/collage-psd-25d.md) + [`scripts/psd_to_collage.py`](scripts/psd_to_collage.py) | Camadas PSD/PNG → paralaxe 2.5D, *speed ramps* e checagem de oclusão de rosto | `collage_manifest.json` + `collage_scene.html` |
| **QA de Recortes (Alfa)** | [`scripts/cutout_qa.py`](scripts/cutout_qa.py) | Valida canal alfa, *grounding* inferior, halos claros e buracos internos | Relatório JSON (`ok`, `recommended_layout`) |
| **Frame Inspector (`06. Inspector`)** | [`scripts/frame_inspector.py`](scripts/frame_inspector.py) | Contact-sheet pós-render (`empty`/`black`/`edge_clipping`/`flash_spike`/`frozen_run`) | `contact_sheet.png`, `inspection_report.json`, `review.md` |
| **Crew Modular 6-Papéis** | [`modular-motion-crew.md`](skills/fluxo-de-edicao/references/modular-motion-crew.md) + [`modular-crew-scene.html`](skills/editar-video/templates/modular-crew-scene.html) | Contratos isolados (`01_asset.js`..`04_motion.js`, `05_beats.json`, `06_review`) | `scaffold_project.py --style crew` |
| **Nakkash Rust JSON Motion** | [`nakkash-motion.md`](skills/fluxo-de-edicao/references/nakkash-motion.md) + [`scripts/nakkash_bridge.py`](scripts/nakkash_bridge.py) | Presets JSON declarativos (`title-card`, `lower-third`, `vertical-916`) sem browser | `.json` → `.mp4` / `.mov` alfa (`--via-png`) |
| **Sync PC (1 Comando)** | [`scripts/sync_pc.py`](scripts/sync_pc.py) | Audita/espelha skills globais, `E:\fluxo-de-edicao`, MCPs e binários | JSON de auditoria (`--check` / `--apply`) |
| **Áudio & QA Final** | `FFmpeg` + `earshot-audio` + Breakdown HTML | Sidechain ducking, tramos dramáticos, anti-repetição de SFX, `-14 LUFS` / `-1.5 dBTP` | Master Final `.mp4` + Sheet HTML |

## Pipeline em 6 Etapas

```text
00 Ideia (/roteiro) + DESIGN_SPEC (/human-craft-frontend)
  -> 01 Cirurgia de Fala (/tratar-fala: Vulkan ASR + WSOLA + h264_amf) & Huashu Beat Map
    -> 02 Assets & Motion (animar.mjs | psd_to_collage.py | MotionClone | EffectCraft | Motlab) + cutout_qa.py
      -> 03 Fast-Cut / Chunks Long-Form (/editar-video: montar.py) OU Overlay ProRes Alfa -> Track V3 (FilmCraft)
        -> 04 Coedição 4 Mãos (Bridge 9876 FilmCraft + 9877 EffectCraft)
          -> 05 Mix -14 LUFS + QA Breakdown Sheet -> Master Final
```

## Nota Transparente de Hardware

- **Workstation Local (`AMD Radeon RX 6600`):** `/tratar-fala` (`ggml_vulkan` + `h264_amf`), `/editar-video` (`h264_amf` + `animar.mjs`), FilmCraft, EffectCraft, Motlab, HyperFrames, Reanimate, Watch-Video GPU (`d3d11va`/`DirectML`/`Vulkan`) e `huashu-motion` (`beat_sync_bridge.py`) rodam **100% localmente**.
- **`LPengYang/MotionClone` (Difusão PyTorch):** exige GPU NVIDIA CUDA (`pytorch-cuda=11.8`, `xformers`, `triton`) + checkpoints (`StableDiffusion v1.5`, `AnimateDiff v3`, `SparseCtrl`). `scripts/motionclone_runner.py` valida e gera o `.jsonl` localmente para rodar em Colab/RunPod/Workstation NVIDIA (fail-fast em `--execute` se CUDA ou pesos faltarem).

## Estrutura do Repositório

- [`skills/fluxo-de-edicao/`](skills/fluxo-de-edicao/SKILL.md): skill orquestradora (`/fluxo-de-edicao` / `/fluxo-de-edição`) + referências bridge, [direção editorial `16:9` / long-form](skills/fluxo-de-edicao/references/editorial-direction-16x9.md), [estilo Vox explainer](skills/fluxo-de-edicao/references/vox-explainer-style.md), [colagem digital 2.5D](skills/fluxo-de-edicao/references/collage-psd-25d.md) e portões de áudio/QA.
- [`skills/roteiro/`](skills/roteiro/SKILL.md): skill `/roteiro` para roteiros faláveis na voz do criador (com tabela visual opcional por frase).
- [`skills/tratar-fala/`](skills/tratar-fala/SKILL.md): skill `/tratar-fala` + [`tratar.py`](skills/tratar-fala/scripts/tratar.py) (remoção inteligente de silêncio, WSOLA, Vulkan ASR e encode AMD `h264_amf`).
- [`skills/editar-video/`](skills/editar-video/SKILL.md): skill `/editar-video` + [`montar.py`](skills/editar-video/scripts/montar.py) (ASS karaokê `9:16`/`16:9`, dupla tipografia `fonteDestaque`/`destaqueItalico`, supressão anti-duplicação, `sidechaincompress` + tramos, SFX anti-repetição e render em chunks) + [`animar.mjs`](skills/editar-video/scripts/animar.mjs) + [`templates/editorial-16x9.html`](skills/editar-video/templates/editorial-16x9.html) + [`templates/vox-explainer.html`](skills/editar-video/templates/vox-explainer.html).
- [`skills/motionclone/`](skills/motionclone/SKILL.md): skill `/motionclone` em trilha dupla (`LPengYang/MotionClone` + `/reanimate` + `/huashu-motion`).
- [`scripts/beat_sync_bridge.py`](scripts/beat_sync_bridge.py): relógio rítmico Huashu-Motion gerando `huashu_beat_map.json` e `markers.csv`.
- [`scripts/cutout_qa.py`](scripts/cutout_qa.py): validador objetivo de recortes com alfa (ancoragem na base, halo claro e furos internos).
- [`scripts/frame_inspector.py`](scripts/frame_inspector.py): Gate `06. Inspector` pós-render com contact-sheet visual, detecção de defeitos, ciclo `REDO → FIXED` e auditoria opcional EBU R128.
- [`scripts/nakkash_bridge.py`](scripts/nakkash_bridge.py): bridge opcional para Nakkash (`v1.2.0` Rust JSON motion engine) com presets, validação estrutural e empacotamento PNG → FFmpeg AMF/alfa no Windows.
- [`scripts/sync_pc.py`](scripts/sync_pc.py): auditoria e espelhamento em 1 comando das 5 skills, `E:\fluxo-de-edicao`, MCPs e binários locais.
- [`skills/fluxo-de-edicao/references/modular-motion-crew.md`](skills/fluxo-de-edicao/references/modular-motion-crew.md) + [`skills/editar-video/templates/modular-crew-scene.html`](skills/editar-video/templates/modular-crew-scene.html): pipeline modular em 6 papéis (`--style crew`).
- [`skills/fluxo-de-edicao/references/nakkash-motion.md`](skills/fluxo-de-edicao/references/nakkash-motion.md): playbook Nakkash.
- [`scripts/psd_to_collage.py`](scripts/psd_to_collage.py): extrator de `.psd` (via `psd-tools`) ou pasta de PNGs RGBA para colagem 2.5D (`collage_manifest.json` + `collage_scene.html` com paralaxe, *speed ramps* e alerta de oclusão).
- [`scripts/motionclone_runner.py`](scripts/motionclone_runner.py): preparador/validador de jobs `.jsonl` para `E:\ferramentas\MotionClone`.
- [`scripts/setup_mcps.py`](scripts/setup_mcps.py): registra `filmcraft-bridge`, `filmcraft-headless`, `effectcraft-bridge`, `effectcraft-headless` e `blender` (`rust-blender-mcp`) no `mcp_config.json`.
- [`scripts/install_blender_mcp.py`](scripts/install_blender_mcp.py): instala em qualquer PC o binário portátil `rust-blender-mcp` e o addon do Blender em `E:\ferramentas`.
- [`scripts/scaffold_project.py`](scripts/scaffold_project.py): cria workspace padronizado (`00_estilo_e_rulebooks` .. `08_master_final`) com `DESIGN_SPEC.md` e `project_manifest.json`.
- [`scripts/style_xray.py`](scripts/style_xray.py): extrator quantitativo de estilo de referência (`cuts.json`, `colors.json`, `sheets/*.jpg`, `frames/*.png`, `style-card.md` e `huashu_beat_map.json`).
- [`scripts/launch_studio.ps1`](scripts/launch_studio.ps1): inicia FilmCraft (`--control 9876` + `FILMCRAFT_CONTROL_TOKEN`), EffectCraft (`--control 9877`) e opcionalmente Blender (`-App Blender` ou `-IncludeBlender`).
- [`tests/test_fluxo_de_edicao.py`](tests/test_fluxo_de_edicao.py): suíte `unittest` com testes end-to-end e negativos/mutação.
- [`tests/test_editorial_longform.py`](tests/test_editorial_longform.py): suíte `unittest` cross-platform para `montar.py` (`16:9`, supressão de legenda, *ducking*/tramos/SFX, chunks), `cutout_qa.py` e template HTML.

## Quickstart

```powershell
# 1. Tratar voz bruta (remove pausas + WSOLA 1.15x + Vulkan ASR + h264_amf)
python E:\fluxo-de-edicao\skills\tratar-fala\scripts\tratar.py "brutos\tomada.mov" --saida fala --vel 1.15 --idioma pt

# 2. Montar vídeo rápido com legendas karaokê e camadas HTML alfa
python E:\fluxo-de-edicao\skills\editar-video\scripts\montar.py "."

# 3. Instalar Blender MCP (se novo PC), registrar MCPs e abrir Studio 4-Mãos
python E:\fluxo-de-edicao\scripts\install_blender_mcp.py --tools-root E:\ferramentas
python E:\fluxo-de-edicao\scripts\setup_mcps.py --apply
powershell -ExecutionPolicy Bypass -File E:\fluxo-de-edicao\scripts\launch_studio.ps1 -App All -IncludeBlender

# 4. Gerar mapa rítmico Huashu-Motion + marcadores do FilmCraft
python E:\fluxo-de-edicao\scripts\beat_sync_bridge.py --wav "07_audio_mix\trilha.wav" --fps 30 --out "02_decupagem_asr\huashu_beat_map.json" --markers-csv "06_timeline_filmcraft\markers.csv"

# 4B. Raio-X quantitativo de vídeo de referência (cortes, paleta hex, contact sheets e style-card)
python E:\fluxo-de-edicao\scripts\style_xray.py "01_ingest_bruto\ref.mp4" --out-dir "00_estilo_e_rulebooks\xray" --with-beats --inject-spec "00_estilo_e_rulebooks\DESIGN_SPEC.md"

# 5. Auditar vídeo final (06. Inspector) e manter skills/PC sincronizados
python E:\fluxo-de-edicao\scripts\frame_inspector.py "08_master_final\master.mp4" --out-dir "08_master_final\review" --frames 16 --audio-check --strict
python E:\fluxo-de-edicao\scripts\sync_pc.py --check

# 6. Validar toda a suíte de testes
python -m unittest discover -s E:\fluxo-de-edicao\tests -v
```

> Após rodar `setup_mcps.py --apply`, recarregue os servidores MCP no Antigravity para ativar `effectcraft-bridge` e `effectcraft-headless`.

## Créditos & Skills Complementares

- **Três skills originais de roteiro, fala e edição falada:** Felipe Martins ([*As três skills pra editar seus vídeos com o Claude*](https://ofelipemart.substack.com/p/as-tres-skills-pra-editar-seus-videos)), adaptadas neste repositório para GPU Vulkan / `h264_amf` e integração com Antigravity.
- **Extração quantitativa de cortes, paleta e esquema Style Card (`style_xray.py`):** adaptado sob licença MIT de Jason Cooperson ([`jasonc00person/claude-copy-style`](https://github.com/jasonc00person/claude-copy-style)).
- `huashu-motion`, `motlab`, `motlab-assets`, `motlab-styles`, `human-craft-frontend`, `reanimate`, `watch-video`, `LPengYang/MotionClone`.
