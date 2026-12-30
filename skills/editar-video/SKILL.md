---
name: editar-video
description: "Monta ou revisa um vídeo falado (/editar-video) com fala tratada, legendas ASS palavra-por-palavra com destaque, trilha e animações HTML transparentes em AMD h264_amf, ou entrega os insumos prontos para FilmCraft/EffectCraft/Motlab."
---

# Editar Vídeo com Fala Tratada (`editar-video`)

> Base original: Felipe Martins ([ofelipemart.substack.com](https://ofelipemart.substack.com/p/as-tres-skills-pra-editar-seus-videos)), adaptada para **AMD `h264_amf`** e **Studio 4-Mãos (`FilmCraft` + `EffectCraft` + `Motlab`)**.

Quando o usuário pedir edição rápida de vídeo falado ou preview montado:

1. **Leia perfil e estilo:** busque `~/.gemini/meu-video/perfil.md` e `~/.gemini/meu-video/estilo.md` (ou `00_estilo_e_rulebooks/DESIGN_SPEC.md`, com fallback em `~/.claude/meu-video/`). Se faltar estilo, valide antes de renderizar (onde publica, posição segura de legenda sem cobrir rosto/mãos, cores e quando entra animação).
2. **Base de fala tratada:** use `fala/fala-tratada.wav` e `fala/palavras.json` (e `fala/fala-tratada.mp4` quando houver imagem). Se só houver bruto, rode [`/tratar-fala`](../tratar-fala/SKILL.md) uma vez — nunca reaplique velocidade em base já tratada.
3. **Cortes orientados pelo texto:** ancore camadas, zooms e inserts nos tempos exatos de `palavras.json`. Se faltar mídia para ilustrar uma explicação abstrata, use [`templates/editorial-16x9.html`](templates/editorial-16x9.html) (P&B editorial), [`templates/vox-explainer.html`](templates/vox-explainer.html) (estilo Vox) ou [`templates/modular-crew-scene.html`](templates/modular-crew-scene.html) (cena modular de 6 papéis) via [`render.md`](render.md) + `scripts/animar.mjs` — ou peça ao `EffectCraft`/`Motlab` se exigir 3D/tracking. Antes de inserir recortes PNG/WebP/MOV alfa, valide com `scripts/cutout_qa.py --require-grounded`.
4. **Composição rápida (`montagem.json`):** escreva `edicao/montagem.json` seguindo [`render.md`](render.md) (use `suprimirLegenda: true` em *title cards*, `musica.ducking` + `tramos`, `sfx` sem repetição consecutiva e `chunkSegundos` para vídeos longos). Valide antes com `--validar` e rode:
   ```powershell
   python "C:\Users\tharcio\.gemini\config\skills\editar-video\scripts\montar.py" "<pasta do vídeo>"
   ```
   O encoder detecta automaticamente GPU (`h264_amf` -> `h264_nvenc` -> `h264_qsv` -> `libx264`), escala legendas corretamente em `9:16` e `16:9`, e gera versões incrementais (`edicao/final/video-v01.mp4`, `v02`...).
5. **Handoff opcional para Coedição 4-Mãos (`/fluxo-de-edicao`):** para polimento fino na timeline interativa, importe `fala/fala-tratada.mp4`, o `.mov` transparente de `animar.mjs` (track `V3`) e os marcadores de `/huashu-motion` direto no **FilmCraft** (`:9876`).
6. **Auditoria obrigatória antes de entregar:** rode `python scripts/frame_inspector.py "<video_final>" --out-dir "<pasta>/edicao/review" --frames 16 --audio-check --strict` (contact sheet + `review.md` `REDO → FIXED`), confira contorno/posição da legenda (zero duplicação com *title card*), valide recortes com `cutout_qa.py` e confirme `ffprobe` (vídeo + áudio `48 kHz`).
