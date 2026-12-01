# Guia de Render Local (`montar.py` + `animar.mjs`)

Requisitos: Python `3.10+`, `ffmpeg` + `ffprobe` com filtro `ass` (`libass`). Para animações HTML transparentes: Node `18+` e `playwright` (usa automaticamente local ou fallback em `E:/ferramentas/motlab/node_modules`).

## Estrutura de `edicao/montagem.json`

```json
{
  "largura": 1080,
  "altura": 1920,
  "fps": 30,
  "base": "fala/fala-tratada.mp4",
  "enquadramento": "conter",
  "fundo": "#151515",
  "legenda": {
    "fonte": "Arial",
    "tamanho": 64,
    "cor": "#FFFFFF",
    "destaque": "#F5BD42",
    "corContorno": "#151515",
    "contorno": 3,
    "posicao": "baixo",
    "margem": 230,
    "palavrasPorVez": 4
  },
  "camadas": [
    {"arquivo": "edicao/detalhe.mov", "inicio": 1.25, "fim": 2.75, "largura": 760, "x": 160, "y": 260}
  ],
  "musica": {
    "arquivo": "brutos/trilha.wav",
    "ganhoDb": -20
  }
}
```

- **Voz em off sem vídeo base:** defina `"base": null` para compor fotos/vídeos sobre `"fundo"`, sempre guiados pelo áudio `fala/fala-tratada.wav`.
- **Enquadramento:** `"conter"` preserva imagem inteira com letterbox; `"preencher"` recorta preenchido no quadro.
- **Legendas:** `"legenda": false` desliga; `"destaque"` muda a cor da palavra ativa no instante falado; `"posicao"` aceita `alto`, `centro` ou `baixo`.
- **Encoders GPU:** `montar.py` testa automaticamente `h264_amf` (AMD RX 6600) -> `h264_nvenc` -> `h264_qsv` -> `libx264` (`--encoder cpu` disponível para dimensões especiais).

## Animações HTML Transparentes (`window.quadro(t)`)

Crie uma página HTML determinística em `edicao/cena.html` expondo `window.quadro = t => { ... }` (inclusive para `t = 0`), depois gere `.mov` (`qtrle` + canal alfa `argb`):

```powershell
node "C:\Users\tharcio\.gemini\config\skills\editar-video\scripts\animar.mjs" "<projeto>\edicao\cena.html" "<projeto>\edicao\detalhe.mov" 600 180 1.5 30
```

O `.mov` gerado entra tanto em `montagem.json` (`camadas`) quanto na track `V3` do **FilmCraft**.
