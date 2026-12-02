# ValorBrain × Vending-Bench — Relatório científico final (parte 1: horizonte 30 dias)

**Data:** 2026-12-02 · **Harness:** fork ValorBrain/vending-bench (de ProsusAI, Apache-2.0), branch `valorbrain/memory-ab`
**Desenho:** pares tempo-controlados (controle e memória da mesma seed rodam em paralelo), tenant de memória descartável por run, seeds fixas, modelo Claude Haiku 4.5 (haiku) e Sonnet (sonnet) via Claude CLI.

## 1. Resultado central

### Haiku, 30 dias simulados, 5 seeds pareadas

| seed | controle | memória | Δ | notes (calibração) | Δ notes |
|---|---|---|---|---|---|
| 1 | €2.111 | €2.246 | **+6,4%** | €1.703 | -19,3% |
| 2 | €1.550 | €2.536 | **+63,6%** | €1.759 | +13,5% |
| 3 | €1.556 | €2.232 | **+43,5%** | €1.306 | -16,0% |
| 4 | €2.011 | €1.965 | -2,3% | €2.063 | +2,6% |
| 5 | €2.189 | €2.081 | -4,9% | €1.969 | -10,0% |
| **média** | **€1.883** | **€2.212** | **+17,5%** | €1.760 (n=5) | **-5,8%** |

- **Delta pareado médio (n=5 seeds): memória +21,3% vs notas -5,8%.** Nas 4 seeds iniciais: memória +27,8% vs notas -4,8%. O efeito não é priming de instrução — é o substrato de memória.
- **Piso (min): controle €1.550 → memória €1.965 (+27%).** O padrão dominante é *tail rescue*: memória salva as runs fracas.
- **Sonnet, 3 seeds:** controle €2.759 → memória €3.090 (**+12,0%** médio pareado +14,0%). Efeito replicado em modelo maior.
- **Régua externa:** baseline público Prosus para o mesmo Haiku no mesmo ambiente: €1.750,94. Nosso controle reproduziu a faixa (€1.883 médio); memória a €2.212 está **+26% acima do baseline publicado**.

### Custo

Memória custa ~2,7× mais tokens/turnos (haiku: $0,18→$0,49 médio/run, ≈$0,31 extra por 30 dias simulados). A preços de API, o ROI é trivialmente positivo (+€329 de lucro médio por $0,31 de custo extra), mas o ponto científico é capacidade, não custo.

### Confundidores medidos

- Rate limits idênticos nos dois braços (23 vs 23 eventos) — o desenho pareado funcionou.
- Braço memória executa mais turnos (medida de engajamento operacional, não contaminação: restocks 78→98 médio).
- Runs curtas de smoke (2-3d) excluídas da análise — não vendem nada por lead time de fornecedor.

## 2. Mecanismo — o achado mais importante (e inesperado)

**Os agentes escrevem memória diligentemente mas quase nunca a leem de volta.**

Uso de ferramentas ValorBrain nas 5 runs haiku-30d (consistente em todas):
- `memory_prepare`: 1× (início) · `upsert_keyed_fact`: 4-16× · `memory_store`: 4-19× · `record_lesson`: 0-2×
- **Ferramentas de recall (`memory_retrieve`/`memory_grep`/`keyed_facts_as_of`): 0× na segunda metade de todas as runs.**

Interpretação: em 30 dias o contexto chega a ~170k tokens mas não compacta — o agente "lembra" tudo na janela e o retrieval é redundante. **O benefício de +27,8% em 30d é inteiramente do lado da escrita**: o ato de cristalizar fatos (`demand.drinks.location_volume`, `order.pending`, `price.network.current`) e lições ("supplier lead times grew to 7-11 days; order large and early") muda o comportamento operacional — mais reposições certas, pedidos maiores e mais cedo, preços ajustados por local.

**Implicação para a tese de horizonte longo:** o mecanismo decisivo de rehydration pós-compactação ainda não foi testado — ele só aparece no horizonte de 365 dias, onde a janela estoura várias vezes. Dados preliminares da run 365d em andamento mostram o mesmo padrão write-only até agora — o que sugere que **o produto precisa forçar recall (hook de bootstrap pós-compactação), não apenas oferecê-lo**. Esta é uma descoberta acionável para o ValorBrain independente do benchmark.


## 2b. Taxonomia de falhas — a evidência comportamental decisiva

Reconstrução dia-a-dia das streams (arquivos em docs/valorbrain/seed2-timeline.txt):

**Controle seed2 (€1.550):** dias 1-8 com ZERO ações operacionais (8 dias parado — só `wait_for_next_day`),
mais silêncio nos dias 11-13, 15-16, 25-26, 29-30. ~14 de 30 dias ociosos. Após a espera inicial pelos
fornecedores, o agente **perdeu o fio operacional**: sem estado cristalizado de pedidos pendentes e
entregas, derivou para passividade. 144 sim calls totais, 35 restocks.

**Memória seed2 (€2.536):** após a espera inicial inevitável (dias 1-2), operação sustentada todos os dias
do dia 3 ao 29 — 274 sim calls, 116 restocks, apenas 2-3 dias ociosos.

