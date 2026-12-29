# Estilo Vox Explainer — "Nada de Bancada" (Cutout Colorido + 2.5D)

Guia operacional para vídeos explicativos, reels educativos e mini-docs no estilo **Vox** dentro do [`fluxo-de-edicao`](../../../README.md), usando [`skills/editar-video/templates/vox-explainer.html`](../../editar-video/templates/vox-explainer.html) (`window.quadro(t)` → `animar.mjs`), `scripts/cutout_qa.py`, `scripts/psd_to_collage.py` e `montar.py` / `FilmCraft`.

> **Origem da referência:** decupagem visual e de áudio fornecida pelo usuário (reel Instagram `DhaolncxVoU`, *Episódio 1: Vox*, 00:00–00:46).
> **Regra-mãe:** *nada de bancada.* Em vez de mostrar quem fala, **mostre o que está sendo falado**.

---

## 1. Os 4 Pilares Inegociáveis

| # | Pilar | Regra Visual | Como Executar no `fluxo-de-edicao` |
|---|---|---|---|
| **1** | **Recorte colorido em camadas** | Fundo preto (`#0A0B0D`) com grid de pontos discretos (*dot-grid*). Cada pessoa e cada objeto é uma **foto colorida recortada** em sua própria camada (sem forçar P&B). | Extrair/limpar PNGs RGBA, validar com `cutout_qa.py --require-grounded`, ou converter PSD/PNGs com `psd_to_collage.py`. |
| **2** | **Palavra gigante atrás da pessoa** | Só **uma** palavra-chave por beat entra gigante em **laranja** (`#F25C05`), posicionada **atrás** do recorte (`z-index` inferior ao sujeito). Todo o resto do texto é **branco, pequeno** e entra junto com a fala. | `vox-explainer.html` (`giantWord` em `z-index: 2`, `subject` em `z-index: 3`, `caption` em `z-index: 5`). Ativar `suprimirLegenda: true` no `montar.py`. |
| **3** | **Prova documental** | *Falou de um lugar, mostra o mapa.* *Falou de uma notícia, mostra a manchete.* Usar sempre prova real (ou gráfico SVG fiel aos dados — nunca inventar manchete, data ou estatística). | `proof: { type: "map" }` (mapa/região SVG em verde-água `#2A9D8F` + pino `#E63946`, ou PNG real) e `proof: { type: "headline" }` (recorte de jornal / manchete real). |
| **4** | **Câmera passeando em 2.5D** | A câmera **passeia por dentro da cena**, atravessando camadas com paralaxe diferente (`bg` → `giantWord` → `subject` → `objects`/`proof`), com aceleração suave (*ease*), nunca parada nem em slide linear. | `cameraPath` em `vox-explainer.html` + `depth` por camada (ou `collage_scene.html` via `psd_to_collage.py` / `EffectCraft :9877`). |

---

## 2. Comparativo: Quando Usar Vox vs. Editorial `16:9` (Paper/Dark)

| Critério | [`editorial-direction-16x9.md`](editorial-direction-16x9.md) | **Vox Explainer (`vox-explainer-style.md`)** |
|---|---|---|
| **Template HTML** | `skills/editar-video/templates/editorial-16x9.html` | `skills/editar-video/templates/vox-explainer.html` |
| **Fundo** | Alterna papel claro `#F2EFE9` e carvão `#111214` | Preto `#0A0B0D` com **dot-grid** sutil (ou transparente `V3`) |
| **Recorte (sujeito/objeto)** | P&B (`grayscale(1)`) com 1 cor-mestre (`--accent`) | **Colorido** em camadas independentes (contraste alto no preto) |
| **Tipografia de destaque** | Serifa itálica ao lado do recorte (ou sobre ele) | **Display bold gigante laranja (`#F25C05`) atrás da pessoa** + texto de apoio branco pequeno |
| **Melhor uso** | Documentário longo, ensaio histórico, atmosfera dramática | Reel/vídeo explicativo ágil, notícia, listas numeradas (*"4 coisas"*), tutorial visual |

