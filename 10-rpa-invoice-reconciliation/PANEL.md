# B1+F1 · Painel de conciliação local

Demonstração independente, com dados fictícios e desenvolvimento assistido por IA. Não é um trabalho de cliente nem um sistema contábil de produção.

A partir de `10-rpa-invoice-reconciliation/`, rode `python panel.py` (Python 3.10+, sem dependências) e abra http://127.0.0.1:8010/. A amostra preenchida tem um valor igual, um divergente, um pedido sem nota e uma nota sem pedido. Clique em **Comparar CSVs** e em **Exportar CSV** para baixar o resultado. Testes: `python -m unittest -v test_panel`.

- Notas: `invoice_id,po_number,amount_brl`. Pedidos: `po_number,po_amount_brl`. UTF-8, separado por vírgula, valores em reais com ponto decimal e até duas casas. Cada entrada: até 250 KB / 5.000 registros.
- Marque **Só mostrar e exportar o que precisa de revisão** antes de comparar ou baixar. O filtro exclui registros iguais e dentro da tolerância; o resumo ainda dá os totais da comparação completa.
- Une pelo código do pedido e usa a tolerância de 2% do estudo original (`reconcile.py`), com aritmética decimal. Mais de uma nota para o mesmo pedido não é aprovada automaticamente: pode ser faturamento parcial e exige revisão.
- Esta fatia não tem login, banco, aprovação, integração, persistência ou deploy. Os arquivos são lidos na página e enviados ao processo local em memória; não use arquivos reais. O CSV exportado reflete os campos no momento do clique. O fluxo UiPath/Python original permanece intacto.
