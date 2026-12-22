# Direção Editorial 16:9 & Long-Form (`Paper / Dark Cutout`)

Guia prático para aplicar direção de arte editorial de alto impacto — inspirada no formato *monocromático + 1 acento + recorte atuando a frase* (referência conceitual: análise do vídeo *Doctor Doom / RUSH*) — **adaptada para 16:9 horizontal e vídeos de maior duração (8–30+ min)**, mantendo um modo compacto para Reels/Shorts (`9:16`).

> **Princípio central:** a imagem **atua** a frase; ela nunca apenas decora o texto.

---

## 1. Taxonomia Visual: O Que Mostrar em Cada Frase

Antes de gerar asset ou escolher B-roll, faça **3 perguntas** para cada ideia do roteiro:
1. Existe **prova real** (foto, notícia, print, arquivo, documento)? Se existir, ela vem primeiro.
2. Se for abstrato, **qual objeto físico representa isso no mundo real**?
3. **O que esse objeto *faz* exatamente na palavra-chave?** (vira, cai, quebra, apaga, fecha, abre).

| Tipo da frase | O que vai na tela | Exemplo de ação na palavra-chave |
|---|---|---|
| **Nomeia pessoa** | Pessoa real recortada (vídeo/foto real) | Foca na entrada da palavra + micro *push* |
| **Fato real / prova** | Foto, manchete, documento, arquivo | Zoom/recorte destacando a linha ou foto + *grade/selo* |
| **Ideia abstrata** | Objeto de estúdio atuando o conceito | *"risco"* → carta vira · *"segredo"* → estátua/gesto de silêncio · *"acabou"* → TV desliga · *"tempo"* → ampulheta |
| **Escala / algo enorme** | Parede / mosaico de cenas | Grid multi-frame em paralaxe leve |
| **Pergunta** | Espaço vazio / silhueta / sem resposta | Fundo escuro limpo, objeto vazio + corte seco de música |
| **Cifra / dinheiro** | Número monumental + elemento físico | Contagem rápida ou notas/moedas cruzando o quadro |
| **Comparação / cronologia / processo** | **Data-viz editorial** (`HyperFrames` / `Motlab`) | Linha do tempo, gráfico SVG limpo, mapa ou diagrama |
| **Nome-chave / capítulo** | Tela escura + tipografia display gigante | Silêncio curto + 1 impacto grave único |

**Regra negativa (anti-slop):** nunca use **ícone genérico, emoji ou bloco extra de texto** no lugar de uma imagem real ou de um gráfico editorial de verdade.

---

## 2. Macro-Ritmo em Ondas (9:16 Curto vs. 16:9 Long-Form)

Cortar a cada 1,5 s durante 15 minutos gera fadiga cognitiva e explode custo de produção (`540+` recortes). Use **energia em ondas**:

| Faixa / Bloco | `9:16` Curto (30–60 s) | `16:9` Long-Form (8–30 min) | Motor recomendado |
|---|---|---|---|
| **Hook (0–45 s)** | 1,2–2,0 s por ideia | **1,5–2,8 s por ideia** (alta densidade) | `animar.mjs` + `editorial-16x9.html` / `FilmCraft` |
| **Desenvolvimento / explicação** | 1,5–2,5 s | **4–8 s por plano** (A-roll, B-roll documental, *Ken Burns*, mapas/gráficos) | `FilmCraft` + `HyperFrames` + `Motlab` |
| **Abertura de capítulo / virada** | 1,5 s | **2–4 s** (tela escura + título monumental + troca de trilha) | `editorial-16x9.html` (`center-title`) / `EffectCraft` |
| **Clímax / prova central** | 1–1,8 s | **1,8–3 s** (sequência curta de alto impacto com *riser* + silêncio) | `EffectCraft` / `FilmCraft` / `Blender` |
| **Fecho / CTA** | 2–3 s | **4–6 s** (respiro, volta do tema musical, um único pedido) | `FilmCraft` |

---

## 3. Composição `16:9` & Polaridade Claro/Escuro

### Layout (em vez de empilhar verticalmente)
Em `1920x1080`, empilhar *"texto em cima / objeto embaixo"* desperdiça as laterais. Use **assimetria editorial 60/40 (regra dos terços)**:
- **`split-left`:** recorte ancorado na base à esquerda (saindo pela borda inferior) + tipografia à direita.
- **`split-right`:** tipografia à esquerda + recorte ancorado na base à direita.
- **`center-title`:** tela cheia limpa (escura ou clara) para *Nome-Chave*, *Abertura de Capítulo* ou *Revelação*.
- **`question-void`:** objeto/silhueta minimalista + amplo espaço negativo.
- **Depth layering:** quando couber, a palavra-chave gigante pode passar **parcialmente atrás** do recorte (com contraste seguro e sem tornar a leitura ambígua).

