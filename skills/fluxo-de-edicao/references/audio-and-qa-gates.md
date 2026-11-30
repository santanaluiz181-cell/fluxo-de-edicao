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

## 3. Checklist Objetivo Antes do Done

1. **Zero corte seco de fala:** conferir pontas de entrevistas e lives em milissegundos (sem cortar sílaba inicial ou palavra final).
2. **Safe zones de legenda:** verificar via `render_preview` se rostos ou terços inferiores ficam cobertos por legendas.
3. **Ordem de camadas:** `V3` (Alfa) > `V2` (B-roll/fotos) > `V1` (A-roll).
4. **Higiene de GPU e Cache:** ASR, OCR e decode rodados em GPU (`Vulkan`/`d3d11va`/`DirectML`) com temporários em `E:\ferramentas\.cache_env\`.
5. **Testes & Verificação:** validar arquivos gerados com `ffprobe` (duração, áudio `48000 Hz`, pixel format `yuv420p` no master final de entrega).
