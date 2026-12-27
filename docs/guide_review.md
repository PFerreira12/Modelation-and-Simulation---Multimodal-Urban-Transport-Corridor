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

São 920 execuções armazenadas. As tabelas reutilizam controlos e não devem ser somadas. Na procura baixa, a referência e a variante sem atraso inicial coincidem por construção. As dez repetições para analisar a competição não aumentam o tamanho da amostra.

Cada análise tem gráficos e diferenças emparelhadas por semente com intervalos de confiança. A análise do aquecimento mantém o fim fixo e testa a sensibilidade a excluir mais viagens. O corte aos 900 s ainda inclui a transição da procura automóvel de 75% para 100%. Estabilidade em regime permanente continua por demonstrar.

## Verificação local

Executar `python -m analysis.guide_audit` após gerar todos os lotes, mantendo os ficheiros de procura. A verificação cruza os planos com as linhas dos resumos e compara cada configuração guardada com os argumentos da experiência. Confere a versão do SUMO, a rede, os tempos, a auditoria semafórica e os identificadores de conteúdo dos ficheiros de entrada. Em `results/processed/guide_audit/` ficam o inventário por lote, as simulações com reposicionamentos e as médias e medianas de tempo perdido por configuração.

As 920 execuções passaram a auditoria semafórica e usaram SUMO 1.28.0. Houve 14 reposicionamentos em 10 execuções. A contagem inclui o mesmo evento repetido nas duas variantes equivalentes de procura baixa.

Os dados brutos e os gráficos gerados estão excluídos do Git. As instruções de reprodução estão nos documentos acima. O [README em inglês](../README_EN.md) apresenta a arquitetura atual. O README em português ainda descreve o protótipo inicial.

## O que falta investigar

As cinco experiências enumeradas na secção 5 e as tarefas analíticas da secção 6 estão cobertas. A coluna de sugestões da secção 2 é mais ampla. Os controlos abaixo servem para responder a perguntas adicionais. A regra personalizada de passageiros da secção 5 é um exemplo de extensão opcional.

1. **Separar o efeito da fila do efeito do atraso.** Usar S2 a 0,45 e 0,50 com a condição de fila ativa e desativada, cruzando com atraso inicial ativo e desativado. Manter a condição de atraso e os outros parâmetros. Medir a diferença S1–S2, filas em G17 e impactos nas vias laterais. Com 30 sementes, reutilizam-se os dois grupos atuais e são precisas 180 novas execuções. Evitar confundir desligar a condição de fila com mudar a definição dos detetores.
2. **Testar combinações em sementes independentes.** Comparar S1 com 0 e 90 s entre prioridades e S2 com 45 e 90 s, cruzados em S2 com limiares de atraso de 15 e 30 s. Usar sementes novas para evitar escolher e avaliar a configuração nos mesmos dados. Fixar antes do teste os critérios de tempo por pessoa, filas laterais e número de intervenções.
3. **Medir a sensibilidade à ocupação e ao fim da observação.** Reponderar os tempos com outras ocupações automóveis sem repetir o SUMO. Para verificar o efeito das viagens longas excluídas, encerrar as entradas aos 4500 s e deixar escoar a rede até concluir as viagens iniciadas na hora. Isto requer uma experiência nova.
4. **Preparar a entrega.** Consolidar as figuras e tabelas num relatório com versões e comandos, atualizar a página inicial em português e arquivar os resumos com o trabalho entregue. Indicar que os horários, volumes e planos são sintéticos ou modelados, que os passageiros não alteram a duração das paragens e que o MetroBus e os peões como agentes estão ausentes. Não extrapolar o resultado para a operação real sem dados locais.
