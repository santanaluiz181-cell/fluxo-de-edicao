# Matriz de Decisão — Motores do MotionClone (Trilha A + Trilha B)

## Seleção de Motor por Caso de Uso

| Caso de Uso | Motor / Trilha | Requisito GPU | Saída para o FilmCraft |
|---|---|---|---|
| Clonar trajetória de câmera ou movimento orgânico em vídeo fotorrealista (`T2V`/`I2V`/`Sketch`) | **Trilha A — `LPengYang/MotionClone`** (`scripts/motionclone_runner.py`) | **NVIDIA CUDA** (local RX 6600 prepara `.jsonl` para Colab/RunPod) | `.mp4` gerado -> track `V1` ou `V2` |
| Lower-third estilizado, flares, câmera AE, blur de movimento, máscaras keyframed | **Trilha B — `EffectCraft`** (`:9877`) | **100% Local** (Rust DX12/Vulkan RX 6600) | `.mov` ProRes 4444 (RGBA) -> track `V3` |
| Animação matemática em `<canvas>`, beat-sync milimétrico, rastreamento de objeto no vídeo | **Trilha B — `Motlab`** (`E:\ferramentas\motlab`) | **100% Local** (Node + Chrome + Python) | Vídeo alfa / stills -> track `V3` |
| Tipografia editorial multi-linha, cartões estilo jornal/UI, gráficos SVG/HTML | **Trilha B — `HyperFrames`** | **100% Local** | Render determinístico com alfa -> track `V3` |
| Relógio rítmico e triggers exatos em batidas musicais (`frame`, `filmcraft_ticks`, `spring`) | **`/huashu-motion`** (`scripts/beat_sync_bridge.py`) | **100% Local** (NumPy + SciPy WAV) | `huashu_beat_map.json` + `markers.csv` |
| Efeitos sonoros nos cortes/transições (`impact` no downbeat, `pop` no upbeat) | **`earshot-audio`** | **100% Local** | `.wav` `48 kHz` -> track `A4` |

## Modos de Fidelidade (Trilha B — `/reanimate`)

1. **`motion-faithful`:** replica timing, aceleração (`cubic-bezier`/spring) e batidas (`±80 ms`), aplicando paleta e tipografia do `DESIGN_SPEC.md` do projeto.
2. **`structural-faithful`:** extrai o esqueleto paramétrico (`1 esqueleto -> N variações`) parametrizando títulos, fotos e cores por cena.
3. **`pixel-faithful`:** reservado para UI própria quando a fidelidade visual exata é desejada.

## Regras de Integridade

- **Regra CUDA Honesta:** nunca tentar simular inferência de difusão do `LPengYang/MotionClone` sem NVIDIA CUDA; `--execute` falha rápido com diagnóstico explícito e gera pacote pronto para nuvem/workstation NVIDIA.
- **Regra Anti-Slop:** se a referência usar gradientes genéricos sem critério, preserve apenas o easing/timing e aplique re-skin completo via `/human-craft-frontend`.
