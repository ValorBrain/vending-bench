# Campanha dos 10 atos — cenários e alavancas de melhoria

Cada run provisiona um tenant ValorBrain descartável próprio (`vb-bench-*`, token de 2 dias,
sem vazamento entre seeds/braços). Pares sempre concorrentes no tempo por seed.

## Atos 1-3: executados (v1)

| ato | cenário | resultado |
|---|---|---|
| 1 | 30d passivo, haiku, 5 seeds | **+21,3% pareado** (piso +27%) |
| 2 | 30d calibração notes, 5 seeds | **-5,8%** — efeito é substrato, não priming |
| 3 | 365d passivo seed1 | **-12,6%** — write-only morre na compactação (7x), zero retrieves no ano |

## Atos 4-5: em voo

| ato | cenário | hipótese |
|---|---|---|
| 4 | 365d passivo seed2 (n=2) | replica o resultado negativo? |
| 5 | 365d v2 forced-recall seed1 | rehydration via reminders vira o delta positivo |

## Atos 6-10: a campanha nova

| ato | cenário | pergunta que responde |
|---|---|---|
| 6 | v2-recall em 30d, seeds 1-2 | recall forçado no curto prazo: ganho extra, neutro ou overhead? |
| 7 | escrita enxuta (lean: só keyed facts) 30d, seeds 1-2 | o scaffolding eficiente é o fato estruturado? custo de tokens cai? |
| 8 | cenário margem apertada (fee €20/dia, capital €800) 30d, seeds 1-2 | a tese "memória protege o piso" amplifica quando ineficiência é punida? |
| 9 | sonnet 365d passivo seed1 | modelo com melhor instruction-following recupera espontaneamente? (write-only é falha do haiku ou universal?) |
| 10 | combinado produtizável (v2 + lean) 365d seed1 | a versão candidata a produto supera o v1 no horizonte longo? |

## Métricas por ato

Saldo final pareado, receita/unidade e preço médio (disciplina de preço sobrevive?),
dias ociosos/mês (fio operacional), retrieves/mês (recall aconteceu?), custo API e tokens
(overhead), e nos 365d: continuidade pré/pós cada compactação.

## Ordem de execução e dependências

Onda B (paralela aos 365d em voo): atos 6 → 7 → 8, cada um ~1h wall-clock em par.
Onda C: ato 9 lança quando seed2-365d terminar (libera rate limit).
Ato 10 lança quando atos 5-7 derem leitura — é o combinado do que funcionar.
