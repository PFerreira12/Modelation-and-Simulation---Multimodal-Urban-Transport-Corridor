# Existe uma inversão entre S1 e S2 com procura elevada?

## Desenho

A [análise anterior](volume.md) sugeriu uma vantagem média de S2 a 0,50, com grande incerteza. A experiência complementar compara quatro níveis de procura automóvel (0,425, 0,450, 0,475 e 0,500) com 30 sementes por política e nível. A questão principal é a diferença de duração média por pessoa entre S1 e S2. O plano fixo S0 dá a referência para avaliar benefícios e eficiência.

As sementes 1 a 10 a 0,45 e 0,50 vêm do lote anterior (60 simulações). As restantes 300 completam as 360 observações. As sementes 11 a 30 constituem uma verificação separada em dados novos. As políticas recebem, em cada par, a mesma configuração de procura e semente. Verificam-se os percursos, os serviços de autocarro e a igualdade dos valores sorteados para cada autocarro observado na mesma semente.

Mantêm-se as distribuições de hora de ponta, incluindo o atraso inicial sintético, os 90 s entre prioridades, a extensão máxima de 10 s e a deteção a 20 s. S2 exige mais de 30 s de atraso e verifica as filas com limiar de 8 veículos e limite físico do detetor. A regra de competição é o maior atraso. Os valores de procura multiplicam os fluxos de referência do gerador. Não representam percentagens da capacidade da rede.

## Reprodução

Na raiz do projeto, no ambiente Python 3.11 do projeto, com o lote de [volume automóvel](volume.md) já gerado, executar o primeiro comando apenas para criar novos dados numa pasta vazia. O segundo pode ser repetido de forma independente com as saídas e os ficheiros de procura disponíveis.

```bash
python -m experiments.run_high_demand --jobs 4
python -m analysis.high_demand
```

Por defeito, a análise lê `results/raw/volume/` e `results/raw/high_demand/`. Usar `--volume`, `--trials` e `--out` para alterar as duas origens e o destino. Para recuperar apenas os ficheiros gerados de procura, executar `python -c "from experiments.run_high_demand import prepare; prepare()"`.

## Medidas e ficheiros

Em `results/processed/high_demand/`, `runs.csv` contém uma linha por execução e `groups.csv` as médias por nível e política. `high_demand.pdf` reúne os gráficos.

- **Passageiros.** A [média ponderada](passengers.md) inclui viagens concluídas com entrada a partir dos 900 s, carga simulada por autocarro e 1,56 pessoas por automóvel. O conjunto de viagens concluídas pode variar. Esperas antes da entrada e viagens inacabadas ficam de fora.
- **Atrasos.** `bus_time_loss_s` e `car_time_loss_s` medem tempo perdido segundo o SUMO. `stop_delay_s` mede o desvio médio assinado nas chegadas registadas a paragens após o aquecimento, incluindo o atraso inicial. Adiantamentos reduzem a média. `stop_late_pct` mede a percentagem dessas visitas com mais de 30 s de atraso. O horário é sintético.
- **Filas.** Para cada minuto entre 900 e 4500 s, divide-se `jamLengthInVehiclesSum` por 120 passos e toma-se a maior média das vias de cada acesso. A média entre acessos e minutos distingue via principal, ruas laterais e acessos laterais do G17. Nunca se somam leituras de detetores sobrepostos. O máximo de médias por minuto pode diferir da média dos máximos instantâneos usados por S2.
- **Intervenções.** `mean_priorities` cobre os 4500 s. Para eficiência, `hour_priorities` considera apenas concessões e antecipações limitadas registadas entre 900 e 4500 s. Para cada semente, `efficiency.csv` multiplica os segundos poupados por pessoa face a S0 pelo número estimado de pessoas nas viagens concluídas de S0 e divide por 60 e pelas ativações dessa política na hora. A média destas razões exprime minutos-pessoa por intervenção com população de referência comum. Não identifica o efeito causal de uma intervenção isolada. A eficiência de S0 é indefinida.
- **Incerteza.** Em `comparison.csv`, uma diferença positiva indica menor valor na política comparada (referência menos política), exceto em eficiência, onde favorece a maior razão. A linha com referência `conditional` e política `bus_priority` mede diretamente a vantagem de S1. Os intervalos individuais de 95% usam t de Student sobre 30 diferenças emparelhadas (29 graus de liberdade). Para as quatro comparações diretas de tempo por pessoa, `family_lower` e `family_upper` aplicam Bonferroni (98,75% por intervalo). Os campos `fresh_` usam apenas as 20 sementes novas comuns e IC individuais de 95%. A mediana e `clean_mean` permitem avaliar o peso dos reposicionamentos. Para a eficiência, também se exclui S0 se tiver reposicionamentos. A análise principal mantém as 30 sementes.

