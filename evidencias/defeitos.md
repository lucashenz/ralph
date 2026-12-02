# Defeitos observados na jornada de licenças

## D2. A ação de entrega aceita licença de uma região diferente

| Campo | Registro |
| --- | --- |
| Caso de teste | I10, `LicenceJourneyIntegrationTests.test_i10_region_mismatch_transition` |
| Regra | RN4. Um ativo de escritório só pode receber licença da mesma região. A validação consta em `BaseObjectLicence.clean()` e é exercitada pelos testes originais do modelo, da API e da interface administrativa. |
| Cenário | Criar um ativo de escritório na região A e uma licença na região B. Confirmar que as regiões são diferentes e chamar `BackOfficeAsset.assign_licence` para esse par. |
| Resultado esperado | A ação rejeita a atribuição. O par licença–ativo não é gravado e o saldo permanece inalterado. |
| Resultado obtido | A consulta pela associação persistida retornou `True`, contrariando a asserção de que o vínculo deveria estar ausente. |
| Evidência | [Execução inicial](testes_novos_primeira_execucao.log#L76), [reexecução dos 31 casos](testes_novos.log#L11) e [suíte expandida com banco recriado](suite_com_novos_testes.log#L429). O runner registrou `AssertionError: True is not false`. |

A implementação de [`BackOfficeAsset.assign_licence`](../src/ralph/back_office/models.py#L345) grava a associação com `get_or_create` sem chamar [`BaseObjectLicence.clean()`](../src/ralph/licences/models.py#L326), onde a região é validada. O I10 exercita diretamente essa ação com banco real. Os testes originais do [modelo](../src/ralph/licences/tests/tests_models.py#L22), da [API](../src/ralph/licences/tests/test_api.py#L69) e do [admin](../src/ralph/licences/tests/test_functional.py#L76) exercitam a rejeição pela regra RN4.

```bash
scripts/run_tests_docker.sh \
  ralph.licences.tests.test_licence_journey_integration.LicenceJourneyIntegrationTests.test_i10_region_mismatch_transition
```

## Hipóteses de requisitos D1 e D3

| Hipótese | Caso | Resultado esperado se a hipótese virar requisito | Resultado observado | Evidência |
| --- | --- | --- | --- | --- |
| D1, limite `number_bought` | I04 | Em uma licença com 3 de 3 unidades em uso, `full_clean()` rejeita mais uma unidade. | `full_clean()` aceitou a atribuição. Na reexecução, a gravação deixou `used = 4` e `free = −1`. | [Falha inicial](testes_novos_primeira_execucao.log#L45) |
| D1, limite `number_bought` | I09 | A ação de entrega rejeita a licença cheia e mantém `used = 3` e `free = 0`. | A ação criou a atribuição e deixou `used = 4` e `free = −1`. | [Falha inicial](testes_novos_primeira_execucao.log#L61) |
| D1, limite `number_bought` | S04 | A API retorna HTTP 400 e mantém a licença cheia sem nova atribuição. | A API retornou HTTP 201. Na reexecução, a associação existia e o saldo ficou em `used = 4` e `free = −1`. | [Falha inicial](testes_novos_primeira_execucao.log#L84) |
| D1, limite `number_bought` | S06 | O admin grava 3 de 3 unidades e rejeita o pedido de 4 unidades em outra licença com o mesmo saldo inicial. | O admin gravou ambos os pedidos. Na reexecução, a segunda licença ficou com `used = 4` e `free = −1`. | [Falha inicial](testes_novos_primeira_execucao.log#L92) |
| D3, quantidade mínima 1 | I05 | `full_clean()` rejeita uma atribuição de quantidade zero. | `full_clean()` aceitou a quantidade zero. A reexecução também confirmou a gravação desse valor. | [Falha inicial](testes_novos_primeira_execucao.log#L53) |

Os cinco casos foram ajustados para documentar esses comportamentos na [reexecução dos 31 testes](testes_novos.log). A eventual adoção de D1 e D3 como requisitos pode mudar as expectativas desses casos.
