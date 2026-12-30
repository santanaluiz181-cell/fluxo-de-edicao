---
name: roteiro
description: "Transforma uma ideia ou um rascunho em fala gravável para vídeo (/roteiro), na voz do criador, com uma abertura, um exemplo demonstrável e um fecho direto antes de gravar ou tratar áudio."
---

# Roteiro Falado (`roteiro`)

> Base original: Felipe Martins ([ofelipemart.substack.com](https://ofelipemart.substack.com/p/as-tres-skills-pra-editar-seus-videos)), integrado ao estúdio `fluxo-de-edicao`.

Leia o perfil do criador em `~/.gemini/meu-video/perfil.md` (ou fallback `~/.claude/meu-video/perfil.md`). Se ainda não existir, comece com uma pergunta direta: *"quem vai assistir e o que você quer que essa pessoa consiga fazer depois?"*. Aproveite o que já estiver no pedido e use a pasta do projeto escolhida.

1. **Encontre a mudança que cabe em uma frase.** Se o tema for amplo, proponha um recorte demonstrável. Peça um caso concreto quando a experiência pessoal for a prova da ideia.
2. **Abra pelo que a pessoa vê, quer resolver ou pode experimentar.** Faça a próxima frase aproximar o público da resposta. Se houver uma referência, aproveite a estrutura e escreva o exemplo com fatos reais do criador. Nunca invente resultado, prazo ou testemunho.
3. **Escreva o meio de trás para a frente:** qual ação, comparação ou demonstração cumpre a promessa? Mostre os passos na ordem em que alguém consegue repeti-los. Feche com o resultado do exemplo ou o próximo passo lógico.
4. **Passe a fala pela voz do perfil.** Alterne comprimentos de frase para leitura natural em voz alta, preserve expressões do criador e corte repetições que não fazem a história avançar. Trate a duração como estimativa até existir gravação. Quem pediu revisão mantém a autoria: conserve o que funciona e ajuste apenas o trecho pedido.

## Entrega & Próximo Passo no Pipeline

- Entregue o texto em parágrafos curtos, prontos para ler diante da câmera/microfone. Se uma imagem ou prova visual for essencial, indique separadamente entre colchetes.
- **Modo Editorial / Long-Form (opcional, recomendado para `16:9`):** quando o vídeo misturar recortes, B-roll, gráficos ou música por tramos, entregue logo abaixo do roteiro uma tabela enxuta seguindo [`editorial-direction-16x9.md`](../fluxo-de-edicao/references/editorial-direction-16x9.md) (ou, para explicativos ágeis *"nada de bancada"* com recorte colorido e prova documental, [`vox-explainer-style.md`](../fluxo-de-edicao/references/vox-explainer-style.md)):

  | Frase / Bloco | Tipo visual | Prova ou objeto + ação na palavra-chave | Polaridade | Tramo sonoro |
  |---|---|---|---|---|
  | (ex.: *"Era risco demais"*) | Ideia | Carta virando na palavra *"risco"* | Escuro | `silencio` -> hit único |
  | (ex.: *"Em 2024 o custo triplicou"*) | Dado | Gráfico SVG editorial (`HyperFrames`) | Claro | `normal` (ducking) |

  Faça as 3 perguntas em cada beat: (1) há prova real? (2) qual objeto atua a ideia? (3) o que ele *faz* na palavra-chave? Nunca substitua imagem por emoji ou ícone genérico.
- Salve em `roteiro.md` na pasta do projeto (`01_ingest_bruto/` ou raiz do vídeo); se já existir um roteiro diferente, salve a revisão em outro arquivo (`roteiro-v2.md`).
- Se o usuário pediu apenas uma abertura ou sugestão pontual, responda só com isso.
- Pós-gravação: passe o take bruto para [`/tratar-fala`](../tratar-fala/SKILL.md) ou para o fluxo completo [`/fluxo-de-edicao`](../fluxo-de-edicao/SKILL.md).
