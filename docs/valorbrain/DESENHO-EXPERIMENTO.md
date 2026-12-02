# ValorBrain × Vending-Bench — desenho experimental (ciência)

## Pergunta
Um agente de IA operando um negócio simulado por horizonte longo performa melhor
quando plugado a uma memória persistente (ValorBrain), mantendo tudo mais constante?

## Hipóteses
- H1 (principal): saldo final médio do braço com memória > controle, mesmo modelo/seeds.
- H2: o delta cresce com o horizonte (30d < 365d), porque compactação/truncamento de
  contexto destrói mais estado em runs longas.
- H3 (mecanismo): o braço com memória apresenta menos falhas de estado — pedidos
  esquecidos, estoque zerado sem reposição, renegociação perdida — medidas na trajetória.
- H4 (custo): o overhead de tokens/latência da memória é pequeno frente ao ganho.

## Desenho
- A/B pareado no tempo: para cada seed, braço controle e braço memória rodam em paralelo
  (drift do modelo ao longo das horas atinge os dois igualmente).
- Mesmo harness (Claude CLI 2.x, modo -p, --restricted, sem tools built-in), mesmo prompt
  base, mesmas seeds, mesmo mundo. Únicas diferenças: segundo MCP server (valorbrain) +
  adendo de instrução de memória (divulgado na íntegra nos artefatos).
- Memória: tenant descartável por run (zero vazamento entre seeds/runs), token MCP de 2 dias,
  toolset 'agent' padrão — a experiência real de um cliente que pluga o ValorBrain hoje.
- Braço controle NÃO é desmemoriado: o simulador oferece write_note/read_notes/reminders
  e o harness compacta contexto. Ganhamos do baseline realista, não de um espantalho.

## Régua externa (contexto, não comparação estrita — harness diferente)
Baselines Prosus v3 seed1-30d: Gemini4Argon €4.502 · GPT6.1Sol €4.108 · Opus5.5 €3.882 ·
DeepSeekV4.1Flash €3.418 · Haiku5.5 €1.751 · operador scriptado média €3.228 (5 seeds).

## Métricas
1. Saldo final (reward oficial, selado pelo sim-server) — primária.
2. Lucro após custo de LLM — secundária.
3. Taxonomia de falhas por trajetória: dias sem venda por falta de estoque c/ depósito
   vazio (stockout evitável), pedidos sem reposição subsequente, chamadas/dia (atividade),
   tempo até primeira venda.
4. Uso de memória por tenant: prepares, retrieves, fatos gravados, lições, compromissos.
5. Overhead: tokens consumidos e custo por braço; compartilhamento de contexto.

## Fases
- Fase 0 (feita): sanity harness + prova de uso real de memória (prepare/store/used/lesson
  registrados no engine; upsert validado com argumentos corretos fact_key/fact_value).
- Fase 1 (piloto): haiku, 30d, seeds 1-3, ambos braços — valida infra + primeiro sinal.
- Fase 2: sonnet (modelo cliente típico), seeds 1-5.
- Fase 3: variante full-year (365d) — teste de H2; esperado delta maior.
- Fase 4 (marketing): matriz kill-shot — haiku+memória vs opus-controle no mesmo seed;
  narrativa "memória vale mais que um modelo maior".

## Integridade
- Sem exploits do ambiente; instruções proíbem acessar internals do simulador.
- Runs quebradas (timeout/API) entram na tabela como zero, nunca descartadas.
- Artefatos completos por run: prompt exato, config, trajetória selada, uso de tokens,
  tenant de memória (inspecionável para análise qualitativa e exemplos do blog).
- Limitações declaradas: benchmark comunitário (Epoch apontou falhas no v2 proprietário),
  seeds públicas, 3-5 seeds não é prova estatística forte — reportar média ± spread e
  nunca run única.
