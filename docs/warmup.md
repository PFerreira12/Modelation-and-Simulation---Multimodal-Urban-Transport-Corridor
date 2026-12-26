# Aquecimento da rede da Boavista

Executar `python -m analysis.warmup` com o ambiente do projeto ativo, após as [120 simulações de referência](baseline.md). A análise usa os ficheiros existentes e escreve em `results/processed/warmup/`.

## O que se pretende medir

A rede começa vazia. O [gerador de tráfego](../gabriel_sumo_osm/tools/make_routes.py) aplica 75% da procura automóvel até aos 900 s e passa para 100% às 08h00. Para estudar a hora das 08h00 às 09h00, manter os 900 s preserva o período de interesse, incluindo a transição. Para comparar condições mais próximas de um regime estável, usar também o corte aos 1350 s (08h07m30s).

## Diagnóstico

Em cada simulação agregámos os 9000 passos de meio segundo de `summary.xml` em dez blocos de 450 s (cinco ciclos nominais). Medimos veículos presentes na rede (`running`), veículos imobilizados (`halting`) e velocidade média (`meanSpeed`, m/s). A velocidade exclui instantes sem veículos.

A referência de cada semente é a sua média entre 2700 e 4500 s. Por cenário, dividimos a média das diferenças emparelhadas pela média de referência e multiplicamos por 100. As margens em pontos percentuais usam o mesmo denominador e o erro padrão das diferenças com t de Student para 9 graus de liberdade. A referência é empírica e pode também variar ao longo do tempo.

| Início do bloco (s) | Maior desvio absoluto | Cenários dentro de 10% | Dentro de 5% |
|---|---:|---:|---:|
| 900 | 12,1% | 8/12 | 0/12 |
| 1350 | 5,7% | 12/12 | 11/12 |
| 1800 | 4,5% | 12/12 | 12/12 |
| 2250 | 5,2% | 12/12 | 11/12 |

As tolerâncias são escolhas exploratórias aplicadas às três médias em simultâneo. Não demonstram estacionariedade ou equivalência estatística. S2 com e sem atraso inicial coincide na procura baixa.

## Sensibilidade dos resultados

Incluímos as viagens concluídas com partida efetiva a partir de cada corte. O fim mantém-se aos 4500 s. Adiar a recolha encurta a amostra e aumenta o peso relativo das viagens perto do fim, onde algumas viagens longas não chegam a terminar. Esta análise não isola o efeito de prolongar o aquecimento com uma hora completa de observação.

A vantagem de S1 sobre S2 permanece positiva nas 12 combinações de procura e corte, incluindo os limites inferiores dos IC individuais de 95% para o [tempo por pessoa](passengers.md) e para o tempo perdido por autocarro e por automóvel. As janelas sobrepõem-se. Os intervalos não têm ajuste para comparações múltiplas.

- `blocks.csv` contém as médias dos blocos por semente. `diagnostics.csv` apresenta os desvios e as tolerâncias.
- `windows.csv` contém as medidas por semente e corte. `savings.csv` apresenta a diferença entre a referência e a política, em segundos, e a semiamplitude do IC de 95% (`_half95`). Um valor positivo favorece a política.
- `warmup.pdf` e `warmup.png` resumem o diagnóstico e a comparação direta.
