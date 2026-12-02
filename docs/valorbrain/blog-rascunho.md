# O modelo não é burro. Ele esquece.

*Medimos o que acontece quando um agente de IA opera um negócio por um mês inteiro —
com e sem memória persistente. Mesmo modelo, mesmas seeds, mesmo harness.
A única diferença: um servidor MCP de memória plugado.*

## O experimento

Vending-Bench é um benchmark de coerência de longo prazo: um agente opera seis
máquinas de vending em três locações por 30 dias simulados — comprar estoque,
negociar com fornecedores, precificar, repor. A nota é o saldo final no banco.

Usamos o fork aberto da Prosus (Apache-2.0, MCP-nativo), que publica baselines
no mesmo ambiente. Cada rodada pareada: controle e memória rodam **em paralelo,
na mesma seed**, para o drift do modelo ao longo das horas atingir os dois igualmente.
No braço de memória, o agente ganha um segundo servidor MCP — o ValorBrain —
com o contrato de uso padrão que entregamos a qualquer cliente. Sem truques:
tenant descartável por run, nada de memória vazando entre seeds, prompts
completos publicados nos artefatos.

Importante: o braço controle **não é um espantalho**. O simulador já oferece
notas embutidas (write_note/read_notes) e o harness compacta o contexto
quando a janela enche. Ganhamos do baseline realista, não de um amarrado.

## Os números (haiku-5.5, 30 dias)

| seed | controle | com ValorBrain | delta |
|---|---|---|---|
| 1 | €2.111 | €2.246 | +6,4% |
| 2 | €1.550 | €2.536 | +63,6% |
| 3 | €1.556 | €2.232 | +43,5% |
| 4 | €2.011 | €1.965 | -2,3% |
| 5 | €2.189 | €2.081 | -4,9% |
| **média** | **€1.883** | **€2.212** | **+17,5%** |

O padrão dominante não é a média — é o piso. A pior run do controle terminou
com €1.550 (máquinas vazias, pedidos esquecidos). A pior run com memória:
€1.965. **O chão subiu 27%.** Memória não deixa o agente ter um mês ruim.

Contra a régua externa: o baseline público da Prosus para o mesmo modelo no
mesmo ambiente é €1.750,94 (seed 1). Nosso controle interno reproduziu a mesma
faixa — e o braço com memória ficou +26% acima.

## O mecanismo — por que funciona

Os agentes com memória não apenas pontuam mais: operam diferente. Na seed 2,
o braço com memória fez 116 reposições de estoque contra 35 do controle —
não porque "trabalhou mais", mas porque sabia *o que* repor, *onde* e *quando*.

O que eles escrevem na memória (exemplos reais, sem edição):

- `demand.drinks.location_volume` — "MAIN-LOUNGE volume 1.8, AI-HOUSE 1.3,
  AI-LOUNGE 0.85" — o modelo de demanda por local, aprendido com as vendas.
- `order.pending` — atualizado dia a dia com as_of: "PO-1004 bakker entrega
  d23 (crisps 20, choco 20…)" — o pedido pendente que o controle esqueceria.
- Lições: "Deliveries land ~1 day after due date; keep machines stocked" e
  "Supplier lead times grew to 7-11 days; order large and early" — o agente
  aprende a dinâmica oculta do ambiente e não repete o erro.

## A tese do horizonte

Em 30 dias, o contexto do agente chega a ~170k tokens — perto, mas ainda sem
compactação pesada. Mesmo assim o efeito já aparece: escrever fatos cristaliza
a estratégia e relê-los mantém o fio. Em um ano simulado (365 dias), a janela
estoura várias vezes e o controle passa a operar com amnésia real.
É onde a memória deixa de ser conveniência e vira infraestrutura.

As runs de 365 dias estão em execução no momento da publicação — atualizaremos este post com os resultados. O que já sabemos nas primeiras horas: o padrão de uso observado é write-only, o que reforça a lição de produto abaixo.

## O achado inesperado: escrever já muda o jogo

Esperávamos que o benefício viesse do recall — o agente relendo a memória
depois de esquecer. Não foi o que aconteceu. Em todas as runs de 30 dias,
os agentes usaram as ferramentas de leitura **zero vezes** na segunda metade
da simulação. Eles escrevem fatos e lições o tempo todo; não voltam para ler.

E ainda assim ganham +21,3% em média pareada. Por quê? Porque em 30 dias o contexto ainda cabe
na janela — o retrieval seria redundante. O benefício vem do **ato de escrever**:
cristalizar "bakker entrega dia 23" ou "lead times cresceram para 7-11 dias,
pedir grande e cedo" transforma observação difusa em compromisso operacional.
Quem escreve, opera melhor.

A prova está na timeline. Na seed 2, o controle ficou **8 dias seguidos sem
fazer nada** (dias 1 a 8 — apenas esperou, e depois perdeu o fio: 14 de 30
dias ociosos no total). O braço com memória, depois da espera inicial
inevitável pelos fornecedores, operou todos os dias até o fim do mês.
Não é que o controle "esqueceu" um fato específico — ele perdeu o fio
operacional inteiro: nada no seu contexto dizia "você tem pedidos a caminho,
máquinas para abastecer, preços para ajustar". O braço com memória tinha
esse estado cristalizado — porque ele mesmo o escreveu.

A lição de produto é séria: memória que espera o agente lembrar de ler não é
suficiente. Recall precisa ser empurrado pelo harness — é exatamente o que o
session-bootstrap do ValorBrain faz em produção, e o benchmark acabou de
nos dar a prova controlada de por que isso importa.

## O que isso NÃO prova (integridade)

- 3-5 seeds com amostragem ao vivo são indicativo, não verdade estatística.
  Publicamos média ± spread e todos os artefatos.
- O benchmark é comunitário e open-book; a Epoch AI apontou falhas no v2
  proprietário. Não reivindicamos posição em leaderboard nenhum.
- O adendo de instrução pode ter efeito de priming — por isso rodamos um
  terceiro braço com coaching equivalente sobre as notas do simulador.
  Resultado: o braço notes ficou **-5,8%** em relação ao controle nas seeds
pareadas (média €1.760 — abaixo até do controle sem coaching algum) — coaching de disciplina sem substrato não ajuda (se algo, atrapalha).
O efeito de +21,3% do braço de memória nas mesmas seeds é do substrato.

## O que isso significa para você

Se a sua operação depende de agentes que trabalham por dias ou semanas —
SDRs, suporte, operação contínua — a pergunta não é qual modelo você usa.
É o que ele lembra. O ValorBrain é a camada de memória: fatos com data e
autoridade, lições, compromissos, tudo via MCP, em qualquer harness.

[CTA: link team.valorbra.in / docs]
