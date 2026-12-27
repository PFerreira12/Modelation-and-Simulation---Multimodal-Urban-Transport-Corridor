# Revisão do guia de experiências do André

Este documento acompanha o [guia original](GUIDE_FOR_PEDRO.md). Os resultados reproduzidos usam SUMO 1.28.0 e o modelo com o sinal G21 corrigido. O cenário de referência continua com 90 s entre prioridades, 30 s de atraso, extensão máxima de 10 s, deteção a 20 s e competição pelo maior atraso.

## Secções 4 a 6 do guia

| Entrega | Evidência | Execuções novas |
|---|---|---:|
| Referência e S2 sem atraso inicial | [Dez sementes, três níveis, três políticas e controlo de S2](baseline.md) | 120 |
| Intervalo entre prioridades | [S1 e S2 a 0, 45 e 180 s](lockout.md) | 60 |
| Limiar de atraso | [S2 a 0, 15, 60 e 120 s, com e sem atraso inicial](delay.md) | 80 |
| Extensão máxima | [S1 e S2 a 5, 15 e 20 s](extension.md) | 60 |
| Deteção | [S1 e S2 a 10, 15 e 30 s](detection.md) | 60 |
| Competição | [Três alternativas ao maior atraso](competition.md) | 30 |
| Outros volumes automóveis | [Oito níveis, com autocarros de hora de ponta](volume.md) | 210 |
| Comparação complementar | [Quatro níveis com 30 sementes por política](high_demand.md) | 300 |
| Tempo por pessoa | [Ocupação automóvel do INE, viagens e cargas simuladas](passengers.md) | Reanálise |
| Aquecimento | [Quatro cortes e perfis temporais](warmup.md) | Reanálise |

Os oito lotes acima somam 920 execuções. As fases seguintes acrescentam 450, num total de 1370. As tabelas reutilizam controlos e não devem ser somadas. Na procura baixa, a referência e a variante sem atraso inicial coincidem por construção. As dez repetições para analisar a competição não aumentam o tamanho da amostra.

As análises exploratórias têm gráficos e diferenças emparelhadas por semente com intervalos de confiança. A análise do aquecimento mantém o fim fixo e testa a sensibilidade a excluir mais viagens. O corte aos 900 s ainda inclui a transição da procura automóvel de 75% para 100%. Estabilidade em regime permanente continua por demonstrar.

## Verificação local

Executar `python -m analysis.guide_audit` após gerar todos os lotes, mantendo os ficheiros de procura. A verificação cruza os planos com as linhas dos resumos e compara cada configuração guardada com os argumentos da experiência. Confere a versão do SUMO, a rede, os tempos, a auditoria semafórica e os identificadores de conteúdo dos ficheiros de entrada. Em `results/processed/guide_audit/` ficam o inventário por lote, as simulações com reposicionamentos e as médias e medianas de tempo perdido por configuração.

As 1370 execuções passaram a auditoria semafórica e usaram SUMO 1.28.0. Houve 20 reposicionamentos em 15 execuções. A contagem inclui o mesmo evento repetido nas duas variantes equivalentes de procura baixa.

## Estudos complementares concluídos

| Pergunta | Execuções novas | Análise |
|---|---:|---|
| A condição de fila explica a aproximação de S1 e S2? | 180 | `analysis.queues` |
| As melhores combinações repetem os ganhos em sementes novas? | 210 | `analysis.combinations` e [plano](validation_plan.md) |
| Que linhas e origens ganham ou perdem tempo? | Reanálise | `analysis.equity` |
| Quanto contam as ocupações e as viagens incompletas? | 60 | `analysis.robustness` |

As cinco experiências da secção 5 e as tarefas analíticas da secção 6 do [guia original](GUIDE_FOR_PEDRO.md) estão cobertas. A regra personalizada de passageiros é uma extensão opcional. A secção 2 inclui outras sugestões de parâmetros que não foram todas testadas.

O [relatório](relatorio.md) contém resultados, limitações, propostas de trabalho futuro e comandos para reproduzir o estudo e gerar o PDF e o arquivo. Os resultados gerados ficam fora do Git. O [README](../README.md) descreve a arquitetura atual.
