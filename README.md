# Fluxo de Edição — Studio Híbrido (IA + Toque Humano)

Arquitetura de produção audiovisual e motion graphics para coedição em 4 mãos entre agente de IA e editor humano em Windows (`E:\ferramentas`), integrando **FilmCraft**, **EffectCraft**, **Motlab**, **HyperFrames**, **Reanimate**, **Watch-Video** e **Human-Craft Frontend**.

## Arquitetura do Ecossistema

| Camada | Ferramenta / Skill | Papel no Fluxo | Canal / Saída |
|---|---|---|---|
| **Direção Estética** | `/human-craft-frontend` | Gates 1–3 (`DESIGN_SPEC.md`, referências reais, mapa de layout) | Bloqueio anti-slop antes de gerar assets |
| **Engenharia Reversa / Clone** | `/motionclone` (`watch-video` + `reanimate`) | Decupa vídeo ou animação web (frames, easing, beats) e re-estiliza | `.reanimate/<slug>/spec.md` + `DESIGN_SPEC.md` |
| **Motion Compositor** | `EffectCraft` (`v0.26.0` Rust) | Composições AE-class, 3D/efeitos, keyframes, export `ProRes 4444` alpha | MCP Bridge `127.0.0.1:9877` / `.ecproj` |
| **Motion Canvas / Tracking** | `Motlab` (`staryone/motlab`) | `renderAt(t)` em `<canvas>`, beat-sync, object tracking, matte e viewer clicável | Sequência / Vídeo Alfa -> Track `V3` |
| **HTML Motion / Documental** | `HyperFrames` | Title cards, mapas, lower-thirds data-driven em HTML/CSS/SVG | Render frame-a-frame determinístico |
| **NLE Timeline 4-Mãos** | `FilmCraft` (Rust NLE) | Corte bruto, B-roll (`V1`/`V2`), inserts Alfa (`V3`), áudio (`A1`–`A4`), cores | MCP Bridge `127.0.0.1:9876` / `.fcproj` |
| **Áudio & QA Final** | `FFmpeg` + `earshot-audio` + Breakdown HTML | Sidechain ducking, `-14 LUFS` / `-1.5 dBTP` EBU R128, auditoria de legendas | Master Final `.mp4` + Sheet HTML |

## Pipeline em 6 Etapas

```text
00 DESIGN_SPEC (Human-Craft)
  -> 01 Ingest & ASR GPU (Vulkan max_len=1)
    -> 02 Clone / Motion (MotionClone -> EffectCraft | Motlab | HyperFrames)
      -> 03 Render ProRes 4444 Alpha -> Track V3 (FilmCraft)
        -> 04 Coedição 4 Mãos (Bridge 9876 FilmCraft + 9877 EffectCraft)
          -> 05 Mix -14 LUFS + QA Breakdown Sheet -> Master Final
```

## Estrutura do Repositório

- [`skills/fluxo-de-edicao/`](skills/fluxo-de-edicao/SKILL.md): skill principal (`/fluxo-de-edicao` / `/fluxo-de-edição`) + referências de protocolo bridge e portões de áudio/QA.
- [`skills/motionclone/`](skills/motionclone/SKILL.md): skill `/motionclone` unindo `/watch-video` + `/reanimate` + `/human-craft-frontend` + matriz de escolha de motor (`EffectCraft`, `Motlab`, `HyperFrames`).
- [`scripts/setup_mcps.py`](scripts/setup_mcps.py): registra `filmcraft-bridge`, `filmcraft-headless`, `effectcraft-bridge` e `effectcraft-headless` no `mcp_config.json` com backup automático e validação de portas/binários.
- [`scripts/scaffold_project.py`](scripts/scaffold_project.py): cria workspace padronizado (`00_estilo_e_rulebooks` .. `08_master_final`) com `DESIGN_SPEC.md` e `project_manifest.json`.
- [`scripts/launch_studio.ps1`](scripts/launch_studio.ps1): inicia FilmCraft (`--control 9876` + `FILMCRAFT_CONTROL_TOKEN`) e EffectCraft (`--control 9877`) protegidos por `env_cache.ps1`.
- [`tests/test_fluxo_de_edicao.py`](tests/test_fluxo_de_edicao.py): suíte `unittest` com testes positivos e negativos/mutação.

## Quickstart

```powershell
# 1. Registrar MCPs do FilmCraft e EffectCraft (dry-run e apply)
python E:\fluxo-de-edicao\scripts\setup_mcps.py --dry-run
python E:\fluxo-de-edicao\scripts\setup_mcps.py --apply

# 2. Criar novo projeto audiovisual estruturado
python E:\fluxo-de-edicao\scripts\scaffold_project.py meu_documentario --root E:\

# 3. Abrir Studio 4-Mãos (FilmCraft :9876 + EffectCraft :9877)
powershell -ExecutionPolicy Bypass -File E:\fluxo-de-edicao\scripts\launch_studio.ps1 -App All

# 4. Instalar skills globais no Antigravity
Copy-Item -Recurse -Force E:\fluxo-de-edicao\skills\* "$env:USERPROFILE\.gemini\config\skills\"

# 5. Validar integridade e testes
python -m unittest discover -s E:\fluxo-de-edicao\tests -v
```

> Após rodar `setup_mcps.py --apply`, recarregue os servidores MCP no Antigravity para ativar `effectcraft-bridge` e `effectcraft-headless`.

## Skills Complementares Instaladas Localmente

- `motlab`, `motlab-assets`, `motlab-styles` (`staryone/motlab` em `E:\ferramentas\motlab`)
- `human-craft-frontend` (obrigatória antes de qualquer asset visual)
- `reanimate` + `watch-video` (base de extração do `/motionclone`)
