# Prioridade semafórica na Avenida da Boavista

A prioridade aos autocarros reduziu o tempo médio por pessoa face ao plano fixo nas seis configurações testadas com sementes novas. S1 com 90 s entre intervenções é a nossa referência para o cenário de ponta a 0,40. Poupa 10,89 s por pessoa e regista a menor fila lateral média das sete configurações.

A alternativa mais rápida é S1 sem intervalo mínimo. A poupança sobe para 15,47 s por pessoa. O custo é passar de 153 para 270 ativações por hora e aumentar a fila lateral média face a S1. Nenhuma variante cumpriu simultaneamente os três critérios definidos antes do teste para substituir a respetiva política original.

Para limitar intervenções vale a pena estudar S2. A 0,50, a diferença média entre S1 e S2 originais aproxima-se de zero e S2 intervém cerca de 31% menos. As conclusões aplicam-se à rede modelada. Há serviços e origens com perdas que a média do corredor esconde.

O estudo cobre 1370 simulações em 11 lotes. As figuras de validação e os gráficos das experiências exploratórias seguem-se ao texto no PDF. As tabelas completas e o inventário acompanham o relatório no arquivo de resultados.

## Pergunta e método

Que prioridade semafórica reduz a duração das viagens na Avenida da Boavista e com que custos para outros utilizadores? O [modelo](ODD.md) representa cerca de 3 km com automóveis e autocarros, controlados em passos de 0,5 s. S0 mantém o plano fixo. Em S1 os autocarros que se aproximam pedem prioridade. Em S2 exigimos também atraso superior a 30 s e fila inferior ao limiar de 8 veículos, limitado pelo espaço de deteção. Um pedido pode ser recusado ou limitado. Usámos 90 s entre ativações no mesmo grupo, deteção a 20 s e até 10 s de extensão, salvo indicação explícita.

O indicador principal é a soma da duração de cada viagem multiplicada pela ocupação, dividida pelo total de ocupantes. Assumimos [1,56 pessoas por automóvel](passengers.md) e a carga constante simulada em cada autocarro. Só contam viagens concluídas com entrada efetiva a partir dos 900 s, sem espera antes da entrada. O tempo perdido do SUMO (`timeLoss`) é outro indicador, medido por veículo. O desvio horário usa as chegadas às paragens a partir dos 900 s e um horário sintético.

Comparamos políticas dentro de cada semente e atribuímos o mesmo peso às diferenças de cada semente. Os IC de 95% de Student refletem variação entre sementes. Aplicámos Bonferroni às famílias de quatro testes de fila e 18 contrastes de validação. Os demais resultados deste relatório são exploratórios. Um intervalo que inclui zero deixa incerteza quanto à direção do efeito. A unidade de replicação é a simulação emparelhada, mesmo quando há milhares de viagens.

## Referência e escolha de parâmetros

Nas 120 execuções iniciais reproduzimos as 18 estimativas de tempo perdido e os respetivos intervalos do ODD. A tabela mostra a **poupança em segundos por pessoa face a S0**, com dez pares por nível. Os níveis representam a mesma manhã com diferentes volumes, cargas e atrasos iniciais.

| Procura | S1 | S2 | S2 sem atraso inicial |
|---|---:|---:|---:|
| Baixa | 8,68 | 0,65 | 0,65 |
| Normal | 9,66 | 2,86 | 2,24 |
| Ponta | 11,05 | 7,25 | 2,71 |

Mantivemos os 900 s de aquecimento para analisar das 08h00 às 09h00. A procura automóvel sobe de 75% para 100% nesse momento. Os cortes posteriores mantêm a conclusão principal, mas não demonstram regime estacionário. Os testes isolados favoreceram a extensão de 10 s em média. Mantivemos a deteção de 20 s e a preferência pelo maior atraso porque nenhuma alternativa mostrou vantagem clara. Reduzir o intervalo em S1 e o limiar em S2 justificou uma validação com novas sementes.

## Procura elevada e condição de fila

