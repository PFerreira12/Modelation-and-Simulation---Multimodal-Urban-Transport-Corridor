# Prioridade semafórica na Avenida da Boavista

[Relatório em PDF](docs/entrega/boavista.pdf) · [Resultados e documentação em ZIP](docs/entrega/boavista.zip)

Projeto de Modelação e Simulação da FEUP. Comparamos três políticas num corredor de cerca de 3 km no Porto. O [relatório de experiências](docs/relatorio.md) apresenta os resultados, as hipóteses e os comandos de reprodução. A [revisão do guia do André](docs/guide_review.md) liga cada experiência à respetiva análise.

| Política | Nome na linha de comandos | Decisão |
|---|---|---|
| S0 | `fixed` | Manter o plano fixo. |
| S1 | `bus_priority` | Pedir prioridade quando se aproxima um autocarro elegível. |
| S2 | `conditional` | Exigir também atraso superior a 30 s e filas curtas nos acessos que teriam de esperar. |

O SUMO simula o trânsito. A cada 0,5 s os agentes Mesa recebem o estado da rede através de TraCI ou libsumo. Os controladores dos 13 grupos semafóricos podem prolongar ou antecipar o verde, respeitando as restrições de segurança. A [especificação ODD](docs/ODD.md) descreve os agentes e a [configuração](config/scenarios.yaml) documenta as hipóteses. As cargas e os horários dos autocarros são simulados. A rede não inclui o MetroBus.

## Executar

Na raiz do repositório, com Python 3.11 em Linux, criar um ambiente e correr a demonstração.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python build_and_run.py
```

O ambiente inclui SUMO 1.28.0 e Mesa 3.3.1. Existe também a opção de [instalação com Conda](docs/how_to_build_and_run.md).

```bash
python -m src.simulation.run --policy conditional --demand peak --seed 1
python -m pytest -q tests
```

## Navegar

- [Guia original para o Pedro](docs/GUIDE_FOR_PEDRO.md) e [execução de experiências](docs/running_experiments.md)
- [Esquema dos dados](docs/output_schema.md) e [tempo por pessoa](docs/passengers.md)
- [Plano da validação independente](docs/validation_plan.md) e [relatório](docs/relatorio.md)
- [English overview](README_EN.md)

Os lotes gravam os resultados em `results/raw/`. As análises produzem tabelas e figuras em `results/processed/`. A pasta `docs/entrega/` guarda uma cópia do PDF e do ZIP das 1370 simulações. Os ficheiros gerados em `results/` ficam fora do Git. Cada lote exige uma pasta de destino nova ou vazia para preservar o trabalho anterior.
