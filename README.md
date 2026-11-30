# Fluxo de Edição — Studio Híbrido (IA + Toque Humano)

Arquitetura de produção audiovisual e motion graphics para coedição em 4 mãos entre agente de IA e editor humano em Windows (`E:\ferramentas`), integrando **FilmCraft**, **EffectCraft**, **Motlab**, **Huashu-Motion**, **HyperFrames**, **Reanimate**, **LPengYang/MotionClone**, **Watch-Video** e **Human-Craft Frontend**.

## Arquitetura do Ecossistema

| Camada | Ferramenta / Skill | Papel no Fluxo | Canal / Saída |
|---|---|---|---|
| **Direção Estética** | `/human-craft-frontend` | Gates 1–3 (`DESIGN_SPEC.md`, referências reais, mapa de layout) | Bloqueio anti-slop antes de gerar assets |
| **Relógio Rítmico** | `/huashu-motion` (`scripts/beat_sync_bridge.py`) | Analisa WAV/BPM e gera batidas com `filmcraft_ticks`, springs e SFX cues | `huashu_beat_map.json` + `markers.csv` |
| **MotionClone Trilha A (Vídeo IA)** | `LPengYang/MotionClone` (`scripts/motionclone_runner.py`) | Clonagem generativa de movimento de câmera/objeto (`T2V`/`I2V`/`Sketch`) | Prepara `.jsonl` local (RX 6600) para CUDA/Colab -> `V1`/`V2` |
| **MotionClone Trilha B (UI / Gráfico)** | `/reanimate` + `/watch-video` + `/human-craft-frontend` | Decupa vídeo/web e re-estiliza para motores locais (100% RX 6600) | `EffectCraft` / `Motlab` / `HyperFrames` -> `V3` |
| **Motion Compositor** | `EffectCraft` (`v0.26.0` Rust) | Composições AE-class, 3D/efeitos, keyframes, export `ProRes 4444` alpha | MCP Bridge `127.0.0.1:9877` / `.ecproj` |
| **Motion Canvas / Tracking** | `Motlab` (`staryone/motlab`) | `renderAt(t)` em `<canvas>`, beat-sync, object tracking, matte e viewer clicável | Sequência / Vídeo Alfa -> Track `V3` |
| **HTML Motion / Documental** | `HyperFrames` | Title cards, mapas, lower-thirds data-driven em HTML/CSS/SVG | Render frame-a-frame determinístico |
| **NLE Timeline 4-Mãos** | `FilmCraft` (Rust NLE) | Corte bruto, B-roll (`V1`/`V2`), inserts Alfa (`V3`), áudio (`A1`–`A4`), cores | MCP Bridge `127.0.0.1:9876` / `.fcproj` |
| **Áudio & QA Final** | `FFmpeg` + `earshot-audio` + Breakdown HTML | Sidechain ducking, `-14 LUFS` / `-1.5 dBTP` EBU R128, auditoria de legendas | Master Final `.mp4` + Sheet HTML |

## Pipeline em 6 Etapas

```text
00 DESIGN_SPEC (Human-Craft)
  -> 01 Ingest, ASR GPU (Vulkan) & Huashu Beat Map (ticks + markers.csv)
    -> 02 MotionClone (Trilha A CUDA | Trilha B Reanimate) -> EffectCraft | Motlab | HyperFrames
      -> 03 Render ProRes 4444 Alpha -> Track V3 (FilmCraft)
        -> 04 Coedição 4 Mãos (Bridge 9876 FilmCraft + 9877 EffectCraft)
          -> 05 Mix -14 LUFS + QA Breakdown Sheet -> Master Final
```

## Nota Transparente de Hardware

- **Workstation Local (`AMD Radeon RX 6600`):** FilmCraft, EffectCraft, Motlab, HyperFrames, Reanimate, Watch-Video GPU (`d3d11va`/`DirectML`/`Vulkan`) e `huashu-motion` (`beat_sync_bridge.py`) rodam **100% localmente**.
- **`LPengYang/MotionClone` (Difusão PyTorch):** exige GPU NVIDIA CUDA (`pytorch-cuda=11.8`, `xformers`, `triton`) + checkpoints (`StableDiffusion v1.5`, `AnimateDiff v3`, `SparseCtrl`). Por isso, `scripts/motionclone_runner.py` valida os insumos localmente na RX 6600, gera o `.jsonl` e o comando exato pronto para rodar em Colab/RunPod/Workstation NVIDIA (abortando em `--execute` se CUDA ou pesos estiverem ausentes, sem simulação).

