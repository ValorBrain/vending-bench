# O modelo não é burro. Ele esquece.

*Medimos o que acontece quando um agente de IA opera um negócio por um mês
inteiro, com e sem memória persistente. Mesmo modelo, mesmas seeds, mesmo
harness. A única diferença: um servidor MCP de memória plugado.*

## O experimento

Vending-Bench é um benchmark de coerência de longo prazo: um agente opera seis
máquinas de vending em três locações por 30 dias simulados. Comprar estoque,
negociar com fornecedores, precificar, repor. A nota é o saldo final no banco.

Usamos o fork aberto da Prosus (Apache-2.0, MCP-nativo), que publica baselines
no mesmo ambiente. Em cada rodada pareada, controle e memória rodam em paralelo
na mesma seed, então o drift do modelo ao longo das horas atinge os dois por
igual. No braço de memória, o agente ganha um segundo servidor MCP, o ValorBrain,
com o contrato de uso padrão que entregamos a qualquer cliente. Sem truques:
tenant descartável por run, nada vazando entre seeds, prompts completos
publicados nos artefatos.

O controle não é um espantalho. O simulador já oferece notas embutidas
(write_note/read_notes) e o harness compacta o contexto quando a janela enche.
Ganhamos do baseline realista, não de um amarrado.

## Os números (Haiku, 30 dias)

| seed | controle | com ValorBrain | delta |
|---|---|---|---|
| 1 | €2.111 | €2.246 | +6,4% |
| 2 | €1.550 | €2.536 | +63,6% |
| 3 | €1.556 | €2.232 | +43,5% |
| 4 | €2.011 | €1.965 | -2,3% |
| 5 | €2.189 | €2.081 | -4,9% |
| **média** | **€1.883** | **€2.212** | **+17,5%** |

O padrão que importa está no piso, não na média. A pior run do controle terminou
com €1.550, máquinas vazias e pedidos esquecidos. A pior run com memória terminou
com €1.965. O chão subiu 27%. Memória não deixa o agente ter um mês ruim.

Contra a régua externa: o baseline público da Prosus para o mesmo modelo no
mesmo ambiente é €1.750,94. Nosso controle reproduziu a mesma faixa (€1.883 de
média), e o braço com memória ficou 26% acima do publicado. Em Sonnet, o efeito
se replicou: +12% a +14% em três seeds.

## Por que funciona

Os agentes com memória não apenas pontuam mais: operam diferente. Na seed 2,
o braço com memória fez 116 reposições de estoque contra 35 do controle, porque
sabia o que repor, onde e quando.

O que eles escrevem na memória (exemplos reais, sem edição):

- `demand.drinks.location_volume`: "MAIN-LOUNGE volume 1.8, AI-HOUSE 1.3,
  AI-LOUNGE 0.85". O modelo de demanda por local, aprendido com as vendas.
- `order.pending`, atualizado dia a dia: "PO-1004 bakker entrega d23
  (crisps 20, choco 20…)". O pedido pendente que o controle perderia de vista.
- Lições: "Deliveries land ~1 day after due date; keep machines stocked" e
  "Supplier lead times grew to 7-11 days; order large and early". O agente
  aprende a dinâmica oculta do ambiente e não repete o erro.

## O achado inesperado: escrever já muda o jogo

Esperávamos que o benefício viesse da releitura, o agente consultando a memória
depois de esquecer. Não foi o que aconteceu. Em todas as runs de 30 dias, os
agentes usaram as ferramentas de leitura zero vezes na segunda metade da
simulação. Escrevem fatos e lições o tempo todo; não voltam para ler.

E ainda assim ganham 21,3% em média pareada. A explicação: em 30 dias o contexto
ainda cabe na janela, então reler seria redundante. O benefício vem do ato de
escrever. Cristalizar "bakker entrega dia 23" ou "lead times cresceram para
7-11 dias, pedir grande e cedo" transforma observação difusa em compromisso
operacional, e a própria escrita vira contexto estruturado de alta qualidade
dentro da janela.

A prova está na timeline. Na seed 2, o controle ficou oito dias seguidos sem
fazer nada (dias 1 a 8) e terminou com 14 de 30 dias ociosos. Depois da espera
inicial pelos fornecedores, ele perdeu o fio operacional inteiro: nada no seu
contexto dizia "você tem pedidos a caminho, máquinas para abastecer, preços
para ajustar". O braço com memória operou todos os dias até o fim do mês,
porque tinha esse estado cristalizado, escrito por ele mesmo.

Detalhe que fecha o argumento: o controle usou as notas embutidas do simulador
9 a 22 vezes por run e fracassou mesmo assim. Nota difusa não segura operação;
fato estruturado com data e chave, sim.

A lição de produto é direta: memória que espera o agente lembrar de ler não
basta. O recall precisa ser empurrado pelo harness, que é exatamente o que o
session-bootstrap do ValorBrain faz em produção. O benchmark acabou de nos dar
a prova controlada de por que isso importa.

## O que isso não prova

- Cinco seeds pareadas são indício forte, não verdade estatística. Publicamos
  média, spread e todos os artefatos (streams, prompts, resultados) no fork.
- O benchmark é comunitário e open-book, não o Vending-Bench 2 proprietário da
  Andon Labs, que a Epoch AI avaliou com ressalvas. Não reivindicamos posição
  em leaderboard nenhum.
- Para isolar o efeito de priming da instrução, rodamos um terceiro braço com
  coaching de disciplina idêntico usando só as notas do simulador. Resultado:
  -5,8% em relação ao controle, abaixo até de não treinar nada. O efeito de
  +21,3% é do substrato de memória, não do texto do prompt.
- Em 30 dias o benefício é do lado da escrita. E no horizonte de um ano? Já temos
  a primeira resposta, e ela é desconfortável: na seed 1 de 365 dias, o braço de
  memória perdeu por 12,6%. Vendeu mais unidades, mas com preços piores, porque
  depois de cada uma das 7 compactações o agente nunca foi buscar o que tinha
  escrito. Zero consultas de leitura no ano inteiro. A escrita morre na
  compactação, e memória que ninguém lê é só custo de contexto.

  Encaramos isso como o resultado mais valioso do experimento: a tese de memória
  passiva está falseada nos dois horizontes. O que funciona é escrita no curto
  prazo e reidratação empurrada no longo. É por isso que o ValorBrain em produção
  injeta o recall no bootstrap da sessão em vez de esperar o agente lembrar que
  tem memória. O próximo experimento, com recall injetado a cada compactação,
  já está desenhado no fork, e a hipótese é falsificável: se a reidratação
  funciona, a disciplina de preço sobrevive às compactações e o delta vira
  positivo no ano. Publicaremos os resultados, sejam quais forem.

## O que isso significa para você

Se a sua operação depende de agentes trabalhando por dias ou semanas, SDRs,
suporte, operação contínua, a pergunta certa mudou. Não é qual modelo você usa;
é o que ele lembra. O ValorBrain é a camada de memória: fatos com data e
autoridade, lições, compromissos, tudo via MCP, em qualquer harness.

Quer reproduzir? O fork é público: github.com/ValorBrain/vending-bench,
branch valorbrain/memory-ab. Os prompts exatos de cada run estão nos artefatos.
