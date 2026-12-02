# Campanha dos 10 atos — cenários e alavancas de melhoria

Cada run provisiona um tenant ValorBrain descartável próprio (`vb-bench-*`, token de 2 dias,
sem vazamento entre seeds/braços). Pares sempre concorrentes no tempo por seed.

## Atos 1-3: executados (v1)

| ato | cenário | resultado |
|---|---|---|
| 1 | 30d passivo, haiku, 5 seeds | **+21,3% pareado** (piso +27%) |
| 2 | 30d calibração notes, 5 seeds | **-5,8%** — efeito é substrato, não priming |
| 3 | 365d passivo seed1 | **-12,6%** — write-only morre na compactação (7x), zero retrieves no ano |

## Atos 4-6: resultados consolidados e correções científicas (02/12/2026)

| ato | cenário | resultado verificado |
|---|---|---|
| 4 | 365d passivo seed2 (n=2) | **-8%** (`€7.444` vs `€8.086`) — replicou a queda; média 365d n=2: **-10,3%** (0/2 positivos) |
| 5 | 365d v2 forced-recall seed1 | **INVÁLIDO** — processo morreu no dia 123 (`CLI exit 1`); €5.719 é parcial e **não comparável** |
| 6 | v2 forced-recall em 30d, seeds 1-2 | **Ambíguo + caro** (`seed1 +3,9%`, `seed2 -14,6%`): recall funcionou (27-29 retrieves), mas custou **3× tokens** (1 turno cheio extra/dia sem compactação) |

**Achado metodológico (02/12/2026):** `config.toml` fixa `start_date = "2026-01-05"` (11 meses atrás), fazendo `commitments` (comparados contra `CURRENT_DATE`) aparecerem vencidos há ~327d e `upsert_keyed_fact(action="retire")` falhar com `retire_date_in_past`. Use `--start-date current-monday` nos pares novos para manter a sazonalidade de segunda-feira alinhada ao relógio do banco.

## Atos 7-10: campanha atualizada (Variante B `session-faithful` + `valorbrain-v3`)

| ato | cenário | pergunta que responde |
|---|---|---|
| 7 | escrita enxuta (`valorbrain-lean`) 30d, seeds 1-2 | o scaffolding eficiente é o fato estruturado? custo de tokens cai? (processo anterior morto — relançar) |
| 8 | cenário margem apertada (`tight`: fee €20/dia, capital €800) 30d, seeds 1-2 | a tese "memória protege o piso" amplifica quando ineficiência é punida? (processo anterior morto — relançar) |
| 9 | **Variante B (`--session-days 5 --start-date current-monday`)** 30d: `none` vs `valorbrain-session` vs `valorbrain-v3` | com reset real de sessão a cada 5 dias (6 sessões em 30d), o bootstrap `memory_prepare` (zero turno extra) + `recall_on_write` elimina a amnésia sem o custo 3× do v2? |
| 10 | combinado produtizável (`valorbrain-v3`, 365d ou Variante B longa) | confirma continuidade de disciplina de preço em horizonte longo com custo controlado |

## Métricas por ato

Saldo final pareado, receita/unidade e preço médio (disciplina de preço sobrevive?),
dias ociosos/mês (fio operacional), retrieves/mês (recall aconteceu?), custo API e tokens
(overhead), e nos 365d: continuidade pré/pós cada compactação.

## Ordem de execução e dependências

Onda B (paralela aos 365d em voo): atos 6 → 7 → 8, cada um ~1h wall-clock em par.
Onda C: ato 9 lança quando seed2-365d terminar (libera rate limit).
Ato 10 lança quando atos 5-7 derem leitura — é o combinado do que funcionar.
