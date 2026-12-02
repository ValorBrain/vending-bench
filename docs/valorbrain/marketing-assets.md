# Assets de marketing — Vending-Bench × ValorBrain

## One-liner central (pitch de vendas)

"Mesmo modelo, mesma seed, mesmo negócio. O único detalhe diferente: um servidor
de memória. O agente com ValorBrain terminou o mês 21% mais rico, e a pior run
dele ficou 27% acima da pior run sem memória. O modelo não é burro. Ele esquece."

## Três números para vendas

1. **+21,3%** delta pareado médio (memória vs controle, 5 seeds, Haiku, 30 dias simulados)
2. **+27% no piso** — a pior run com memória (€1.965) contra a pior sem (€1.550)
3. **-5,8%** o braço de calibração com coaching de disciplina mas sem substrato:
   prova de que o efeito é a memória, não o prompt

## Thread X/Twitter (PT)

1/ Colocamos um agente de IA para operar máquinas de vending por 30 dias simulados.
Mesmo modelo, mesmas seeds, duas condições: com e sem memória persistente.
Resultado: +21,3% de lucro com memória. Mas o achado importante foi outro. 🧵

2/ O agente sem memória não "esqueceu" um fato. Ele perdeu o fio operacional inteiro:
na seed 2, ficou 8 dias seguidos sem fazer NADA. 14 de 30 dias ociosos.
Máquinas vazias, pedidos perdidos, fornecedores sem resposta.

3/ O agente com memória operou todos os dias até o fim do mês. Escreveu a demanda
por local, os pedidos pendentes com data de entrega, os lead times dos fornecedores.
116 reposições de estoque contra 35 do controle.

4/ O plot twist: os agentes NUNCA releram a memória. Zero consultas de leitura na
segunda metade das runs. O benefício veio do ato de escrever: cristalizar estado
transforma observação difusa em compromisso operacional.

5/ E não é efeito de prompt: rodamos um braço de calibração com o mesmo coaching
de disciplina usando as notas embutidas do simulador. Ficou 5,8% PIOR que o controle.
O que muda o jogo é o substrato, não o texto.

6/ Lição de produto: memória que espera o agente lembrar de ler não basta.
Recall tem que ser empurrado pelo harness. Benchmark comunitário, fork público,
todos os artefatos publicados: github.com/ValorBrain/vending-bench

## LinkedIn (versão curta)

Rodamos um experimento controlado: agentes de IA operando um negócio simulado por
30 dias, com e sem memória persistente (MCP). Mesmo modelo, mesmas seeds, rodadas
pareadas no tempo.

Resultado: +21,3% de lucro médio com memória. O piso subiu 27%: memória não deixa
o agente ter um mês ruim.

O achado que mais nos surpreendeu: os agentes nunca releram o que escreveram.
O benefício veio do ato de cristalizar estado, fatos datados, pedidos pendentes,
lições de fornecedor. Quem escreve, opera melhor.

E um resultado de honestidade científica que reforça a confiança: o braço de
controle de priming (mesma disciplina, sem memória de verdade) performou pior
que o baseline. O efeito é real e é do substrato.

Fork público com harness, prompts e artefatos: github.com/ValorBrain/vending-bench

## Respostas prontas para objeções

**"5 seeds é pouco."** Correto, e dizemos isso no post. Por isso publicamos média,
spread e todos os artefatos. O desenho pareado no tempo elimina drift de modelo,
e o braço de calibração elimina a hipótese de priming. É indício forte com
mecanismo explicado, não correlação solta.

**"Isso é o benchmark oficial da Andon?"** Não, é o fork comunitário da Prosus,
open-book, no mesmo espírito. Dizemos isso explicitamente. A régua externa
(baseline público Prosus do mesmo modelo) reproduziu no nosso controle.

**"A memória não distrai o agente?"** Custa mais tokens (2,7x), mas o ROI é
positivo até a preço de API: $0,31 extras por run para +€329 de lucro médio.
E o custo é de harness ingênuo; recall empurrado por bootstrap reduz a escrita
redundante.

**"Vocês tunaram o prompt de memória?"** Usamos o contrato padrão que qualquer
cliente recebe, publicado nos artefatos. A única adaptação foi corrigir um bug
real que encontramos no nosso próprio produto (authority em roleplay), que virou
melhoria de produto para todos os clientes.
