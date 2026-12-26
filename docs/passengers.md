# Tempo de viagem por pessoa na Boavista

A partir das [120 simulações de referência](baseline.md), executar na raiz do projeto com o ambiente Python ativo.

```bash
python -m analysis.passengers
```

A pasta `results/processed/passengers/` recebe os valores por simulação em `runs.csv`, as 12 médias por cenário em `comparison.csv`, as figuras `passengers.png` e `vehicles.png` e o documento vetorial `boavista.pdf`. Uma nova execução substitui estes ficheiros. Para testar outra hipótese, indicar uma pasta distinta, por exemplo com `--occupancy 1.2 --out results/processed/occupancy_120`.

## Hipóteses e unidades

O [INE, IMob 2017, figura 26](https://amt-autoridade.pt/media/1829/inquerito_mobilidade_funcionalidade_territorio_aml_amp_2017_ine.pdf#page=43) estima uma ocupação média de 1,56 pessoas por automóvel na Área Metropolitana do Porto. Aplicamos esse valor, incluindo o condutor, a todas as viagens de automóvel. Esta média regional abrange diferentes períodos e pode divergir da ocupação na Boavista de manhã.

Para cada autocarro, usamos a carga simulada constante de passageiros, sem o motorista. Admitimos que cada passageiro percorre todo o trajeto simulado desse veículo. O cálculo não representa entradas ou saídas individuais nas paragens.

1. Selecionamos viagens concluídas com entrada efetiva na rede a partir de 900 s, inclusive. Excluímos a espera anterior à entrada. Mantemos as sementes com reposicionamento de veículos pelo SUMO.
2. Multiplicamos a duração de cada viagem pela ocupação. Usamos `travel_time_s` e `load_pax` de `bus_trips.csv` e `duration` de `tripinfo.xml` para automóveis. Um autocarro vazio tem peso zero.
3. Dividimos a soma dos segundos-pessoa pela soma das ocupações em cada simulação. Calculamos esta média por modo e para o conjunto dos dois modos. O conjunto de viagens concluídas pode variar entre políticas.
4. Subtraímos a média de cada política à de S0 com a mesma semente e procura. Cada uma das dez diferenças tem peso igual. Os intervalos de confiança de 95% usam a distribuição t de Student com nove graus de liberdade e refletem apenas a variação entre sementes.

Na primeira figura, o tempo de viagem inclui o tempo nas paragens. A segunda apresenta o indicador `timeLoss` do SUMO por veículo e o número médio de prioridades. Os intervalos referem-se às poupanças face a S0. Para comparar diretamente S1 e S2 é preciso calcular as diferenças emparelhadas entre essas políticas.