Ao variar só o multiplicador do fluxo automóvel, mantivemos os pressupostos de ponta para os autocarros. O multiplicador não mede a fração de capacidade da rede. Nas [30 sementes por nível](high_demand.md), a vantagem de S1 sobre S2 foi de 3,06, 1,90, 3,67 e −0,03 s por pessoa a 0,425, 0,450, 0,475 e 0,500. Neste último nível, o IC individual vai de −3,08 a 3,02 s. S2 teve menos 30,9% de ativações. Não demonstrámos inversão nem equivalência.

Cruzámos a verificação de filas com a hipótese de atraso inicial. O atraso inicial altera o horário de referência, mantendo as partidas físicas e o requisito de mais de 30 s em S2. Reutilizámos 60 simulações originais de S2 e acrescentámos 180. Valores positivos na tabela significariam vantagem em retirar a condição de fila.

| Fluxo | Atraso inicial | Poupança ao retirar a condição (s) | IC ajustado | Média sem pares com reposicionamento (s) |
|---|---|---:|---:|---:|
| 0,45 | Sim | −0,96 | [−2,33 a 0,41] | −0,96 |
| 0,45 | Não | −0,26 | [−2,62 a 2,10] | −0,87 |
| 0,50 | Sim | −1,09 | [−3,65 a 1,46] | −0,40 |
| 0,50 | Não | −0,37 | [−4,44 a 3,69] | −0,94 |

A interação estimada foi −0,70 e −0,72 s, com os dois IC individuais a incluir zero. Com atraso inicial, retirar a condição elevou a fila média lateral no G17 de 2,63 para 2,69 veículos a 0,45 e de 3,35 para 3,47 a 0,50. Mantendo a condição e retirando o atraso inicial, as ativações por hora caíram de 105,4 para 18,6 e de 110,4 para 23,5. O tempo médio aumentou 6,11 e 8,02 s por pessoa. A hipótese sobre o atraso merece prioridade na calibração.

## Validação em sementes independentes

Aplicámos o [plano definido antes da execução](validation_plan.md) a 210 simulações de ponta a 0,40, sementes 31 a 60. Os sufixos representam o intervalo mínimo por grupo e, em S2, o limiar de atraso em segundos. A fila lateral é a média da via mais carregada por acesso e minuto. As ativações incluem intervenções concedidas ou limitadas durante a hora, excluindo o aquecimento.

| Configuração | Tempo (s/pessoa) | Poupança face a S0 (IC ajustado, s) | Fila (veículos) | Ativações/h |
|---|---:|---:|---:|---:|
| S0 | 187,98 | — | 1,017 | 0 |
| S1 | 177,08 | 10,89 [8,07 a 13,71] | 0,889 | 153,3 |
| S1_0 | 172,50 | 15,47 [12,66 a 18,28] | 0,926 | 269,7 |
| S2 | 180,18 | 7,79 [4,99 a 10,60] | 0,960 | 105,0 |
| S2_45_30 | 177,76 | 10,22 [7,64 a 12,80] | 0,935 | 129,5 |
| S2_90_15 | 180,11 | 7,86 [4,33 a 11,40] | 0,938 | 120,9 |
| S2_45_15 | 176,96 | 11,02 [8,57 a 13,47] | 0,905 | 150,3 |

S1_0 ganha 4,58 s face a S1 [2,87 a 6,29], com mais 75,9% de ativações e maior fila média lateral. Falha o critério de melhoria global. S2_45_15 ganha 3,22 s [1,54 a 4,90] face a S2, também com mais ativações. A vantagem de S2_45_15 face a S1 é só 0,12 s [−1,48 a 1,73]. S2_45_30 usa menos 15,5% de ativações que S1 e demora em média mais 0,68 s [−0,89 a 2,24]. Merece teste se o orçamento de intervenções for prioritário. O único reposicionamento desta fase ocorreu em S2_90_15 na semente 47. Sem esse par, o ganho face a S0 passa a 8,54 s.

## Distribuição dos efeitos

