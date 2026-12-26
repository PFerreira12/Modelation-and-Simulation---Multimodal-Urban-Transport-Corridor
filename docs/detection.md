# Antecedência de deteção dos autocarros

Em procura elevada, o [modelo](../src/model/policies/bus_priority.py) permite um pedido quando o tempo estimado até à linha de paragem é inferior a `detection.detection_eta_s`. O limite determina quando o pedido se torna possível. O instante efetivo da intervenção depende também da fase, das filas, dos pedidos concorrentes e das regras de segurança.

## Reprodução

Na raiz do projeto, no ambiente ativo e com a [referência](baseline.md) disponível, usar o primeiro comando apenas para gerar novos dados numa pasta vazia. O segundo permite repetir a análise.

```bash
python -m experiments.run_detection --jobs 4
python -m analysis.detection
```

As 60 experiências em `results/raw/detection/` cruzam S1 e S2, limites de 10, 15 e 30 s e sementes de 1 a 10. A análise recupera 30 simulações de referência (S0, S1 e S2 a 20 s). S0 segue o plano fixo. Mantêm-se o intervalo mínimo de 90 s, o limiar de atraso de 30 s e a extensão máxima de 10 s.

## Ficheiros em `results/processed/detection/`

- `runs.csv` apresenta 90 simulações. O [registo de decisões](output_schema.md) omite pedidos já satisfeitos pelo verde e suprime decisões repetidas. Por isso, `logged_passages` conta pares distintos de autocarro e grupo semafórico com pelo menos uma decisão registada. `served_passages` conta os que receberam prioridade pelo menos uma vez e `refused_only` conta os restantes. Uma passagem pode ter várias ativações. `mean_activation_eta_s` é o tempo estimado médio até à linha no momento da ativação.
- `comparison.csv` compara cada alternativa com S0, com a mesma política a 20 s e S1 com S2 ao mesmo limite. Inclui ainda 10 contra 15 s. Valores positivos em `saved_` indicam poupança face à referência. `lower_` e `upper_` são limites de IC individuais de 95% de Student sobre dez diferenças emparelhadas, sem ajuste para comparações múltiplas.
- `detection.pdf` e `detection.png` mostram as poupanças [por pessoa](passengers.md) para viagens concluídas com entrada a partir dos 900 s e as prioridades concedidas durante os 4500 s.

## Interpretação

Os 20 s apresentam a maior poupança média por pessoa em S1 e S2. Todos os IC de 95% das diferenças entre cada alternativa e 20 s incluem zero. Aumentar a antecedência de 20 para 30 s sobe o número médio de prioridades de 186,5 para 192,9 em S1 e de 127,6 para 130,1 em S2, sem ganho médio de tempo por pessoa.

Em S2 a 15 s, o SUMO reposicionou um veículo em cada uma das sementes 5 e 6. A poupança média face a S0 foi 4,81 s, com mediana de 5,57 s. Ao excluir os dois pares afetados, a média passa a 6,16 s. A desvantagem face a S2 a 20 s passa de 2,44 para 0,46 s. A análise principal mantém as dez sementes.
