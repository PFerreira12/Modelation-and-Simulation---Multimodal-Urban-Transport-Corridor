# Limiar de atraso da prioridade condicional

Em procura elevada, S2 admite um pedido quando o atraso excede estritamente o limiar e as filas transversais respeitam o limite. Com 0 s, um autocarro pontual continua excluído. Desligar o atraso inicial permite que o autocarro acumule atraso durante a viagem. O horário de referência é sintético.

## Reprodução

Na raiz do projeto, com o ambiente ativo e a [referência](baseline.md) disponível, executar o primeiro comando apenas para gerar novos dados numa pasta vazia. O segundo permite repetir a análise.

```bash
python -m experiments.run_delay --jobs 4
python -m analysis.delay
```

As 80 simulações em `results/raw/delay/` cruzam quatro limiares (0, 15, 60 e 120 s), duas hipóteses de atraso inicial e dez sementes. Mantêm-se o intervalo mínimo de 90 s, os 900 s de aquecimento e o fim aos 4500 s. A análise recupera 40 simulações da referência, incluindo S0, S1 e S2 a 30 s com e sem atraso inicial. S0 e S1 ignoram o atraso nas decisões. Para cada semente, comparam-se as configurações resolvidas e os ficheiros de entrada, admitindo apenas as alterações previstas.

## Interpretação dos ficheiros em `results/processed/delay/`

- `runs.csv` contém 120 observações. Em S0 e S1, o limiar de 30 s consta da configuração mas não se aplica.
- `comparison.csv` apresenta S2 face a S0 (`fixed`), S1 (`bus_priority`), S2 a 30 s (`S2_30`), S2 sem atraso inicial ao mesmo limiar (`S2_without_initial`) e, para 0 s, S2 a 15 s (`S2_15`).
- `saved_` representa a média da referência menos S2 em segundos. `lower_` e `upper_` são limites de IC individuais de 95% de Student (dez pares, sem ajuste para comparações múltiplas). `median_saved_` apresenta a mediana das diferenças. `saved_without_teleports_` exclui o par completo se uma das simulações teve reposicionamentos.
- `delay.pdf` e `delay.png` mostram as poupanças [por pessoa](passengers.md) e as prioridades por simulação, incluindo o aquecimento na contagem de intervenções.

## Resultados

Com atraso inicial, a maior poupança média por pessoa face a S0 ocorreu aos 15 s (7,99 s). A vantagem face a 30 s foi de 0,74 s, com IC de −0,19 a 1,68 s. Sem atraso inicial, 0 s superou 30 s em 2,85 s (IC de 1,51 a 4,20 s). S1 manteve a vantagem média em todas as comparações diretas.

O SUMO reposicionou um veículo aos 15 s sem atraso inicial (semente 3) e dois aos 120 s com atraso inicial (semente 8). Excluir os pares afetados aumenta a poupança estimada face a S0 de 2,29 para 3,03 s e de 0,84 para 2,02 s, respetivamente. A análise principal mantém as dez sementes.