## Resultado

Poupança média por pessoa em segundos face a S0. A vantagem direta é o tempo de S2 menos o de S1, antes de arredondar. A última coluna apresenta intervalos simultâneos para os quatro níveis.

| Fator | Automóveis previstos/h | S1 | S2 | Vantagem de S1 | IC individual de 95% | IC ajustado |
|---|---:|---:|---:|---:|---|---|
| 0,425 | 2380 | 11,53 | 8,47 | 3,06 | [1,96 a 4,15] | [1,63 a 4,48] |
| 0,450 | 2521 | 15,98 | 14,08 | 1,90 | [0,55 a 3,25] | [0,14 a 3,65] |
| 0,475 | 2665 | 21,31 | 17,64 | 3,67 | [1,68 a 5,66] | [1,08 a 6,26] |
| 0,500 | 2805 | 24,97 | 25,00 | −0,03 | [−3,08 a 3,02] | [−4,00 a 3,94] |

Não se confirma uma inversão. A 0,500, nas primeiras dez sementes, S2 ganhou 1,29 s em média. Nas vinte novas, S1 ganhou 0,60 s (IC individual de −3,38 a 4,58). S1 foi mais rápida em 19 dos 30 pares e a mediana das diferenças favorece S1 em 1,85 s. O intervalo inclui zero e diferenças relevantes para ambos os lados. Não se demonstrou equivalência nem se identificou um limiar de saturação.

### O que acontece a 0,500

| Indicador | S0 | S1 | S2 |
|---|---:|---:|---:|
| Tempo por pessoa (s) | 224,91 | 199,94 | 199,91 |
| Tempo perdido por autocarro (s) | 119,91 | 81,59 | 82,86 |
| Tempo perdido por automóvel (s) | 131,73 | 118,64 | 117,75 |
| Desvio médio nas paragens (s) | 89,54 | 65,56 | 67,05 |
| Fila principal (veículos por acesso) | 1,37 | 0,90 | 0,91 |
| Fila lateral (veículos por acesso) | 1,59 | 1,50 | 1,48 |
| Fila lateral no G17 (veículos por acesso) | 3,65 | 3,44 | 3,35 |
| Ativações na hora de análise | 0 | 159,83 | 110,37 |
| Minutos-pessoa por ativação | — | 20,44 | 29,85 |

S2 usou 30,9% menos ativações na hora. A eficiência média favorece S2 em 9,41 minutos-pessoa por ativação (IC individual de 5,00 a 13,81). A diferença de fila lateral entre S1 e S2 é pequena e inconclusiva. Não é possível atribuir a aproximação das duas políticas à condição de fila sem um ensaio que a isole.

O SUMO registou quatro reposicionamentos em três simulações. A 0,475, S2 teve dois na semente 6. A 0,500, S0 e S1 tiveram um cada nas sementes 17 e 28, respetivamente. Excluindo os pares diretamente afetados em S1 e S2, a vantagem média de S1 passa para 3,23 s a 0,475 e 0,16 s a 0,500. Em 360 simulações houve 1793 travagens de emergência, zero colisões e nenhuma violação na auditoria dos semáforos.
