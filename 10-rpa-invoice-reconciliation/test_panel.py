import csv
import io
import unittest
from html.parser import HTMLParser
from threading import Thread
from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import HTTPError
from wsgiref.simple_server import make_server
from panel import application, compare, INVOICE_DEMO, ORDER_DEMO, render


class ReconciliationTest(unittest.TestCase):
    def test_demo(self):
        self.assertEqual([x[-1] for x in compare(INVOICE_DEMO, ORDER_DEMO)],
                         ["exact", "variance", "no_order", "no_invoice"])

    def test_tolerance_boundaries(self):
        head = "invoice_id,po_number,amount_brl\n"
        for price, expected in [("102.00", "within_tolerance"), ("98.00", "within_tolerance"),
                                ("102.01", "variance"), ("97.99", "variance")]:
            self.assertEqual(compare(head + f"N,PO-101,{price}\n", ORDER_DEMO)[0][-1], expected)

    def test_multiple_invoices_never_marked_matched(self):
        rows = compare(INVOICE_DEMO + "NF-8,PO-101,100.00\n", ORDER_DEMO)
        self.assertEqual([r[-1] for r in rows if r[1] == "PO-101"], ["ambiguous"] * 2)

    def test_duplicate_and_invalid_fields(self):
        for bad, message in [("NF-1,PO-101,1\n", "duplicado"), ("=1,PO-101,1\n", "inválidos"),
                             ("NF-5,PO-101,NaN\n", "valor positivo"), ("NF-6,PO-101,0\n", "valor positivo")]:
            with self.assertRaisesRegex(ValueError, message):
                compare(INVOICE_DEMO + bad, ORDER_DEMO)
        with self.assertRaisesRegex(ValueError, "duplicado"):
            compare(INVOICE_DEMO, ORDER_DEMO + "PO-101,100\n")

    def test_semicolon_csv_reports_format_without_converting_amounts(self):
        cases = [
            ("\ufeffinvoice_id;po_number;amount_brl\r\nNF-1;PO-101;125,50\r\n", ORDER_DEMO, "Notas"),
            (INVOICE_DEMO, "po_number;po_amount_brl\nPO-101;125,50\n", "Pedidos"),
        ]
        for invoices, orders, side in cases:
            with self.subTest(side=side):
                with self.assertRaisesRegex(ValueError, rf"^{side}: .*ponto e vírgula.*125\.50"):
                    compare(invoices, orders)

    def test_bom_and_empty_valid_file(self):
        self.assertEqual(len(compare("\ufeffinvoice_id,po_number,amount_brl\r\n", ORDER_DEMO)), 3)

    def test_csv_format_hints_are_linked_to_inputs(self):
        class Fields(HTMLParser):
            def __init__(self):
                super().__init__()
                self.elements = {}

            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if "id" in attrs:
                    self.elements[attrs["id"]] = (tag, attrs)

        html = render(INVOICE_DEMO, ORDER_DEMO)
        parser = Fields()
        parser.feed(html)
        for field, header in (
            ("invoices", "invoice_id,po_number,amount_brl"),
            ("orders", "po_number,po_amount_brl"),
        ):
            with self.subTest(field=field):
                tag, attrs = parser.elements[field]
                self.assertEqual(tag, "textarea")
                hint = attrs["aria-describedby"]
                self.assertEqual(parser.elements[hint][0], "p")
                self.assertIn(f'id="{hint}" class="format">Cabeçalho: <code>{header}</code>', html)
        self.assertIn("125.50", html)
        self.assertIn("250 KB", html)

    def test_http_home_compare_export_and_invalid(self):
        with make_server("127.0.0.1", 0, application) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            url = f"http://127.0.0.1:{server.server_port}/"
            def post(action, invoices=INVOICE_DEMO, review=False):
                fields = dict(invoices=invoices, orders=ORDER_DEMO, action=action)
                if review:
                    fields["scope"] = "review"
                return urlopen(url, urlencode(fields).encode(), timeout=5)
            try:
                with urlopen(url, timeout=5) as response:
                    self.assertIn("Comparar CSVs", response.read().decode())
                with post("compare") as response:
                    html = response.read().decode()
                    self.assertIn("Valor divergente", html)
                    self.assertIn("Exportar CSV", html)
                with post("export") as response:
                    self.assertIn("attachment", response.headers["Content-Disposition"])
                    rows = list(csv.DictReader(io.StringIO(response.read().decode())))
                    self.assertEqual(len(rows), 4)
                    self.assertEqual(rows[1]["difference_brl"], "10.00")
                invoices = INVOICE_DEMO + "NF-4,PO-104,80.80\n"
                with post("compare", invoices, review=True) as response:
                    html = response.read().decode()
                    self.assertIn('value="review" checked', html)
                    self.assertIn("Mostrando 2 registros para revisão", html)
                    self.assertIn("<td>NF-2</td>", html)
                    self.assertNotIn("<td>NF-1</td>", html)
                    self.assertNotIn("<td>NF-4</td>", html)
                with post("export", invoices, review=True) as response:
                    rows = list(csv.DictReader(io.StringIO(response.read().decode())))
                    self.assertEqual([r["invoice_id"] for r in rows], ["NF-2", "NF-3"])
                with post("compare", "invoice_id,po_number,amount_brl\nNF-1,PO-101,100.00\nNF-2,PO-102,202.00\nNF-4,PO-104,80.00\n", review=True) as response:
                    self.assertIn("Nenhum registro para revisar.", response.read().decode())
                with post("export", INVOICE_DEMO + "NF-8,PO-101,100.00\n", review=True) as response:
                    rows = list(csv.DictReader(io.StringIO(response.read().decode())))
                    self.assertEqual([row["status"] for row in rows],
                                     ["ambiguous", "variance", "no_order", "ambiguous", "no_invoice"])
                with self.assertRaises(HTTPError) as failure:
                    post("compare", "<script>bad()</script>")
                with failure.exception as response:
                    self.assertEqual(response.code, 400)
                    html = response.read().decode()
                    self.assertIn("cabeçalho esperado", html)
                    self.assertIn("&lt;script&gt;bad()", html)
                    self.assertNotIn("<script>bad()", html)
                    self.assertIn('href="/">Restaurar exemplo</a>', html)
                with urlopen(url, timeout=5) as response:
                    html = response.read().decode()
                    self.assertIn("NF-1,PO-101,100.00", html)
                    self.assertNotIn('value="review" checked', html)
            finally:
                server.shutdown()
                thread.join(5)


if __name__ == "__main__":
    unittest.main()
