# Nakkash — Motion Graphics Declarativo em Rust (`v1.2.0`)

Integração opcional com o engine open-source [`lefinehq/nakkash`](https://github.com/lefinehq/nakkash) (MIT / Apache-2.0) dentro do [`fluxo-de-edicao`](../../../README.md), operado via [`scripts/nakkash_bridge.py`](../../../scripts/nakkash_bridge.py).

---

## 1. Quando Usar Nakkash vs. Outros Motores

| Necessidade | Melhor Motor | Motivo |
|---|---|---|
| **Lower-thirds, title cards, badges SaaS, variações em lote** | **`nakkash`** (`nakkash_bridge.py`) | JSON declarativo compacto, `nakkash check` responde em números/linhas sem abrir Chromium |
| **Explainer Vox / Editorial 16:9 / Colagem 2.5D** | `animar.mjs` (`vox-explainer.html` / `editorial-16x9.html` / `collage_scene.html`) | Controle total de DOM/CSS/Canvas, fontes customizadas e overlays rápidos com alfa |
| **Timeline 4-mãos, corte fino, cor e mixagem** | `FilmCraft` (`:9876`) | Edição não-linear humana + MCP ao vivo |
| **Efeitos AE-class, tracking, 3D** | `EffectCraft` (`:9877`) / `Motlab` / `Blender` | Composição avançada e câmera 3D real |

---

## 2. Ciclo Oficial de Trabalho (Agente)

1. **Gerar cena JSON (`title-card`, `lower-third` ou `vertical-916`):**
   ```powershell
   python scripts/nakkash_bridge.py init title-card --out "03_motlab_sketches\abertura.json" --title "Novo Episodio" --subtitle "Motion em Rust" --accent "#F25C05"
   ```
2. **Validar schema + linter geométrico (`check`):**
   ```powershell
   python scripts/nakkash_bridge.py check "03_motlab_sketches\abertura.json"
   ```
   Se `nakkash` estiver instalado, executa `nakkash check` (detecta overflow, clipping e safe-zone).
3. **Renderizar com ponte Windows (`--via-png` + FFmpeg AMF / Alfa):**
   ```powershell
   # MP4 final (h264_amf com fallback libx264) + QA automático pelo 06. Inspector
   python scripts/nakkash_bridge.py render "03_motlab_sketches\abertura.json" --out "05_assets_alfa\abertura.mp4" --via-png --inspect

   # MOV com canal alfa para track V3 no FilmCraft (qtrle/prores_ks)
   python scripts/nakkash_bridge.py render "03_motlab_sketches\abertura.json" --out "05_assets_alfa\abertura.mov" --alpha --via-png
   ```

---

## 3. Instalação Local & Nota Honesta de Plataforma

```powershell
# Plano (dry-run)
python scripts/nakkash_bridge.py install --dry-run

# Compilar/instalar localmente em E:\ferramentas\nakkash (requer Rust >= 1.92 e MSVC/C compiler)
python scripts/nakkash_bridge.py install --apply --root E:/ferramentas/nakkash
```

- **Binários oficiais (`v1.2.0`):** publicados apenas para macOS Apple Silicon e Linux x86_64. No Windows, a instalação usa `cargo install --locked nakkash`.
- **Encode no Windows:** o encoder nativo de MP4/AAC do Nakkash atualmente cobre macOS (e OpenH264 no Linux via `nakkash codecs fetch`). Por isso, `nakkash_bridge.py render` usa **`--via-png` no Windows** e empacota a sequência PNG via FFmpeg (`h264_amf`, `qtrle` ou `prores_ks`) — mantendo a pipeline 100% funcional no PC.
- **Importação parcial de legado:** o Nakkash aceita projetos `.aep`, `.prproj`, `.fcpxml`, `.motn`, `.drp`, `.mogrt`, `.moti` e Lottie (`.json`/`.lottie`), imprimindo o que foi migrado e o que ficou de fora.