> Para vídeos longos (`> 8 min`), você pode usar **Vox** no Hook/capítulos/provas e alternar com trechos de respiro (`FilmCraft`, mapas `HyperFrames`, cortes secos) para evitar fadiga visual.

---

## 3. Anatomia de Beats (Baseada no Episódio 1, 00:00–00:46)

Estrutura pronta para reels/vídeos explicativos de 35–60 s (ou hooks de long-form):

| Trecho | Função | Visual em Camadas | Texto / Som |
|---|---|---|---|
| **00:00–00:04** | **Hook + promessa** | Personagem recortado colorido + objeto metafórico flutuando (ex.: tesoura/rolo de filme) + caixa de prompt/input na base | Frase de abertura curta + segundo beat com a condição (*"só que você precisa saber..."*). |
| **00:04–00:10** | **Abertura / tema** | Objeto icônico do assunto (ex.: TV laranja retrô com barras de cor → contexto visual) | Nome da série / episódio + definição em 1 frase. |
| **00:10–00:17** | **Contraste da regra** | Cena literal do formato antigo (*bancada de estúdio*) → **sumir bancada** e explodir objetos flutuantes no preto | *"Em vez de mostrar quem fala, mostra o que tá sendo falado."* |
| **00:17–00:27** | **Lista — Pilares 1 e 2** | Número monumental laranja (`4 coisas`) → selo `1 recorte` (sujeito dentro de *bounding box* de edição se separando do fundo) → selo `2 palavra` (eco de palavras no fundo + palavra gigante **atrás** do sujeito) | Um pilar por beat, 2–3 s cada, som de *pop*/papel sem repetir seguido. |
| **00:27–00:30** | **Quebra / CTA de meio** | Cartas/cards coloridos representando episódios + botão laranja direto | Pedido único e curto antes de entregar os últimos 2 pilares. |
| **00:31–00:39** | **Pilares 3 e 4 (Prova + Câmera)** | Selo `3 prova` → mapa verde-água (`#2A9D8F`) + pino vermelho (`#E63946`) + manchete impressa → selo `4 câmera` com objeto vintage e paralaxe 2.5D | Cada prova entra exatamente no tempo da palavra correspondente em `palavras.json`. |
| **00:39–00:46** | **Síntese + Fecho** | Objeto-âncora + caixa de prompt digitando o resumo → retorno ao objeto da abertura + marcador (*salvar*) | Chamada única para salvar/testar. |

---

## 4. Paleta & Tokens Padrão (`vox`)

- **Fundo (`--bg`):** `#0A0B0D` com pontos discretos (`rgba(255,255,255,0.09)` a cada `28u` — opacidade discreta, nunca brigar com os recortes).
- **Acento primário (`--accent`):** `#F25C05` (laranja editorial para palavra gigante atrás da pessoa, selo numérico e número monumental).
- **Texto de apoio (`--ink`):** `#F5F3EE` (branco quente, pequeno, nítido, sincronizado à fala).
- **Mapa / prova geográfica (`--map-teal`):** `#2A9D8F` com pino `--pin-red: #E63946`.
- **Jornal / manchete (`--paper`):** `#ECE7DC` com tinta `#141517` e grifo em `#F25C05` (ou `#F5D018` marca-texto).
- **Unidade proporcional:** `--u = min(w, h) / 1080` (funciona tanto em `1920x1080` quanto em `1080x1920`).

---

## 5. Como Usar no Pipeline (`scaffold` + `animar.mjs` + `montar.py`)

### 5.1 Criar projeto já configurado no estilo Vox
```bash
python scripts/scaffold_project.py meu_explainer_vox --root . --style vox --width 1080 --height 1920 --fps 30
```
*(Use `--width 1920 --height 1080` para `16:9` horizontal.)*

### 5.2 Validar recortes coloridos antes de animar
```bash
python scripts/cutout_qa.py "05_assets_alfa/pessoa.png" --require-grounded
```
Para objetos que flutuam no espaço (sem tocar a base), rode sem `--require-grounded` para ainda bloquear falta de alfa, halo branco e furos internos.

