---
name: motionclone
description: Clonagem e recriação autoral de movimento em Trilha Dupla (/motionclone): Trilha A com LPengYang/MotionClone (ICLR 2025, transferência generativa de câmera/objeto em CUDA/Colab) e Trilha B local com /watch-video, /reanimate, /huashu-motion e /human-craft-frontend reconstruído em EffectCraft, Motlab ou HyperFrames na track V3 do FilmCraft.
---

# MotionClone — Arquitetura em Trilha Dupla (Generativa + Motion Graphics)

Combina o framework oficial [`LPengYang/MotionClone`](https://github.com/LPengYang/MotionClone) (clonagem de movimento em vídeo por atenção temporal esparsa) com o pipeline gráfico local `/reanimate` + `/watch-video` + `/huashu-motion` + `/human-craft-frontend`, mantendo honestidade estrita de hardware.

## Diagnóstico de Hardware Antes de Escolher a Trilha

| Trilha | Tecnologia Base | GPU Local (AMD RX 6600) | Saída no FilmCraft |
|---|---|---|---|
| **Trilha A — Vídeo Generativo (`LPengYang/MotionClone`)** | Difusão Stable Diffusion 1.5 + AnimateDiff v3 + SparseCtrl (`E:\ferramentas\MotionClone`) | Exige NVIDIA CUDA (`pytorch-cuda=11.8`). Localmente roda preparo/validação via `scripts/motionclone_runner.py` para executar em máquina NVIDIA ou Colab/RunPod | Clipes gerados (`.mp4`) em `V1` / `V2` |
| **Trilha B — Motion Graphics / UI / Cartões** | `/watch-video` GPU + `/reanimate` + `/huashu-motion` + `/human-craft-frontend` -> `EffectCraft` / `Motlab` / `HyperFrames` | **100% local e nativo** (Vulkan / DirectML / DirectX 12 / Rust / Chrome) | `ProRes 4444` Alfa em `V3` + SFX em `A4` |

---

## Trilha A — Vídeo Generativo (`LPengYang/MotionClone`)

Use quando precisar clonar **movimento real de câmera** (`t2v_camera`) ou **movimento físico de objetos/cena** (`t2v_object`, `i2v_rgb`, `i2v_sketch`) em vídeo realista gerado a partir de prompt/imagem.

1. Verifique ambiente local:
   ```powershell
   python E:\fluxo-de-edicao\scripts\motionclone_runner.py --check-env --mode t2v_camera
   ```
2. Gere o job `.jsonl` validado e o comando exato de inferência:
   ```powershell
   python E:\fluxo-de-edicao\scripts\motionclone_runner.py --mode t2v_camera --video "01_ingest_bruto/ref.mp4" --prompt "Aerial camera gliding over temple roof" --out-jsonl "05_assets_alfa/mc_job.jsonl"
   ```
3. Se houver NVIDIA CUDA + checkpoints (`StableDiffusion`, `Motion_Module`, `SparseCtrl`), rode com `--execute`; caso contrário (RX 6600 local), execute o `.jsonl` + comando impresso no Colab/RunPod e importe o `.mp4` resultante no `FilmCraft`.

---

## Trilha B — Motion Graphics / UI / Editorial (100% Local em RX 6600)

### Passo 1 — Ingestão Multimodal da Referência
- **Vídeo (MP4, Reels, YouTube):** execute `/watch-video` em GPU (`tools/watch_video.py --gpu auto --ocr-dml --transcribe`).
- **Página Web / UI animada:** execute [`reanimate`](../reanimate/SKILL.md) (`capture.ts`, `frames.ts`, `sheet.ts`, `easing.ts`).

### Passo 2 — Blueprint de Movimento & Relógio Rítmico (`/huashu-motion`)
Documente em `.reanimate/<slug>/spec.md` e sincronize batidas musicais com `scripts/beat_sync_bridge.py`:
```powershell
python E:\fluxo-de-edicao\scripts\beat_sync_bridge.py --wav "07_audio_mix/trilha.wav" --fps 30 --out "02_decupagem_asr/huashu_beat_map.json" --markers-csv "06_timeline_filmcraft/markers.csv"
```
Use `hard_cut` (`stiffness: 300, damping: 20`) nos downbeats e `scale_bump` (`1.0 -> 1.08 -> 1.0`) nos upbeats.

### Passo 3 — Re-skin Autoral Obrigatório (`/human-craft-frontend`)
**Nunca copie paleta, fonte ou marca da referência.** Aplique os **Gates 1–3** de [`human-craft-frontend`](../human-craft-frontend/SKILL.md) gravando `00_estilo_e_rulebooks/DESIGN_SPEC.md`.

### Passo 4 — Escolha do Motor e Reconstrução
Consulte [references/motionclone-engine-matrix.md](references/motionclone-engine-matrix.md) (`EffectCraft :9877`, `Motlab renderAt(t)` ou `HyperFrames`).

### Passo 5 — Render Alfa + SFX + Timeline (`V3`)
1. Exporte com canal alfa (`ProRes 4444` RGBA) para `05_assets_alfa/`.
2. Dispare SFX (`impact` / `pop`) via `earshot-audio` nos frames exatos do `huashu_beat_map.json` para `A4`.
3. Importe na track `V3` do `FilmCraft` (`:9876`) alinhado em ticks (`254_016_000_000 / sec`).

### Passo 6 — Auditoria Visual & Temporal
Compare frames-chave via `reanimate/scripts/compare.ts` (`±80 ms` de fidelidade cinética e zero cópia literal da superfície de referência).
