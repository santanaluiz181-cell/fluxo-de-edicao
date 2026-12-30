# Portões de Áudio & QA Final

## 1. Organização das Trilhas de Áudio (`48 kHz`)

| Trilha | Conteúdo | Nível / Tratamento |
|---|---|---|
| `A1` | Narração / Diálogo principal | ClearerVoice / EQ limpa, alvo `-16 LUFS` antes da soma |
| `A2` | Som ambiente / Live original | Reduzido sob `A1` (`-18` a `-24 dB` relativo) |
| `A3` | Música / Trilha sonora | `sidechaincompress` controlado por `A1` (`-10` a `-14 dB` ducking), crossfades em loops |
| `A4` | SFX (`earshot-audio` / papel / clicks) | Atenuar SFX repetitivos (`-6` a `-8 dB` após abertura) para não cansar o espectador |

## 2. Meta de Masterização EBU R128

- **Loudness Integrado:** `-14.0 LUFS` (`±0.5 LU`)
- **True Peak Máximo:** `<= -1.5 dBTP`
- **Loudness Range (LRA):** `4.0` a `9.0 LU` (documental / redes sociais)

Verificação via FFmpeg:
```powershell
ffmpeg -i "08_master_final/master.mp4" -af "loudnorm=I=-14:TP=-1.5:LRA=7:print_format=summary" -f null -
```

## 3. Dinâmica de Música por Tramos & Anti-Repetição de SFX

| Tramo dramático | Modo em `montar.py` (`musica.tramos`) | Regra de SFX |
|---|---|---|
| Problema / abertura | `pulso` (recuado + golpes soltos) | Textura leve ou impacto seco único |
| Segredo / bastidor | `ganhoDb` grave (`-26` a `-30 dB`) | Quase silêncio |
| Pergunta | `silencio` (corte seco suave) | Zero SFX competindo com a fala |
| Revelação | `tema` (`+4 dB` relativo ao base, com *ducking*) | *Riser* antes + impacto exato na palavra |
| Nome-chave / capítulo | `silencio` curto + retorno | Um único golpe grave |
| Pedido / CTA | `normal` (com *ducking*) | Transição limpa |

- **Regra anti-fadiga:** nunca repita o mesmo arquivo ou `tag` de SFX em dois eventos consecutivos (validado automaticamente por `montar.py --validar`).

## 4. Checklist Objetivo Antes do Done

1. **Zero corte seco de fala:** conferir pontas de entrevistas e lives em milissegundos (sem cortar sílaba inicial ou palavra final).
2. **Safe zones e escala de legenda:** verificar via `render_preview` se rostos ou terços inferiores ficam cobertos; em `16:9`, a legenda deve escalar pela **altura** (`h`), nunca pela largura (`w`).
3. **Zero frase duplicada:** não deixar legenda ASS repetir o texto de *title cards* / overlays cinéticos (`suprimirLegenda: true` ou `ocultarComCamadas: true`).
4. **Recortes limpos e ancorados:** validar PNG/WebP/MOV alfa via `python scripts/cutout_qa.py <arquivo> --require-grounded` (zero faixa vazia embaixo, zero halo claro, zero buracos internos).
5. **Contraste adaptativo:** texto escuro sobre papel limpo; texto claro com sombra sobre sujeito ou fundo escuro.
6. **Ordem de camadas:** `V3` (Alfa) > `V2` (B-roll/fotos) > `V1` (A-roll).
7. **Higiene de GPU e Cache:** ASR, OCR e decode rodados em GPU (`Vulkan`/`d3d11va`/`DirectML`) com temporários em `E:\ferramentas\.cache_env\`.
8. **Testes & Verificação:** validar arquivos gerados com `ffprobe` (duração, áudio `48000 Hz`, pixel format `yuv420p` no master final de entrega).
9. **Gate `06. Inspector` pós-render (contact-sheet):** rodar `python scripts/frame_inspector.py "<arquivo>" --out-dir "<pasta_review>" --frames 16 --audio-check --strict` para gerar `contact_sheet.png`, `inspection_report.json` e `review.md`. Nenhum frame `REDO` pode ir ao master/cliente; após corrigir, re-executar com `--previous-report` para registrar `REDO → FIXED`.
