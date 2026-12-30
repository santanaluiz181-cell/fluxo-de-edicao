# Crew Modular de 6 Papéis (`--style crew`)

Arquitetura inspirada no pipeline de código modular de **`@holcdenis`** (*"6 AI agents read my mind"* — carrossel `DhfBfRuIz0t`), adaptada localmente para o [`fluxo-de-edicao`](../../../README.md).

**Regra-mãe:** em vez de um prompt monolítico gigante que mistura personagem, cenário, câmera, animação e som, **cada papel edita seu próprio arquivo de contrato**. Se o enquadramento quebrar, mexe-se só em `03_camera.js`; se o frame `07` ficar escuro ou congelar, o **`06. Inspector`** marca `REDO` e devolve exclusivamente ao papel responsável.

---

## 1. Matriz dos 6 Papéis & Contratos

| Papel | Arquivo de Contrato | Responsabilidade | Motor Local no `fluxo-de-edicao` |
|---|---|---|---|
| **01. Designer** | `01_asset.js` (`window.CREW_ASSET`) | Forma, cores, proporções, rótulo e identidade do sujeito/prop principal | `modular-crew-scene.html` / `Three.js` / `Blender` (`rust-blender-mcp`) |
| **02. Builder** | `02_scene.js` (`window.CREW_SCENE`) | Fundo, grade, horizonte, iluminação (`keyLight`/`rimLight`), transparência `V3` | `modular-crew-scene.html` / `EffectCraft :9877` / `Motlab` |
| **03. Camera Operator** | `03_camera.js` (`window.CREW_CAMERA`) | Keyframes de câmera (`x`, `y`, `zoom`, `rot`) e duração da tomada | `animar.mjs` / `cameraPath` / `EffectCraft` |
| **04. Animator** | `04_motion.js` (`window.CREW_MOTION`) | Peso, antecipação, *follow-through*, amplitude e resposta ao beat | `window.quadro(t)` / `Motlab` / `Huashu-Motion` |
| **05. Sound Designer** | `05_beats.json` (`window.CREW_BEATS`) | BPM, lista de batidas/hits em segundos e `filmcraft_ticks` | [`scripts/beat_sync_bridge.py`](../../../scripts/beat_sync_bridge.py) |
| **06. Inspector** | `06_review/review.md` + `contact_sheet.png` | Audita frames pós-render (`empty`, `black`, `edge_clipping`, `flash_spike`, `frozen_run`) e trava entrega até virar `FIXED` | [`scripts/frame_inspector.py`](../../../scripts/frame_inspector.py) |

---

## 2. Como Executar o Pipeline Completo

### 2.1 Inicializar projeto modular
```powershell
python scripts/scaffold_project.py meu_motion_crew --root E:\ --style crew --width 1920 --height 1080 --fps 30
```
Cria a árvore padrão + `03_motlab_sketches/crew/` com os 5 arquivos iniciais (`01_asset.js` .. `05_beats.json`).

### 2.2 Gerar batidas sincronizadas (`05. Sound Designer`)
```powershell
python scripts/beat_sync_bridge.py --wav "07_audio_mix\trilha.wav" --fps 30 --out "03_motlab_sketches\crew\05_beats.json" --markers-csv "06_timeline_filmcraft\markers.csv"
```

### 2.3 Renderizar cena modular (`animar.mjs`)
Copie [`skills/editar-video/templates/modular-crew-scene.html`](../../editar-video/templates/modular-crew-scene.html) para `03_motlab_sketches/crew/index.html`, descomente os `<script src="./01_asset.js">`..`04_motion.js` e renderize:
```powershell
node skills/editar-video/scripts/animar.mjs "03_motlab_sketches\crew\index.html" "05_assets_alfa\crew_01.mov" 1920 1080 4.0 30
```

*(Para cenas 3D em WebGL/Three.js ou Blender via `rust-blender-mcp`, mantenha a mesma divisão de contratos por arquivo antes do render final.)*

### 2.4 Auditar com `06. Inspector` (`REDO → FIXED`)
```powershell
# 1ª passada (strict retorna exit code 2 se houver REDO)
python scripts/frame_inspector.py "05_assets_alfa\crew_01.mov" --out-dir "03_motlab_sketches\crew\06_review" --frames 16 --strict

# 2ª passada após corrigir apenas o módulo apontado no review.md
python scripts/frame_inspector.py "05_assets_alfa\crew_01.mov" --out-dir "03_motlab_sketches\crew\06_review" --frames 16 --previous-report "03_motlab_sketches\crew\06_review\inspection_report.json" --strict
```

Frames que saem de `REDO` para limpos passam automaticamente para **`FIXED`** (borda azul no `contact_sheet.png`). Só entregue ao editor humano no `FilmCraft` / `EffectCraft` após `status: "pass"` e `0` itens `REDO`.

---

## 3. Roteamento Rápido de Defeitos

| Código em `review.md` | Causa Típica | Arquivo / Papel para Corrigir |
|---|---|---|
| `empty_frame` | Camada invisível, `span` fora do tempo ou alfa zerado | `02_scene.js` / `03_camera.js` |
| `black_frame` | Luz apagada, fade não desejado ou falha de decode | `02_scene.js` (iluminação / `bgColor`) |
| `edge_clipping` | Recorte/objeto cortado na borda (camadas alfa) | `01_asset.js` / `03_camera.js` (`zoom`/enquadramento) |
| `flash_spike` | Salto brusco de luminância (`|Δluma| > 85`) | `04_motion.js` / `02_scene.js` |
| `frozen_run` | 3+ frames consecutivos sem mudança (`mad <= 0.4`) | `04_motion.js` (duração / loop / `window.quadro(t)`) |
| `manual_flag` | Marcado via `--flag-frames` pelo humano | Revisão manual conforme `review.md` |
