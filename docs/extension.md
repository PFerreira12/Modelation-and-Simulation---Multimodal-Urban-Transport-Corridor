# Extensão máxima do verde na Boavista

A experiência varia `safety.max_extension_s` em procura elevada. O [controlador](../src/model/agents/tls_controller.py) recusa a extensão se o tempo necessário para a passagem do autocarro ultrapassar o limite. O mesmo parâmetro limita o prolongamento do verde durante a recuperação da sincronização. Os resultados combinam os dois efeitos.

## Reprodução

Na raiz do projeto, com o ambiente ativo e as [simulações de referência](baseline.md) disponíveis, usar o primeiro comando apenas para gerar novos dados numa pasta vazia. O segundo permite repetir a análise.

```bash
python -m experiments.run_extension --jobs 4
python -m analysis.extension
```

As 60 simulações em `results/raw/extension/` cruzam S1 e S2, limites de 5, 15 e 20 s e sementes de 1 a 10. A análise recupera 30 simulações com o limite original de 10 s para S0, S1 e S2. S0 segue o plano fixo. Mantêm-se o intervalo mínimo de 90 s e o limiar de atraso de 30 s para S2.

## Resultados em `results/processed/extension/`

- `runs.csv` contém 90 observações. As prioridades incluem extensões concedidas a autocarros (`extensions`) e antecipações do verde (`early_greens`). Os prolongamentos para recuperar o ciclo são contabilizados separadamente (`recovery_extensions`). As colunas `extended_s` e `recovery_extended_s` somam as durações programadas em cada categoria durante os 4500 s.
- `comparison.csv` compara cada alternativa com S0, com a mesma política a 10 s e S1 com S2 ao mesmo limite. Inclui também a comparação entre 20 e 15 s. Valores positivos em `saved_` indicam poupança face à referência. Os limites `lower_` e `upper_` são IC individuais de 95% de Student sobre dez diferenças emparelhadas, sem ajuste para comparações múltiplas.
- `extension.pdf` e `extension.png` mostram as poupanças [por pessoa](passengers.md) para viagens concluídas com entrada a partir dos 900 s e as extensões concedidas aos autocarros.

Em S1, o limite de 10 s supera os de 5, 15 e 20 s em 4,45, 3,31 e 4,68 s por pessoa, respetivamente. Em S2, 10 s também dá a maior poupança média, mas apenas a comparação com 20 s exclui zero (vantagem de 1,94 s por pessoa, IC de 0,35 a 3,53 s). Os resultados apoiam a manutenção dos 10 s nas próximas experiências. Não permitem concluir que esse limite é ótimo para outros níveis de procura ou combinações de parâmetros.