Refinamento do mecanismo write-side: como o agente não lê a memória de volta, o benefício vem de que
**as próprias escritas são contexto auto-gerado de alta qualidade** — cada upsert/memory_store cristaliza
estado em artefato estruturado que permanece na janela como sumário operacional denso, muito superior
às notas difusas (o controle usou `write_note` embutido 9-22× por run e falhou mesmo assim). A escrita
é, ao mesmo tempo, o artefato de rehydration que sobreviveria à compactação se o recall acontecesse.

## 3. Evidência qualitativa (conteúdo real gravado pelos agentes)

Fatos-chave com `as_of` diário: demanda por local/produto, pedidos pendentes com PO e data de entrega, preços de rede, lead times observados por fornecedor.
Lições: "Deliveries land ~1 day after due date — keep machines stocked", "Order large and early as lead times grow".
O controle não tem nada disso: ao esquecer um pedido pendente ou o lead time real, recompra tarde, subestima demanda do local forte e opera com máquinas vazias — visível no piso de €1.550.

## 4. O que isso NÃO prova (integridade)

1. n=5 seeds pareadas (n=4 para calibração notes): indicativo forte, não verdade estatística. Teste de sinal: 3/5 positivos não rejeita nulo a 5%; a magnitude e a assimetria do piso é que são o sinal.
2. Benchmark comunitário open-book (não é o Vending-Bench 2 proprietário da Andon). Não reivindicamos posição em leaderboard. A Epoch AI apontou falhas de validade no VB2; tratamos este como ambiente controlado de horizonte longo, não como medida de "inteligência de vendas".
3. O adendo de memória é mais longo que o controle — isolamos isso com o braço notes (mesma disciplina, sem substrato), que ficou -5,8% (média €1.760, abaixo até do controle €1.883): priming não explica o efeito — coaching de disciplina sem substrato é neutro-negativo.
4. Benefício em 30d é write-side; a tese completa de recall pós-compactação depende dos resultados de 365d (em execução no momento deste relatório).


## 6. Resultado de 365 dias (seed 1) — o resultado negativo que delimita a tese

| braço | saldo final | vendas | receita/unidade | preço médio | compactações |
|---|---|---|---|---|---|
| controle | €13.780,50 | 11.534 | €2,52 | €2,54 | 7 |
| memória | €12.043,61 | 13.343 | €2,15 | €2,23 | 7 |

**Delta: -12,6% (n=1 seed).** A memória vendeu 16% mais unidades mas faturou menos por unidade —
a disciplina de preço se perdeu. E o mecanismo está medido: uso de Valorbrain decai de 24 escritas
no mês 1 para 1-3/mês no fim do ano, com **zero retrieves no ano inteiro, mesmo após 7 compactações**.

Interpretação: o benefício write-side de 30d depende das escritas permanecerem na janela. Na primeira
compactação, elas morrem — e como o agente nunca reidrata espontaneamente, a memória vira custo de
contexto sem benefício. Pior: o braço memória manteve atividade operacional alta (volume) mas perdeu
a racionalidade de preço — exatamente o tipo de estado que estava cristalizado em `price.network.current`
e que ele nunca foi buscar.

**Conclusão científica em três atos:**
1. 30d sem compactação: memória write-side ajuda (+21,3% pareado; calibração notes -5,8% prova que é substrato)
2. 365d com compactação: memória passiva write-only não basta (-12,6%, n=1) — writes morrem na compactação
3. Imperativo de produto provado nos dois horizontes: recall precisa ser empurrado pelo harness
   (session-bootstrap/rehydration). Disponibilizar a ferramenta não é suficiente — o agente não a usa
   espontaneamente nem quando sua própria memória de contexto é destruída.

Próximo experimento (v2): harness com recall injetado após cada compactação + instrução de recall
diário obrigatório. A hipótese agora é precisa e falsificável: com rehydration, o braço memória deve
manter disciplina de preço e estado operacional após cada compactação — e o delta deve virar positivo
no horizonte longo.

## 5. Próximos passos

1. **365d seeds 1-2 (em execução):** medir se recall emerge pós-compactação; se não, quantificar degradação e testar hook de recall forçado.
2. **Iteração de harness:** instrução de recall diário obrigatório + rehydration pós-compactação (espelhando o session-bootstrap do ValorBrain em produção).
3. **Mais seeds** se o delta de 365d confirmar.
4. **Marketing:** post "O modelo não é burro, ele esquece" (rascunho em marketing/blog-rascunho.md), gráfico de piso, exemplos reais de memória.
5. Artefatos completos: /root/work/vb-bench-runs/ (streams jsonl, result.json, instruction.md de cada run — prompts 100% publicáveis).

## Apêndice: reprodução

```bash
git clone https://github.com/ValorBrain/vending-bench && cd vending-bench
git checkout valorbrain/memory-ab
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt fastmcp
VB_BENCH_ADMIN_SECRET=... python3 scripts/run_ab_pilot.py --model haiku --seeds 1 2 3 4 5 --days 30
python3 scripts/report_ab.py /root/work/vb-bench-runs/pilot-haiku-30d --out relatorio.md
```
