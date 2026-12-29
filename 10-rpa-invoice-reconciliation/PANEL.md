# B1+F1 · Painel de conciliação local

Demonstração independente, com dados fictícios e desenvolvimento assistido por IA. Não é um trabalho de cliente nem um sistema contábil de produção.

## O resultado em 30 segundos, sem instalar nada

Exemplo fictício: uma equipe de contas a pagar quer revisar somente o que não bate antes de encaminhar o fechamento.

| Pedido | Nota | Valor do pedido | Valor da nota | Resultado |
| --- | --- | ---: | ---: | --- |
| PO-101 | NF-1 | R$ 100,00 | R$ 100,00 | Valor igual |
| PO-102 | NF-2 | R$ 200,00 | R$ 210,00 | Divergência de **R$ 10,00** |
| PO-103 | NF-3 | — | R$ 35,00 | Pedido não encontrado |
| PO-104 | — | R$ 80,00 | — | Pedido sem nota |

1. **Comparar CSVs** reúne as duas listas: 4 resultados, 1 igual, 3 para revisar.
2. **Só mostrar e exportar o que precisa de revisão** seguido de **Comparar CSVs** tira o PO-101 da fila. O resumo continua mostrando o total da rodada.
3. **Exportar CSV** baixa `conciliacao.csv` com as 3 pendências. É uma lista de revisão, não uma aprovação de pagamento.

**Restaurar exemplo** volta aos dados fictícios iniciais e limpa a seleção do filtro.

## Rodar o painel localmente

A partir de `10-rpa-invoice-reconciliation/`, rode `python panel.py` (Python 3.10+, sem dependências) e abra http://127.0.0.1:8010/. A amostra preenchida tem um valor igual, um divergente, um pedido sem nota e uma nota sem pedido. Clique em **Comparar CSVs** e em **Exportar CSV** para baixar o resultado. Testes: `python -m unittest -v test_panel`.

- Notas: `invoice_id,po_number,amount_brl`. Pedidos: `po_number,po_amount_brl`. UTF-8, separado por vírgula, valores em reais com ponto decimal e até duas casas. Cada entrada: até 250 KB / 5.000 registros.
- Marque **Só mostrar e exportar o que precisa de revisão** antes de comparar. O filtro exclui registros iguais e dentro da tolerância; o resumo ainda dá os totais da comparação completa.
- Une pelo código do pedido e usa a tolerância de 2% do estudo original (`reconcile.py`), com aritmética decimal. Mais de uma nota para o mesmo pedido não é aprovada automaticamente: pode ser faturamento parcial e exige revisão.
- Esta fatia não tem login, banco, aprovação, integração, persistência ou deploy. Os arquivos são lidos na página e enviados ao processo local em memória; não use arquivos reais. Com JavaScript ativo, editar qualquer CSV, selecionar outro arquivo ou mudar o filtro oculta o resultado anterior e a opção de exportar até uma nova comparação. O fluxo UiPath/Python original permanece intacto.
