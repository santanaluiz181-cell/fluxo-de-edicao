# Colagem Digital 2.5D (PSD → PNG → Código → Speed Ramps)

Fluxo inspirado no breakdown de colagem animada em camadas de **`@paulo.ia` + `@uendelns`** (*Gilberto Gil / Árvore de Natal do Rio*), adaptado localmente para o estúdio [`fluxo-de-edicao`](../../../README.md) em **`16:9` horizontal** e **`9:16` vertical** — sem depender de ChatGPT na nuvem para gerar ou iterar o código da cena.

---

## 1. Pipeline em 5 Etapas

1. **Direção & Referências ("Como dar profundidade ao papel"):** salve 2–3 referências reais em `00_estilo_e_rulebooks/DESIGN_SPEC.md` (ou extraia paleta e ritmo via `scripts/style_xray.py`).
2. **Camadas no Photoshop (`.psd`) ou PNGs separados:** mantenha **cada elemento em sua própria camada** (nunca mescle folhagens da frente com retratos). Nomeie usando prefixos semânticos:
   - `bg_` — papel, céu, textura de fundo (`depth: 0.12`)
   - `mid_` — elementos intermediários, recortes secundários
   - `rosto_` / `subject_` — pessoas ou objeto principal (**protegido por checagem de oclusão!**)
   - `fg_` / `folha_` — primeiro plano com maior paralaxe (`depth: 1.65`)
   - `txt_` — títulos / letreiros
   - `fx_` — brilhos, *sparkles*, granulação
3. **Extração + QA + Cena 2.5D:**
   ```powershell
   # A partir de um arquivo .psd (requer: pip install psd-tools)
   python E:\fluxo-de-edicao\scripts\psd_to_collage.py "01_ingest_bruto\arte.psd" --out-dir "03_motlab_sketches\colagem_01" --duration 4.0

   # OU a partir de uma pasta com PNGs/WebPs em ordem Z alfabética (opcional layers.json)
   python E:\fluxo-de-edicao\scripts\psd_to_collage.py "01_ingest_bruto\camadas_png" --out-dir "03_motlab_sketches\colagem_01" --duration 4.0
   ```
   Saídas:
   - `layers/NN_<slug>.png` (recortes RGBA aparados, validados por `cutout_qa.py`)
   - `collage_manifest.json` (canvas, Z-order, `bbox`, `depth`, `role`, `qa` e **`occlusion_warnings`**)
   - `collage_scene.html` (expondo `window.quadro(t)` pronto para `animar.mjs`)
4. **Iteração Rápida em Linguagem Natural (sem reabrir o Photoshop):**
   Em vez de reexportar o PSD quando algo cobrir um rosto (*"a folha cobriu o rosto, destaca o beija-flor"*), ajuste `window.COLLAGE_CONFIG` na cena gerada:
   - `offsets`: `{"fg_folha": {"x": -120, "y": 40, "scale": 0.9, "z": 1}}`
   - `highlightLayer`: `"beija_flor"` (dá leve zoom e suaviza/desfoca as outras camadas)
   - `hideLayers`: `["fg_folha"]`
   - `rampCurve`: `"rampPeak"` (*speed-ramp* estilo AE graph editor), `"easeOutExpo"` ou `"easeInOutQuart"`
   - `transparentBg: true` para renderizar com canal alfa na track `V3`!
5. **Render, Speed Ramps & Finalização:**
   - Render leve: `node E:\fluxo-de-edicao\skills\editar-video\scripts\animar.mjs "...\collage_scene.html" "05_assets_alfa\colagem_01.mov" 1920 1080 4.0 30`
   - Polimento fino de *value/speed graph* ("fazer as rampas"), cor e mixagem (`trilha + locução + sfx`): **EffectCraft** (`:9877`) / **FilmCraft** (`:9876`) ou `montar.py` (`ducking` + `tramos` + `loudnorm -14 LUFS`).

---

## 2. Regras de Layout Híbrido & Tipografia Mista (do Reel)

- **Alternância de enquadramento (talking-head):**
  - *Split-screen 50/50* (topo: slide/referência/gravação de tela; baixo: apresentador) — em **`16:9`**, prefira split **lateral 55/45** ou PiP flutuante com cantos arredondados.
  - *Talking-head + cards PiP arredondados* (recortes PNG sobre checkerboard de transparência, prints de UI ou referências).
  - *Talking-head limpo* nas frases de conexão.
- **Legenda com dupla tipografia (`montar.py`):** combine corpo em **sans-serif bold** com palavra-chave destacada em **serifa itálica** usando `fonteDestaque` e `destaqueItalico: true` em `montagem.json`:
  ```json
  "legenda": {
    "fonte": "Arial",
    "fonteDestaque": "Georgia",
    "destaque": "#2F8F5B",
    "destaqueItalico": true
  }
  ```

## 3. Portões de Qualidade da Colagem

- [ ] Nenhum aviso pendente em `occlusion_warnings` (camada `fg_` cobrindo `subject_`/`rosto_`).
- [ ] Camadas não-background passaram no `cutout_qa.py` (alfa real, zero halo claro, zero buraco).
- [ ] Curvas de velocidade com rampa (`rampPeak` / `easeOutExpo`), nunca movimento linear robótico.
- [ ] Finalização com cor unificada e som com *ducking* sob a locução (`-14 LUFS`).
