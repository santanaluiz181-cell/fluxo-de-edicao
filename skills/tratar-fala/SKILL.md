---
name: tratar-fala
description: "Cirurgia de fala e remoção inteligente de pausas (/tratar-fala): encurta respirações preservando sibilantes e final das sílabas, aplica time-stretch WSOLA preservando o tom e gera fala-tratada.wav, fala-tratada.mp4 e palavras.json sincronizados em GPU Vulkan."
---

# Tratar a Fala Gravada (`tratar-fala`)

> Base original: Felipe Martins ([ofelipemart.substack.com](https://ofelipemart.substack.com/p/as-tres-skills-pra-editar-seus-videos)), turbinada para **GPU Vulkan Whisper (`gpu_asr.py`) + AMD `h264_amf`**.

Leia o idioma em `~/.gemini/meu-video/perfil.md` e o ritmo em `~/.gemini/meu-video/estilo.md` (com fallback em `~/.claude/meu-video/`).
- Fala pausada -> `--vel 1.0` com margem maior.
- Fala ágil (padrão quando o criador deixa por sua conta) -> `--vel 1.15`. Informe sempre o ajuste escolhido.

## Execução na Pasta do Vídeo

Preserve o arquivo original intacto em `01_ingest_bruto/` (ou `brutos/`) e rode:

```powershell
python "C:\Users\tharcio\.gemini\config\skills\tratar-fala\scripts\tratar.py" "brutos/tomada.mov" --saida fala --vel 1.15 --idioma pt
```

### O que o script faz em cadeia

1. **Transcrição GPU-first:** usa `gpu_asr.py` (FFmpeg `whisper.cpp` em `ggml_vulkan` na RX 6600 com `word_timestamps=True` / `max_len=1`), recorrendo a `faster-whisper` só se o filtro Vulkan estiver indisponível ou se o usuário passar `--transcricao palavras-brutas.json`.
2. **Detecção periódica + sibilantes:** mede periodicidade por autocorrelação, centróide espectral (`> 3000 Hz` protege `s`, `f` e `x` adjacentes), cauda vocálica e gate dinâmico para nunca picotar finais de palavras nem falas sopradas reconhecidas no ASR.
3. **WSOLA preservando timbre:** aplica `atempo` com crossfade curto (`fade`) nos cortes para não dar clique de edição.
4. **Remapeamento exato + vídeo quantizado:** remapeia cada palavra para o novo relógio contínuo (`palavras.json`), corta e re-encoda o vídeo via GPU (`h264_amf` -> `h264_nvenc` -> `h264_qsv` -> fallback `libx264`).

### Parâmetros Úteis

- `--margem 0.18`: deixa a fala respirar mais (em segundos do bruto).
- `--pausa 0.55`: mexe apenas nos silêncios longos.
- `--termos "nomes, marcas"`: guia reconhecimento de nomes próprios no Whisper.
- `--transcricao arquivo.json`: reutiliza transcrição revisada no relógio do bruto (`[{txt, ini, fim}]`).
- `--encoder cpu`: força `libx264` se o encoder de hardware falhar em dimensões incomuns.

## Entrega & Revisão

Saída em `fala/` (nunca sobrescreve pasta já ocupada; para testar ajustes use `--saida fala-v2`):
- `fala-tratada.wav` (`48 kHz` mono)
- `fala-tratada.mp4` (quando a entrada tem vídeo)
- `palavras.json` (relógio pós-corte + mapeamento `trechos`)
- `relatorio.md` (timestamps das emendas para conferência auditiva rápida)

Siga com [`/editar-video`](../editar-video/SKILL.md) (fast-cut FFmpeg) ou [`/fluxo-de-edicao`](../fluxo-de-edicao/SKILL.md) (4 mãos no FilmCraft + EffectCraft + Motlab).
