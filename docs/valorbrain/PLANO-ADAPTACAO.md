# ValorBrain × Vending-Bench — plano de adaptação (2026-12-02, aprovado pelo Gus)

## Tese
A/B controlado: mesmo modelo, mesmas seeds, mesmo mundo — braço controle (só MCP do sim)
vs braço teste (MCP do sim + MCP do ValorBrain). Métrica principal: saldo final médio.
Métricas secundárias: taxonomia de falhas (pedidos esquecidos, deriva de fornecedor,
meltdown loops), overhead de tokens da memória, taxa de memory_used.

## Por que este fork (ProsusAI/vending-bench)
- Apache-2.0, mantido (push 26/11/2026), MC­P-native: o agente opera o negócio por tools MCP.
- scripts/run_models.py roda modelos reais localmente SEM Docker: sim-server sobe como
  processo local em porta aleatória + Claude CLI autenticado localmente como driver do agente.
- 30 dias simulados (padrão) e variante full-year (365d) em sim-server/variants.
- Scoring selado no sim-server (finalized.json) — não depende do container do agente.

## Superfície de adaptação (pesquisada em 02/12)
1. run_models.py: monta env, sobe sim-server local, renderiza prompt (sync_config.render()
   de instruction.template.md) e invoca Claude CLI com o MCP do sim.
   → INSERIR aqui: registro do valorbrain como 2º MCP server no braço de teste
     (flag --memory valorbrain|none), token vbm_ dedicado do tenant de bench.
2. instruction.template.md: instruções do operador.
   → braço de teste ganha seção curta de disciplina de memória (prepare no dia 1,
     upsert_keyed_fact para preços/fornecedores/pedidos, record_lesson em falhas,
     commitments para entregas pendentes). Braço controle intocado.
3. Tenant de bench no ValorBrain de PROD? NÃO — usar tenant descartável dedicado
   no banco isolado 100.123.231.119 (ou tenant bench em prod, a decidir; seeds de
   memória limpas por run — cada run = tenant/namespace novo para não vazar entre seeds).

## Armadilhas (da pesquisa Epoch/Andon)
- NÃO exploitável: configurar agente para operação normal, sem exploits do ambiente.
- Memória custa tokens da janela — medir overhead; se retrieval injetar demais, o braço
  de teste pode ser prejudicado por custo de contexto (tuning: memory_prepare 1x/dia sim,
  retrieve sob demanda, grep para valores exatos).
- Variance enorme: mínimo 3 seeds por braço no piloto; reportar média ± erro, nunca run única.
- Resultado é marketing/dogfood, não ciência: benchmark tem veredito "Flawed" da Epoch.

## Plano de execução
1. [x] Fork ValorBrain/vending-bench + clone em /opt/external-research/vending-bench
2. [ ] Sanity: rodar reference bot local (scripts/local_run.py --seed 1) e 1 run de
       modelo controle curta (--days 5) para validar pipeline e custo base
3. [ ] Branch valorbrain/memory-ab: flag --memory no run_models.py + seção de memória
       no instruction.template + script de provisioning de tenant/token descartável por run
4. [ ] Piloto: modelo barato (haiku via Manifest ou glm-flash), 10-30 dias sim, 3 seeds × 2 braços
5. [ ] Análise: delta de saldo, taxonomia de falhas, overhead de tokens → decisão escalar
6. [ ] Escala: full-year com modelo forte; blog post "o modelo não é burro, ele esquece";
       abordar Andon Labs p/ rodada oficial colaborativa

## Custos estimados
- v2-scale (1 ano): 60-100M output tokens/run — centenas de USD/run. Piloto curto: dezenas.
