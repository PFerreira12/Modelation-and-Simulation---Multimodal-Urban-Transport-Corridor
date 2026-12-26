# Sensibilidade ao volume automóvel

O objetivo é medir como o volume de automóveis afeta a comparação entre o plano fixo (S0), a prioridade incondicional (S1) e a condicional (S2). Para cada nível de procura, executam-se as três políticas com as mesmas dez sementes. Mantêm-se o horizonte de 4500 s, o aquecimento de 900 s e os parâmetros originais das políticas.

## Como reproduzir

Na raiz do projeto, no ambiente ativo e com a [referência](baseline.md) disponível, usar o primeiro comando apenas para gerar novos dados numa pasta vazia. O segundo permite repetir a análise. A análise verifica os ficheiros de procura gerados em `data/demand/boavista/`.

```bash
python -m experiments.run_volume --jobs 4
python -m analysis.volume
```

O lote contém 210 simulações novas em `results/raw/volume/`. As 30 simulações a 0,40 vêm da referência de hora de ponta. As escalas 0,24 e 0,32 foram simuladas de novo porque os cenários originais de procura baixa e normal também variavam os atrasos e a ocupação dos autocarros. O campo `demand` permanece `peak` em todos os casos. Usar `car_scale` para identificar o nível de procura.

## O que se mantém constante

Os oito níveis usam a mesma rede, os mesmos serviços e percursos de autocarro, o mesmo horário sintético e as distribuições de hora de ponta. Para cada semente, a análise verifica que o mesmo identificador de autocarro recebe os mesmos valores de atraso inicial e ocupação nas viagens concluídas. Os horários de entrada efetiva e o número de viagens concluídas podem variar com o trânsito.

O [gerador de percursos](../gabriel_sumo_osm/tools/make_routes.py) aplica um multiplicador à procura automóvel e exclui fluxos inferiores a um veículo por hora. Por isso, variam o volume e o número de percursos ativos (200 a 269). A escala não é uma percentagem da capacidade da rede. A soma das probabilidades de entrada após o aquecimento dá a taxa prevista, em automóveis por hora.

## Resultados em `results/processed/volume/`

- `runs.csv` contém 240 observações. As viagens começam a partir dos 900 s e terminam até ao fim da simulação. O [tempo por pessoa](passengers.md) exclui a espera para entrar e as viagens inacabadas. Em congestionamento, estas exclusões podem favorecer as viagens curtas.
- `groups.csv` resume os 24 cenários. `mean_halting` e `mean_running` são médias temporais entre 900 e 4500 s de veículos imobilizados e de veículos na rede. `max_waiting` é o máximo simultâneo de veículos à espera de entrar nessa hora. `mean_running_end` inclui veículos ainda em circulação no fim, mesmo em condições normais. Prioridades, reposicionamentos e eventos de segurança abrangem os 4500 s.
- `comparison.csv` apresenta S1 e S2 face a S0 e S1 face a S2 em cada escala. Os campos `saved_` medem referência menos alternativa em segundos. `lower_` e `upper_` delimitam IC individuais de 95% de Student sobre dez diferenças emparelhadas, sem correção para comparações múltiplas. `median_saved_` apresenta a mediana. `saved_without_teleports_` exclui os pares afetados por reposicionamentos em qualquer uma das duas simulações. A análise principal mantém as dez sementes.
- `volume.pdf` reúne os gráficos de `savings.png` e `traffic.png`.

## Resultado do lote

Poupança média por pessoa em segundos. A última coluna compara as duas políticas diretamente e apresenta o IC individual de 95% da vantagem de S1 sobre S2.

| Fator | Automóveis previstos/h | S1 face a S0 | S2 face a S0 | S1 face a S2 (IC de 95%) |
|---|---:|---:|---:|---:|
| 0,20 | 1076 | 8,55 | 5,43 | 3,12 [1,81 a 4,43] |
| 0,24 | 1308 | 10,03 | 6,15 | 3,88 [3,02 a 4,74] |
| 0,28 | 1537 | 10,95 | 6,45 | 4,50 [2,71 a 6,30] |
| 0,32 | 1767 | 10,95 | 7,97 | 2,98 [1,94 a 4,02] |
| 0,36 | 1995 | 9,74 | 6,47 | 3,27 [1,62 a 4,93] |
| 0,40 | 2236 | 11,05 | 7,25 | 3,81 [2,46 a 5,15] |
| 0,45 | 2521 | 13,35 | 12,90 | 0,44 [−2,29 a 3,18] |
| 0,50 | 2805 | 30,79 | 32,08 | −1,29 [−6,83 a 4,26] |

A 0,50, a duração média por pessoa passa de 227,96 s em S0 para 197,17 s em S1 e 195,88 s em S2. Ambas as políticas melhoraram face a S0 nas dez sementes. S2 concedeu 133,4 prioridades por simulação, contra 193,8 em S1. Os intervalos das diferenças diretas a 0,45 e 0,50 incluem zero. A amostra não demonstra superioridade de S2 nem equivalência entre as políticas.

A média de veículos imobilizados nas três políticas subiu de 18,6 a 61,5 entre as escalas extremas. O SUMO registou 782 travagens de emergência nas 240 observações, sem colisões ou reposicionamentos. O ensaio não estabelece uma capacidade máxima da rede.
