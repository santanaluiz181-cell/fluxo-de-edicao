# Protocolo Bridge — FilmCraft (`:9876`) + EffectCraft (`:9877`) + Motlab + Huashu-Motion

## 1. Portas e Servidores MCP

| Servidor MCP | Modo | Endereço / Alvo | Uso Recomendado |
|---|---|---|---|
| `filmcraft-bridge` | Ao vivo (4 mãos) | `127.0.0.1:9876` | Coedição interativa na timeline aberta do usuário |
| `filmcraft-headless` | Batch / CLI | `.fcproj` em disco | Inspeção e geração em lote sem GUI |
| `effectcraft-bridge` | Ao vivo (4 mãos) | `9877` (`127.0.0.1:9877`) | Keyframes, compositing e preview ao vivo no EffectCraft |
| `effectcraft-headless` | Batch / CLI | `--autosave --empty` ou `.ecproj` | Construção automatizada e render headless |
| `blender` (`rust-blender-mcp`) | Ao vivo (4 mãos) | stdio -> extensão Blender (`4.2+`/`5.3`) | Modelagem, materiais, câmera, visão viewport e rollback transacional 3D |

## 2. Segurança e Variáveis de Ambiente

- **FilmCraft GUI Bridge** exige `FILMCRAFT_CONTROL_TOKEN` (64 caracteres hexadecimais) ao rodar `filmcraft.exe --control 9876`. O script `scripts/launch_studio.ps1` gera esse token automaticamente quando ausente.
- **EffectCraft GUI Bridge** escuta apenas em localhost (`127.0.0.1:9877`) sem token via `effectcraft.exe --control 9877`.
- Mantenha `TEMP`, `TMP`, `TMPDIR` e `*_DATA_DIR` apontando para `E:\ferramentas\` para preservar espaço em `C:\`.

## 3. Fluxo de Intercâmbio (`EffectCraft` / `Motlab` -> `FilmCraft`)

1. **Unidade temporal no FilmCraft:** `1 segundo = 254_016_000_000 ticks`.
   - A `30 fps`: `1 frame = 8_467_200_000 ticks`.
   - A `24 fps`: `1 frame = 10_584_000_000 ticks`.
   - A `60 fps`: `1 frame = 4_233_600_000 ticks`.
2. **Passagem limpa para `V3`:**
   - Renderize composições do EffectCraft em `ProRes 4444` (com canal Alfa) dentro de `05_assets_alfa/`.
   - Importe no FilmCraft via `media_import` e posicione na trilha `V3` acima do A-roll (`V1`) e B-roll (`V2`).
3. **Coedição sem sobrescrever toque humano:**
   - Sempre chame `doc_inspect` e `sequence_inspect` antes de aplicar `command_batch` após intervenção do usuário na GUI.
   - Agrupe alterações relacionadas em `command_batch` para manter histórico único de `Undo/Ctrl+Z`.

## 4. Integração com Motlab (`E:\ferramentas\motlab`)

- Use `motlab` quando precisar de:
  - Canvas determinístico `renderAt(t)` orientado a eventos/beats (`motlab events`).
  - Tracking de objetos em cenas reais ou máscaras rotoscópicas.
  - Iteração visual rápida com o editor humano marcando coordenadas diretamente no viewer (`selection.json`).
- Comando de checagem de saúde: `node E:\ferramentas\motlab\bin\motlab.js doctor`.

## 5. Coreografia Rítmica com Huashu-Motion (`scripts/beat_sync_bridge.py`)

O script `beat_sync_bridge.py` atua como o **relógio mestre único** conectando todas as camadas sem adivinhação de tempos:

1. **Para o FilmCraft (`:9876`):** entrega `filmcraft_ticks` exatos por batida e `markers.csv` (`Red` nos downbeats para corte seco/`hard_cut`, `Blue` nos upbeats).
2. **Para o EffectCraft (`:9877`):** entrega parâmetros `spring` pré-calculados por evento (`stiffness: 300, damping: 20` para zoom-in de impacto no downbeat; `stiffness: 180, damping: 18` para micro-escala `1.0 -> 1.08 -> 1.0` no upbeat).
3. **Para o Motlab (`renderAt(t)`):** fornece timestamps determinísticos `time_sec` e índices `frame` alinhados ao mesmo `fps`.
4. **Para o Earshot Audio (`A4`):** fornece o campo `sfx_cue` (`"impact"` ou `"pop"`) para sintetizar acentos sonoros no frame exato da batida.
