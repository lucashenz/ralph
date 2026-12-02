# Resultado dos testes

Foram executados os 31 casos da jornada J1, **Entrega e devolução de notebook com licenças de software**, definidos na Parte 3 do trabalho. A execução usou `scripts/run_tests_docker.sh` com Python 3.10, PostgreSQL 17 e Redis 7. A referência foi o commit `64404735f` da branch `ng`. A versão avaliada foi o commit `4208c7f73` da branch `test/licence-journey`, com os ajustes das expectativas de teste.

| Execução | Total informado pelo runner | Aprovados | Ignorados | Falhas | Erros | Tempo do runner |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Suíte original, banco recriado](suite_original.log) | 1.695 | 1.687 | 8 | 0 | 0 | 887,222 s |
| [Suíte com os 31 casos novos, banco recriado](suite_com_novos_testes.log) | 1.726 | 1.717 | 8 | 1 | 0 | 818,105 s |
| [Novos casos, execução inicial](testes_novos_primeira_execucao.log) | 31 | 25 | 0 | 6 | 0 | 11,781 s |
| [Novos casos, após ajustes](testes_novos.log) | 31 | 30 | 0 | 1 | 0 | 8,442 s |

Na reexecução dos casos novos, passaram os 11 unitários e os 6 de sistema. Entre os 14 testes de integração, 13 passaram e o I10 falhou. A suíte completa reproduziu apenas essa falha e manteve o total de oito casos ignorados da suíte original. Entre os comportamentos verificados estão o cálculo do saldo com atribuições a usuários e ativos, a ausência de duplicação na reentrega, a devolução e a devolução seguida de troca de licença.

O I10 revelou o **defeito D2**. A ação `assign_licence` persistiu um vínculo entre um ativo de escritório e uma licença de outra região. A RN4, exercitada pelos testes originais no modelo, na API e no admin, prevê a rejeição desse vínculo. O defeito é reproduzido no nível de integração, com banco real. O [registro de defeitos](defeitos.md) detalha os resultados esperado e obtido e os logs que os sustentam.

As outras cinco falhas iniciais vieram de expectativas que pressupunham requisitos ainda sem confirmação. Os casos I04, I09, S04 e S06 mostraram que o modelo, a ação de entrega, a API e o admin permitem atribuições acima da quantidade comprada (D1). O caso I05 mostrou que o modelo aceita e grava a quantidade zero (D3). Os cinco testes passaram a verificar o comportamento observado. As alterações foram feitas nos testes, com as regras de negócio do Ralph preservadas.

Em uma execução intermediária da suíte expandida com o banco reutilizado, o runner apontou 4 falhas, 21 erros e 8 casos ignorados. Três falhas foram de subcasos de exportação de marcas. Os erros incluíram ausência de dados de referência de operações e de tipos de marca. Após a recriação do banco de testes, o I10 foi a única falha que se repetiu. [Execução intermediária](suite_com_novos_testes_banco_reutilizado.log#L1257)

Para reproduzir as suítes completas, execute `scripts/run_tests_docker.sh` sem argumentos no checkout de cada versão. Para executar somente a jornada:

```bash
scripts/run_tests_docker.sh \
  ralph.licences.tests.test_licence_journey_unit \
  ralph.licences.tests.test_licence_journey_integration \
  ralph.licences.tests.test_licence_journey_system
```

O script preserva o banco de testes do Django com `--keepdb`. Para a comparação, foi removido somente `test_ralph_ng` do PostgreSQL de testes antes de iniciar cada suíte completa. No Windows, foi usado o Git Bash com `MSYS_NO_PATHCONV=1` para preservar os caminhos Linux passados ao Docker.

## Referências do trabalho

- **Trabalho 3 de Verificação e Validação de Software**, pp. 1–2. Enunciado da disciplina e estrutura do relatório.
- **Jornada e casos de teste (Ralph)**, pp. 2–7. Jornada J1, regras RN1 a RN7, matriz U01–U11, I01–I14 e S01–S06, e hipóteses D1 a D3.
