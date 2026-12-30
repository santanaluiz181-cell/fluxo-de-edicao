# Guia de Render Local (`montar.py` + `animar.mjs`)

Requisitos: Python `3.10+`, `ffmpeg` + `ffprobe` com filtro `ass` (`libass`). Para animações HTML transparentes: Node `18+` e `playwright` (usa automaticamente local ou fallback em `E:/ferramentas/motlab/node_modules`).

## Estrutura de `edicao/montagem.json` (`16:9` / Long-Form)

```json
{
  "largura": 1920,
  "altura": 1080,
  "fps": 30,
  "base": "fala/fala-tratada.mp4",
  "enquadramento": "conter",
  "fundo": "#111214",
  "normalizar": true,
  "chunkSegundos": 60,
  "legenda": {
    "fonte": "Arial",
    "fonteDestaque": "Georgia",
    "cor": "#FFFFFF",
    "destaque": "#2F8F5B",
    "destaqueItalico": true,
    "corContorno": "#121212",
    "posicao": "baixo",
    "palavrasPorVez": 4,
    "ocultarComCamadas": false
  },
  "camadas": [
    {
      "arquivo": "edicao/detalhe.mov",
      "inicio": 1.25,
      "fim": 3.45,
      "largura": 1920,
      "x": 0,
      "y": 0,
      "suprimirLegenda": true
    }
  ],
  "musica": {
    "arquivo": "brutos/trilha.wav",
    "ganhoDb": -18,
    "ducking": true,
    "tramos": [
      {"inicio": 8.0, "fim": 10.5, "modo": "silencio", "fadeSeg": 0.15},
      {"inicio": 10.5, "fim": 18.0, "modo": "tema", "fadeSeg": 0.25}
    ]
  },
  "sfx": [
    {"arquivo": "sfx/papel.wav", "tempo": 1.25, "ganhoDb": -6, "tag": "papel"},
    {"arquivo": "sfx/impacto_grave.wav", "tempo": 10.5, "ganhoDb": -4, "tag": "hit_grave"}
  ]
}
```

- **Voz em off sem vídeo base:** defina `"base": null` para compor fotos/vídeos sobre `"fundo"`, sempre guiados pelo áudio `fala/fala-tratada.wav`.
- **Enquadramento:** `"conter"` preserva imagem inteira com letterbox; `"preencher"` recorta preenchido no quadro.
- **Legendas proporcionais (9:16 e 16:9):** se `"tamanho"`, `"margem"` e `"contorno"` forem omitidos, `montar.py` escala pela **largura** em vertical (`h > w`) e pela **altura** em horizontal (`w >= h`, ~`56 px` em `1920x1080`). `"fonteDestaque"` e `"destaqueItalico": true` aplicam dupla tipografia (ex.: frase sans + palavra-chave em serifa itálica). Use `"suprimirLegenda": true` por camada (ou `"ocultarComCamadas": true` global) para impedir frase duplicada com *title cards*. `"legenda": false` desliga tudo.
- **Música por tramos & Ducking:** `"ducking": true` (padrão) aplica `sidechaincompress` guiado pela voz em `48 kHz` estéreo. `"tramos"` aceita `modo` (`normal`, `pulso`, `silencio`, `tema`) ou `"ganhoDb"` explícito com crossfade (`fadeSeg`).
- **SFX anti-repetição:** `montar.py` rejeita automaticamente dois SFX consecutivos com o mesmo `arquivo` ou `tag` (use `"permitirRepetir": true` somente quando intencional).
- **Vídeos longos (chunks):** vídeos com `> 12` camadas, duração `> 180 s` ou `"chunkSegundos"` definido renderizam em segmentos de vídeo independentes (evitando estouro de RAM/FDs no `filter_complex`), concatenam com `-c:v copy` e muxam **uma única faixa de áudio contínua** sem emendas.
- **Normalização final:** `"normalizar": true` aplica `loudnorm=I=-14:TP=-1.5:LRA=7`.
- **Validação rápida antes de renderizar:**
  ```powershell
  python "E:\fluxo-de-edicao\skills\editar-video\scripts\montar.py" "<pasta do vídeo>" --validar
  ```
- **Encoders GPU:** `montar.py` testa automaticamente `h264_amf` (AMD RX 6600) -> `h264_nvenc` -> `h264_qsv` -> `libx264` (`--encoder cpu` disponível para dimensões especiais).

## Animações HTML Transparentes (`window.quadro(t)`)

Crie uma página HTML determinística em `edicao/cena.html` expondo `window.quadro = t => { ... }` (inclusive para `t = 0`), depois gere `.mov` (`qtrle` + canal alfa `argb`):

```powershell
node "C:\Users\tharcio\.gemini\config\skills\editar-video\scripts\animar.mjs" "<projeto>\edicao\cena.html" "<projeto>\edicao\detalhe.mov" 1920 1080 2.2 30
```

Para cenas editoriais prontas (*blur-in → foco*, *camera push*, micro-tremor determinístico, recorte ancorado na base, alternância claro/escuro/transparente), copie e configure [`templates/editorial-16x9.html`](templates/editorial-16x9.html) passando `window.CENA_CONFIG` (suporta `1920x1080` e `1080x1920` automaticamente).

Para cenas explicativas no **estilo Vox ("nada de bancada")** (fundo preto dot-grid, recortes coloridos, palavra gigante laranja atrás do sujeito, *bounding box* de camada, mapa `#2A9D8F` + pino `#E63946`, manchete destacada, caixa de prompt e câmera 2.5D), copie e configure [`templates/vox-explainer.html`](templates/vox-explainer.html) (guia em [`vox-explainer-style.md`](../fluxo-de-edicao/references/vox-explainer-style.md)).

Para cenas modulares com contratos isolados de 6 papéis (`01_asset.js`..`04_motion.js`, `05_beats.json` e QA `06_review/review.md`), use [`templates/modular-crew-scene.html`](templates/modular-crew-scene.html) (guia em [`modular-motion-crew.md`](../fluxo-de-edicao/references/modular-motion-crew.md)) e valide o vídeo gerado com `python scripts/frame_inspector.py "<video>" --out-dir "<review>" --frames 16 --strict`.

O `.mov` gerado entra tanto em `montagem.json` (`camadas`) quanto na track `V3` do **FilmCraft**.
