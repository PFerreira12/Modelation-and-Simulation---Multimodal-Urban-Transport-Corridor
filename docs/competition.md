# Competição entre autocarros na Boavista

Quando dois autocarros precisam de fases incompatíveis, a [política S2](../src/model/policies/competition.py) compara cada candidato elegível com o rival mais bem classificado da outra fase. Em caso de empate, prevalece a chegada prevista mais próxima e depois o identificador do autocarro. O controlador pode ainda recusar ou dispensar a intervenção.

- `delay_only` dá preferência ao maior atraso.
- `delay_x_load` multiplica o atraso pela ocupação simulada do autocarro.
- `first_come` dá preferência à menor estimativa de tempo até ao semáforo. Um rival inelegível pode bloquear o pedido.
- `off` seleciona o primeiro elegível por ordem de chegada prevista e ignora os rivais. As restantes condições de S2 continuam ativas.

## Reprodução

Na raiz do projeto, no ambiente ativo e com a [referência](baseline.md) disponível, usar o primeiro comando apenas para gerar novos dados numa pasta vazia. O segundo analisa os resultados existentes. O terceiro repete as dez sementes de referência em pastas temporárias para comparar as escolhas em estados idênticos.

```bash
python -m experiments.run_competition --jobs 4
python -m analysis.competition
python -m analysis.competition_replay --jobs 4
```

As 30 novas simulações em `results/raw/competition/` combinam três alternativas e dez sementes em procura elevada. A análise recupera 30 referências (S0, S1 e S2 com maior atraso). Só a regra de competição varia entre as execuções de S2. Mantêm-se o limiar de atraso de 30 s, a deteção a 20 s, o intervalo de 90 s e a extensão máxima de 10 s.

## Ficheiros em `results/processed/competition/`

- `runs.csv` contém 60 observações. As prioridades são contadas nos 4500 s. A coluna `priorities_with_rival` fica vazia com a competição desligada porque a regra não regista rivais.
- `comparison.csv` compara cada regra com S0, S1 e S2 por maior atraso. Valores positivos em `saved_` indicam poupança face à referência. `lower_` e `upper_` são limites de IC individuais de 95% de Student sobre dez diferenças emparelhadas, sem ajuste para comparações múltiplas.
- `competition.pdf` e `competition.png` resumem o [tempo por pessoa](passengers.md) para viagens concluídas com entrada a partir dos 900 s.
- `encounters.csv` compara as três alternativas nas trajetórias da regra original. A repetição verifica que os ficheiros de decisões, viagens de autocarro e configuração coincidem com os originais. Cada encontro agrupa uma semente, um grupo semafórico e o mesmo conjunto de candidatos com fases incompatíveis e pelo menos um elegível. Uma mudança no conjunto inicia outra contagem. Os indicadores assinalam se em algum passo a alternativa selecionou outro autocarro (`different_bus`), bloqueou o pedido (`blocked`) ou passou a permitir um pedido (`unblocked`). Podem sobrepor-se. A seleção antecede a decisão do controlador.

## Resultados

Nos 653 encontros da referência, escolher pelo atraso ponderado alterou o autocarro selecionado em 82, a chegada prevista em 169 e desligar a competição em 172. Apenas 95 das 1276 ativações da referência registaram um rival no instante da intervenção. Os encontros incluem situações em que o verde existente já era suficiente.

Nas simulações independentes, ponderar o atraso pelos passageiros ganhou em média 0,046 s por pessoa face ao maior atraso (IC de −0,766 a 0,858). Nenhuma das três alternativas demonstrou uma vantagem clara face à referência. Mantém-se a regra de maior atraso, que dispensa estimativas de ocupação para decidir.

Nos 30 ficheiros `statistics.xml` das alternativas, o SUMO registou 113 travagens de emergência (37 com atraso ponderado, 41 com chegada prevista e 35 sem competição), zero colisões e zero paragens de emergência. A auditoria semafórica não detetou violações. Estes totais descritivos não permitem atribuir as travagens à regra de competição.