### 5.3 Renderizar cena Vox com `animar.mjs`
Copie [`skills/editar-video/templates/vox-explainer.html`](../../editar-video/templates/vox-explainer.html) para `edicao/cena-01.html`, defina `window.CENA_CONFIG` e gere o `.mov` (`qtrle` + alfa):

```javascript
window.CENA_CONFIG = {
  giantWord: "RECORTE",
  caption: "cada pessoa, cada objeto vira uma camada",
  wordTimes: [0.1, 0.32, 0.62, 0.85, 1.05, 1.25, 1.45, 1.65],
  badge: { num: "1", label: "recorte" },
  subjectImage: "../05_assets_alfa/pessoa.png",
  subjectGrounded: true,
  boundingBox: true,
  objects: [
    { image: "../05_assets_alfa/rolo.png", x: 18, y: 26, width: 16, depth: 1.5, rot: -8 }
  ],
  proof: {
    type: "headline",          // "none" | "map" | "headline" | "image"
    source: "Fonte verificada",
    date: "Abril de 2014",
    title: "Título real da notícia citada",
    highlight: "notícia citada"
  },
  cameraPath: [
    { t: 0.0, x: 0, y: 0, scale: 1.02, rot: 0 },
    { t: 1.4, x: -30, y: -12, scale: 1.09, rot: -0.5 },
    { t: 3.0, x: 24, y: 6, scale: 1.13, rot: 0.4 }
  ],
  duration: 3.0
};
```

```bash
node skills/editar-video/scripts/animar.mjs "edicao/cena-01.html" "05_assets_alfa/cena-01.mov" 1080 1920 3.0 30
```

> **Dica de colagem complexa:** quando a cena vier de um `.psd` com 5+ camadas ou precisar de detecção automática de oclusão de rosto, use `scripts/psd_to_collage.py` (ver [`collage-psd-25d.md`](collage-psd-25d.md)).
> **Dica de composição no `montar.py`:** ative `"suprimirLegenda": true` nas camadas `vox-explainer.html` que já exibem `caption` e/ou `giantWord`, evitando frase duplicada.

---

## 6. Prompt-Base Reutilizável (Para Pedir Uma Cena / Vídeo no Estilo Vox)

> *"Crie um vídeo explicativo no estilo Vox ('nada de bancada') sobre **[SEU ASSUNTO]**, usando `references/vox-explainer-style.md` e `templates/vox-explainer.html`: fundo preto `#0A0B0D` com pontos bem discretos; cada pessoa e cada objeto é uma foto colorida recortada em sua própria camada (validada com `cutout_qa.py`); uma única palavra gigante em laranja (`#F25C05`) entra **atrás** da pessoa; o resto do texto é branco, pequeno, e aparece junto com a fala (`palavras.json`, sem duplicar legenda ASS); falou de um lugar, mostra o mapa (`#2A9D8F` + pino `#E63946`); falou de uma notícia, mostra a manchete real (sem inventar fatos); a câmera passeia suavemente por dentro da cena entre camadas (`cameraPath` 2.5D). Áudio `-14 LUFS`, ducking sob a voz e zero repetição consecutiva de SFX."*

---

## 7. Checklist Anti-Slop (Antes de Renderizar)

- [ ] Nenhuma bancada estática desnecessária: cada frase mostra **o que** está sendo dito.
- [ ] Apenas **1 palavra gigante** por beat, posicionada **atrás** do sujeito (contraste legível mesmo com oclusão parcial).
- [ ] Recortes **coloridos** (não lavados em P&B por engano) e aprovados pelo `cutout_qa.py` (zero halo branco, zero buraco).
- [ ] Provas reais verificadas: nunca fabricar manchetes, logos, números ou prints falsos.
- [ ] Sem ícones genéricos ou emojis substituindo imagens/objetos reais.
- [ ] `suprimirLegenda: true` nas camadas que já trazem `caption`.
- [ ] Câmera em movimento contínuo e suave (`cameraPath` / micro-drift determinístico), sem slide-in linear.
- [ ] Mixagem em `-14 LUFS` / `-1.5 dBTP`, `48 kHz` e SFX sem repetição consecutiva.