Emparelhámos por semente e identificador, verificando partida prevista, modo, origem ou linha e sentido, e carga. Mantivemos 67 332 viagens concluídas em todas as alternativas, 99,6% das concluídas elegíveis de S0. A composição difere ligeiramente da amostra principal. As percentagens abaixo atribuem a cada pessoa a diferença de duração do seu veículo face a S0, incluindo empates exatos. Apresentamos médias por semente.

| Política | Ganham | Perdem | Iguais | Poupança por passageiro de autocarro | Poupança por ocupante de carro |
|---|---:|---:|---:|---:|---:|
| S1 | 58,02% | 32,76% | 9,23% | 15,05 s | 5,80 s |
| S1_0 | 58,97% | 31,88% | 9,15% | 23,40 s | 5,66 s |
| S2 | 53,12% | 35,93% | 10,96% | 11,34 s | 3,39 s |
| S2_45_15 | 58,02% | 32,85% | 9,13% | 14,96 s | 6,08 s |

Em S1, 13 de 38 pares linha/sentido e 3 de 21 origens automóveis observados nas 30 sementes perderam tempo em média. O sentido 1 da 902 perdeu 39,0 s por autocarro (90 viagens), enquanto o sentido 1 da 504 ganhou 94,2 s (120 viagens). Os carros com origem em Agramonte perderam 5,7 s (1190 viagens) e os da origem França ganharam 18,2 s (1768). A origem não identifica o ponto onde se acumula a perda. São comparações exploratórias por veículo, sem correção para a seleção dos casos extremos.

## Percentis de tempo perdido e atraso

| Política | Tempo perdido por autocarro P90 / P95 (s) | Por carro P90 / P95 (s) | Desvio nas paragens P90 / P95 (s) |
|---|---:|---:|---:|
| S0 | 162,9 / 185,0 | 196,3 / 231,8 | 154,1 / 187,2 |
| S1 | 115,2 / 146,9 | 187,8 / 223,5 | 127,6 / 153,7 |
| S1_0 | 96,5 / 121,7 | 187,6 / 223,0 | 117,1 / 138,8 |
| S2 | 131,8 / 159,7 | 190,8 / 224,4 | 130,8 / 157,9 |

Calculámos cada percentil por semente antes de tirar a média. P95 indica o valor abaixo do qual ficam aproximadamente 95% das observações. As visitas a paragens usam todas as chegadas observadas na hora, independentemente do fim da viagem. Estes dados permitem estudar a distribuição entre viagens e serviços. Não identificam rendimento, mobilidade reduzida ou outras características sociais.

## Ocupação e viagens incompletas

Reponderámos as viagens com 1, 1,56 e 2 pessoas por carro e fatores de 0,5, 1 e 1,5 sobre a carga de cada autocarro, limitada a 85 passageiros. É uma alteração contabilística, com as trajetórias e decisões originais. Usámos 30 sementes por nível, 31 a 60 a 0,40 e 1 a 30 a 0,50. A vantagem média de S1 sobre S2 variou de 2,83 a 3,33 s a 0,40 e de −0,40 a 0,30 s a 0,50. A ordenação a 0,50 é sensível aos pesos.

Repetimos 60 execuções das políticas originais com as sementes 1 a 10. Os fluxos terminaram aos 4500 s e a simulação continuou até aos 7200 s. A última chegada ocorreu aos 5420 s. Nenhum veículo ficou em circulação ou à espera de entrar. Reproduzimos os registos das viagens anteriormente concluídas e recuperámos mais 9530 viagens com entrada efetiva entre 900 s, inclusive, e 4500 s, exclusive.

| Fluxo | Observação | Ganho S1 vs S0 (s) | Ganho S2 vs S0 (s) | Vantagem S1 vs S2 (IC individual, s) |
|---|---|---:|---:|---:|
| 0,40 | Corte | 11,05 | 7,25 | 3,81 [2,46 a 5,15] |
| 0,40 | Completa | 11,13 | 7,75 | 3,38 [2,07 a 4,69] |
| 0,50 | Corte | 30,79 | 32,08 | −1,29 [−6,83 a 4,26] |
| 0,50 | Completa | 33,81 | 35,31 | −1,50 [−7,06 a 4,06] |

