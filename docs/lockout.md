# Intervalo mínimo entre prioridades na Boavista

A experiência varia apenas `safety.lockout_s` em procura elevada. Com 0 s, o controlador pode voltar a intervir assim que as outras regras o permitirem. Continua a limitar cada grupo a uma prioridade ativa e a respeitar os tempos de segurança.

## Reprodução

Na raiz do projeto, com o ambiente ativo e as [simulações de referência](baseline.md) disponíveis, executar o primeiro comando apenas se for preciso gerar as 60 experiências. O segundo pode ser repetido sobre os resultados existentes.

```bash
python -m experiments.run_lockout --jobs 4
python -m analysis.lockout
```

O primeiro comando usa uma pasta vazia em `results/raw/lockout/`. Para outro destino, usar `--out` na simulação e `--trials` na análise. Por defeito, a análise escreve em `results/processed/lockout/`.

- `runs.csv` contém 60 experiências (S1 e S2, 0, 45 e 180 s, sementes 1 a 10) e 30 referências (S0, S1 e S2 a 90 s). S0 segue o plano fixo e ignora o intervalo.
- `comparison.csv` identifica cada comparação por política, intervalo, referência e intervalo de referência. Os campos `saved_` medem referência menos alternativa em segundos. `lower_` e `upper_` delimitam IC de 95% de Student sobre dez diferenças emparelhadas, sem ajuste para comparações múltiplas. `median_saved_` dá a mediana das diferenças. `saved_without_teleports_` exclui o par completo se qualquer membro tiver reposicionamentos.
- `lockout.pdf` e `lockout.png` mostram as poupanças [por pessoa](passengers.md) e a média de intervenções. Consideram-se viagens concluídas com partida a partir dos 900 s. As prioridades são contadas nos 4500 s de cada simulação.

## Leitura dos resultados

S1 a 0 s poupa em média 2,27 s por pessoa face a 90 s (IC de 95% de 0,53 a 4,01), com 330,2 intervenções em vez de 186,5. O tempo perdido por autocarro melhora 5,17 s. Para os automóveis a estimativa aponta para uma perda de 1,06 s, com intervalo de poupança de −2,73 a 0,62 s.

Em S2, passar de 45 para 0 s aumenta as intervenções de 154,9 para 190,9 e a poupança média por pessoa em 0,13 s (IC de −1,00 a 1,26). A 180 s, a semente 5 de S2 registou três reposicionamentos. A vantagem média de S1 sobre S2 nesse intervalo é 0,41 s por pessoa (IC de −2,02 a 2,83), com mediana de −0,95 s. Sem o par afetado, a média passa a −0,52 s. A ordenação a 180 s é incerta.

Os resultados aplicam-se à procura elevada e às hipóteses de ocupação do modelo. Mantém-se a referência de 90 s para isolar o efeito dos parâmetros nas experiências seguintes.
