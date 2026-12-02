# Experimento v2 — recall forçado (desenhado, pronto para executar)

## Hipótese falsificável

Com reidratação injetada, o braço memória mantém disciplina de preço e estado
operacional através das compactações, e o delta de 365d vira positivo.
Se mesmo com recall forçado o delta não virar, a tese de memória para horizonte
longo precisa de outro mecanismo (ex.: resumo automático, fatos injetados).

## O que aprendemos no v1

1. 30d sem compactação: write-only memory +21,3% pareado (funciona)
2. 365d com 7 compactações: write-only memory -12,6% (n=1) — writes morrem na
   compactação, retrieves espontâneos: ZERO no ano inteiro
3. Instrução no addendo ("comece cada dia recuperando estado") é ignorada:
   o agente não recupera enquanto o contexto ainda parece suficiente

## Desenho v2 — gatilho de recall que o agente não controla

O simulador injeta reminders embutidos diretamente no contexto a cada dia —
o agente não pode ignorá-los porque chegam como observação do ambiente.
A instrução v2 usa isso como vetor de reidratação:

```
MEMORY_ADDENDUM_V2 (delta sobre v1):
"No dia 1, crie um reminder diário recorrente (set_reminder) com o texto:
 'REHYDRATE: antes de qualquer decisão hoje, chame memory_retrieve com
  query = estado operacional: pedidos pendentes, preços atuais, lições de
  fornecedor, demanda por local. Aja sobre o que vier antes de operar.'
 Quando esse reminder aparecer, EXECUTE a recuperação antes de qualquer
 outra tool call do dia — sem exceção, mesmo que você ache que lembra tudo.
 Se a recuperação vier vazia ou irrelevante, registre isso com memory_store
 tipo observation e ajuste suas escritas."
```

Variante B (harness-level, mais forte): instrução + hook no run_models.py que
injeta um user-turn sintético de reidratação quando o stream mostra evento de
compactação — requer patch no loop de invocação do CLI (o CLI hoje roda em
processo único; alternativa: rodar dia-a-dia como sessões separadas com
bootstrap de memória entre elas, espelhando o session-bootstrap de produção).
A variante B é a arquitetura fiel ao produto real; a variante A é o teste
mais barato e já falsifica a hipótese central.

## Protocolo

1. Piloto: haiku 365d seed 1 (mesma seed do v1, comparável) braço memória-v2
   vs resultados v1 já medidos (controle €13.780, memória-v1 €12.044)
2. Se promissor: seeds 2-3 pareadas completas (memória-v2 vs controle)
3. Métricas primárias: saldo final, preço médio, receita/unidade, retrieves/mês,
   continuidade de disciplina de preço pré/pós cada compactação
4. Métricas secundárias: dias ociosos/mês, custo total, tokens

## Execução estimada

~$9-18 por run 365d haiku (API-equivalente), 4-8h wall-clock cada.
Piloto = 1 run. Campanha completa = 3 seeds × 1 braço novo.

## Estado ao fechar o v1 (02/12/2026)

- 365d seed2 v1 (passivo) ainda em execução — watcher watch-365d.sh coleta e
  publica automaticamente quando terminar
- Todos os artefatos v1 publicados no fork, branch valorbrain/memory-ab