## Estrutura do Repositório

- [`skills/fluxo-de-edicao/`](skills/fluxo-de-edicao/SKILL.md): skill principal (`/fluxo-de-edicao` / `/fluxo-de-edição`) + referências bridge e portões de áudio/QA.
- [`skills/motionclone/`](skills/motionclone/SKILL.md): skill `/motionclone` em trilha dupla (`LPengYang/MotionClone` + `/reanimate` + `/huashu-motion` + `/human-craft-frontend`).
- [`scripts/beat_sync_bridge.py`](scripts/beat_sync_bridge.py): relógio rítmico Huashu-Motion gerando `huashu_beat_map.json` (com `filmcraft_ticks`, springs e SFX cues) e `markers.csv`.
- [`scripts/motionclone_runner.py`](scripts/motionclone_runner.py): preparador/validador de jobs `.jsonl` para `E:\ferramentas\MotionClone` (`t2v_camera`, `t2v_object`, `i2v_rgb`, `i2v_sketch`).
- [`scripts/setup_mcps.py`](scripts/setup_mcps.py): registra `filmcraft-bridge`, `filmcraft-headless`, `effectcraft-bridge` e `effectcraft-headless` no `mcp_config.json` com backup automático.
- [`scripts/scaffold_project.py`](scripts/scaffold_project.py): cria workspace padronizado (`00_estilo_e_rulebooks` .. `08_master_final`) com `DESIGN_SPEC.md` e `project_manifest.json`.
- [`scripts/launch_studio.ps1`](scripts/launch_studio.ps1): inicia FilmCraft (`--control 9876` + `FILMCRAFT_CONTROL_TOKEN`) e EffectCraft (`--control 9877`).
- [`tests/test_fluxo_de_edicao.py`](tests/test_fluxo_de_edicao.py): suíte `unittest` com testes positivos e negativos/mutação.

## Quickstart

```powershell
# 1. Registrar MCPs do FilmCraft e EffectCraft
python E:\fluxo-de-edicao\scripts\setup_mcps.py --dry-run
python E:\fluxo-de-edicao\scripts\setup_mcps.py --apply

# 2. Criar novo projeto audiovisual estruturado
python E:\fluxo-de-edicao\scripts\scaffold_project.py meu_documentario --root E:\

# 3. Gerar mapa rítmico Huashu-Motion + marcadores do FilmCraft
python E:\fluxo-de-edicao\scripts\beat_sync_bridge.py --wav "07_audio_mix/trilha.wav" --fps 30 --out "02_decupagem_asr/huashu_beat_map.json" --markers-csv "06_timeline_filmcraft/markers.csv"

# 4. Checar ambiente / preparar job LPengYang/MotionClone
python E:\fluxo-de-edicao\scripts\motionclone_runner.py --check-env --mode t2v_camera

# 5. Abrir Studio 4-Mãos (FilmCraft :9876 + EffectCraft :9877)
powershell -ExecutionPolicy Bypass -File E:\fluxo-de-edicao\scripts\launch_studio.ps1 -App All

# 6. Validar integridade e testes
python -m unittest discover -s E:\fluxo-de-edicao\tests -v
```

> Após rodar `setup_mcps.py --apply`, recarregue os servidores MCP no Antigravity para ativar `effectcraft-bridge` e `effectcraft-headless`.

## Skills Complementares Instaladas Localmente

- `huashu-motion` (relógio rítmico WAV/BPM -> frames, springs e batidas)
- `motlab`, `motlab-assets`, `motlab-styles` (`staryone/motlab` em `E:\ferramentas\motlab`)
- `human-craft-frontend` (obrigatória antes de qualquer asset visual)
- `reanimate` + `watch-video` + `LPengYang/MotionClone` (`E:\ferramentas\MotionClone`)
