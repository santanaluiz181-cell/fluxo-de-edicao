# Matriz de Decisão — Motores do MotionClone

## Qual Motor Escolher Após Decupar a Referência

| Tipo de Efeito Clonado | Motor Recomendado | Por quê? | Saída para o FilmCraft |
|---|---|---|---|
| Lower-third estilizado, flares, câmera, blur de movimento, máscaras keyframed | **EffectCraft** (`:9877`) | Compositor AE-class nativo em Rust; exporta `ProRes 4444` direto sem FFmpeg | `.mov` ProRes 4444 (RGBA) na track `V3` |
| Animação matemática em `<canvas>`, beat-sync milimétrico, rastreamento de objeto no vídeo | **Motlab** (`E:\ferramentas\motlab`) | `renderAt(t)` determinístico + detector de eventos + viewer interativo | Vídeo alfa / stills na track `V3` |
| Tipografia editorial multi-linha, cartões estilo jornal/UI, gráficos SVG/HTML | **HyperFrames** | Domínio total de CSS Grid/Flex, fontes web e SVG animáveis | Render determinístico com alfa -> `V3` |
| Efeitos sonoros nos cortes/transições (risers, clicks, impactos) | **Earshot Audio DSP** | Síntese procedural sincronizada aos frames exatos dos beats | `.wav` `48 kHz` na track `A4` |

## Modos de Fidelidade (herdando protocolo `/reanimate`)

1. **`motion-faithful` (padrão para vídeos editados):** replica o *timing*, aceleração (`cubic-bezier`/spring) e cadência de cortes (`±80 ms`), usando a paleta e tipografia do `DESIGN_SPEC.md` do projeto.
2. **`structural-faithful` (para templates reutilizáveis):** extrai o esqueleto paramétrico (`1 esqueleto -> N variações`) parametrizando títulos, fotos e cores por cena.
3. **`pixel-faithful` (apenas UI técnica própria):** só quando o objetivo for reproduzir fielmente um componente do próprio sistema sem alteração estética.

## Regra Anti-Slop

Se a referência original usar gradientes genéricos roxo/ciano sem propósito ou brilho excessivo de IA, descarte a superfície na Etapa 3 (`/human-craft-frontend`) e mantenha apenas a curva de movimento e o timing.