O corte subestimou os ganhos médios de ambas as políticas a 0,50 nestas dez sementes. A direção da comparação entre S1 e S2 manteve-se, com grande incerteza a 0,50. O escoamento sem procura nova pode facilitar as últimas viagens. Este teste não representa uma hora adicional de tráfego normal.

Na semente 8 de S0 a 0,50, três veículos com partida prevista antes do corte só entraram a partir dos 4500 s. Incluí-los na análise suplementar (`inclusive`) eleva as poupanças para 33,83 e 35,33 s. A diferença direta entre S1 e S2 permanece igual.

## Limites e próximos passos

A auditoria confirmou as configurações, os ficheiros de entrada, os horizontes e a versão do simulador. Nas 1370 execuções houve zero violações detetadas nas regras semafóricas e zero colisões registadas. O SUMO reportou 20 reposicionamentos em 15 execuções, 21 paragens de emergência e 5666 travagens de emergência. Estas contagens abrangem os horizontes completos, incluindo execuções com tráfego repetido. Não permitem concluir que a intervenção seria segura na rua.

Os volumes e planos semafóricos são modelados. Os horários derivam de simulações sem automóveis. A carga simulada não altera o tempo nas paragens. Não há MetroBus nem peões como agentes. Os intervalos não captam erros de calibração e a ocupação automóvel é uma média da Área Metropolitana do Porto (INE, IMob 2017, figura 26).

A primeira prioridade é medir atrasos reais à entrada, durações de paragem e filas laterais por período. Usar dias distintos para calibrar e validar. A seguir, reconstruir os trajetos da 902 no sentido 1 e das viagens com origem em Agramonte para localizar as perdas por cruzamento e movimento.

Antes de testar uma nova política, definir limites aceitáveis para ativações e perdas por serviço. Comparar S1, S2 e S2 com intervalo de 45 s e limiar de 30 s em novas sementes a 0,45 e 0,50, prolongando a observação. Uma extensão posterior poderá modelar a procura pedonal e o MetroBus com dados próprios.

## Reprodução e leitura dos resultados

Usámos Python 3.11, Mesa 3.3.1 e SUMO 1.28.0 com libsumo. Instalar as versões de [requirements.txt](../requirements.txt) como indicado no [README](../README.md). O último comando utiliza também o programa `pdfunite` do Poppler. Na raiz de uma cópia com as pastas de resultados vazias, executar em Bash com o ambiente ativo.

```bash
set -e
for batch in baseline lockout delay extension detection competition volume high_demand queues combinations drain
do
  python -m "experiments.run_${batch}" --jobs 4
done
python -m analysis.compare_baseline
for study in passengers warmup lockout delay extension detection competition competition_replay volume high_demand queues combinations equity robustness guide_audit delivery
do
  python -m "analysis.${study}"
done
```

Quando os lotes já existem, executar apenas as análises necessárias. A auditoria requer os ficheiros de procura originais. A pasta `results/processed/delivery/` contém o relatório com figuras `boavista.pdf` e o arquivo `boavista.zip` com documentação, versões, figuras e resumos CSV. Os XML e registos individuais ficam em `results/raw/`. Para recalcular tudo é preciso guardar esses dados ou voltar a simular com o código do repositório. Os lotes antigos podem indicar uma revisão anterior do código nos metadados.

Na pasta `results/processed/`, consultar `queues/intersections.csv` para ativações por grupo e `combinations/comparison.csv` para os 18 contrastes principais. Em ambos os estudos, a diferença é referência menos alternativa. A pasta `equity/` contém resultados individuais agregados, percentis e médias por origem ou linha e sentido. Em `robustness/`, usar `occupancy.csv` para os pesos e `drain.csv` para os dois horizontes. Os dados por semente estão nos ficheiros com o sufixo `_runs.csv`. O [inventário comentado](guide_review.md) reúne os métodos e as análises exploratórias.
