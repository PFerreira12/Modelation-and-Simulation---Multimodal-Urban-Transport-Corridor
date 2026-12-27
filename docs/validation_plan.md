# Validação independente das combinações

Desenho definido antes da execução. Usar procura de hora de ponta a 0,40, as sementes 31 a 60 em todas as alternativas, deteção a 20 s e extensão máxima de 10 s. Os parâmetros de ocupação, atraso inicial e filas são os originais. Cada cenário tem 900 s de aquecimento e 3600 s de observação.

| Código | Regra | Intervalo mínimo (s) | Limiar de atraso (s) |
|---|---|---:|---:|
| S0 | Plano fixo | — | — |
| S1 | Incondicional | 90 | — |
| S1_0 | Incondicional | 0 | — |
| S2 | Condicional | 90 | 30 |
| S2_45_30 | Condicional | 45 | 30 |
| S2_90_15 | Condicional | 90 | 15 |
| S2_45_15 | Condicional | 45 | 15 |

O indicador principal é o tempo médio por pessoa. Comparar as seis configurações com S0, as quatro alterações com a respetiva política original e as oito combinações entre S1 e S2. Usar diferenças por semente com intervalos de confiança de 95% e correção de Bonferroni para os 18 contrastes principais. Conservar todas as sementes e verificar separadamente os pares sem reposicionamentos.

Para cada alternativa apresentar também a fila média na via mais carregada de cada acesso lateral por minuto e o número de ativações durante a hora. O objetivo é minimizar os três indicadores. Identificar os compromissos sem converter segundos, veículos e intervenções numa pontuação arbitrária. A configuração com menor tempo médio só será recomendada como melhoria global se reduzir o tempo com o intervalo ajustado a excluir zero e não piorar as duas outras médias face à original. Verificar ainda os efeitos distributivos por linha e rua antes de propor alterações.