### Polaridade alternada por ato (evita fadiga no monitor/TV)
Papel claro `#F2EFE9` brilhando por 15 minutos cansa a vista. Alterne por função dramática:
- **Claro (Papel `#F2EFE9` + textura sutil):** arquivo, contexto, história, provas, explicação.
- **Escuro (Carvão `#111214` + vinheta leve):** segredo, pergunta, nome-chave, capítulo, revelação.

### Cor controlada
- Base em **P&B (escala de cinza com bom contraste)** + **1 cor-mestre viva** (`--accent`, ex.: verde `#2F8F5B`, âmbar `#D97706`, azul `#2563EB`).
- Em vídeos longos, permita no máximo **1 cor semântica rara de oposição** (ex.: ganho vs. risco/queda). Nunca vire paleta arco-íris.

### Contraste adaptativo & anti-duplicação
- Texto sobre **papel limpo** → tinta escura (`#141517`).
- Texto sobre **fundo escuro ou sobre sujeito** → tinta clara (`#F5F3EE`) com sombra sutil.
- **Cada frase aparece uma única vez:** ative `suprimirLegenda: true` nas camadas `montar.py` que já exibem tipografia cinética (ou `ocultarComCamadas: true` na legenda global).

---

## 4. Recortes (Cutouts) & Validação Automática

1. **Pessoas:** prefira frames de vídeos/fotos reais. **Objetos isolados:** prefira fotos de estúdio ou fundo limpo.
2. **Grounding obrigatório:** todo sujeito em pé nasce **fora da borda inferior** (`bottom: -2px` ou além). Se terminar no ar com faixa vazia embaixo, quebra a ilusão.
3. **Zero halo / zero buraco:** antes de renderizar em lote, valide cutouts transparentes com:
   ```powershell
   python E:\fluxo-de-edicao\scripts\cutout_qa.py "05_assets_alfa\pessoa.png" --require-grounded
   ```
4. **Extração local de matte (RX 6600):** para recorte em vídeo/still sem depender de nuvem paga, use matte do `Motlab` ou segmentação local (ex.: `BiRefNet`/`RMBG`/`SAM` em DirectML/ONNX) e passe o PNG/frame resultante no `cutout_qa.py`.
5. **Direitos / Fair Use (long-form monetizado):** evite depender de clipes crus longos de terceiros; prefira frames tratados (P&B, grão, recorte, paralaxe curta), arquivo público, bancos licenciados ou cenas próprias (`Blender` / `MotionClone`).

---

## 5. Física de Movimento

- **Entrada padrão de destaque:** *blur-in → foco nítido exatamente na palavra-chave* (`expo-out` rápido na saída, freio longo).
- **Câmera viva:** *camera push* sutil no impacto da palavra-chave + *breathing*/micro-tremor contínuo e determinístico (nenhum frame morto em cenas editoriais).
- **Proibido como padrão:** *slide-in* lateral seco (estética de apresentação de slides).
- **Contenção para long-form:** reserve *flash* curto + *push* forte para viradas de ideia e aberturas de capítulo. No miolo, use cortes secos, *L-cut*/*J-cut* de áudio e paralaxe suave 2.5D.

---

## 6. Som Narrativo por Tramos (Guia Rápido)

| Momento dramático | Direção de música (`tramos`) | Foley / SFX (`sfx`) |
|---|---|---|
| **Problema / tensão inicial** | Golpes soltos + ar (`pulso` ou `-16 dB`) | Textura sutil, impacto seco único |
| **Segredo / bastidor** | Cai tudo, fica pulso grave (`-26` a `-30 dB`) | Silêncio relativo + grave contido |
| **Pergunta** | Corte seco / silêncio (`silencio`) | Quase zero SFX — deixa a voz respirar |
| **Revelação** | Entra tema cheio (`tema`, sobe com *sidechain*) | *Riser* curto antes + impacto na palavra |
| **Nome-chave / capítulo** | Silêncio breve + 1 golpe único | Hit grave único (nunca repetir seguido) |
| **Pedido / CTA** | Volta trilha principal com ducking | Transição limpa sem poluir a voz |

> **Regra de ouro:** se uma única palavra da narração ficar difícil de entender, a mixagem falhou. Use `ducking: true` (`sidechaincompress` guiado pela voz), **nunca repita o mesmo SFX consecutivamente** e masterize o final em `-14 LUFS` / `-1.5 dBTP`.

---

## 7. Checklist Pré-Entrega

- [ ] Nenhum título cortado, espremido ou colado na borda (`safe margin` de ~6%).
- [ ] Nenhuma letra tapada pelo recorte sem contraste adequado.
- [ ] Nenhum recorte flutuando (faixa vazia embaixo), com halo claro ou buracos internos (`cutout_qa.py`).
- [ ] Nenhuma frase repetida entre legenda ASS e *title card* (`ocultarComCamadas` / `suprimirLegenda`).
- [ ] Nenhum SFX repetido em dois eventos consecutivos (validado por `montar.py --validar`).
- [ ] Legenda em `16:9` proporcional à **altura** (`h`), não inflada pela largura (`w`).
- [ ] Voz 100% inteligível em fone e alto-falante de celular (`-14 LUFS`, `48 kHz`).
