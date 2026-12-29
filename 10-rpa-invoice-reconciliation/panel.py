"""Local, synthetic-data-only B1+F1 demonstration."""
import csv
import io
import re
from decimal import Decimal
from html import escape
from urllib.parse import parse_qs
from wsgiref.simple_server import make_server
from reconcile import TOLERANCE

MAX_BODY = 1_500_000
MAX_ROWS = 5_000
ORDER_HEADER = ("po_number", "po_amount_brl")
INVOICE_HEADER = ("invoice_id", "po_number", "amount_brl")
ORDER_DEMO = "po_number,po_amount_brl\nPO-101,100.00\nPO-102,200.00\nPO-104,80.00\n"
INVOICE_DEMO = "invoice_id,po_number,amount_brl\nNF-1,PO-101,100.00\nNF-2,PO-102,210.00\nNF-3,PO-103,35.00\n"
LABELS = dict(exact="Valor igual", within_tolerance="Dentro da tolerância", variance="Valor divergente",
              no_order="Pedido não encontrado", no_invoice="Pedido sem nota", ambiguous="Mais de uma nota para o pedido")


def read_csv(source, columns, side):
    stream = io.StringIO(source.lstrip("\ufeff"), newline="")
    first_line = stream.readline().rstrip("\r\n")
    stream.seek(0)
    if first_line == ";".join(columns):
        raise ValueError(f"{side}: o arquivo usa ponto e vírgula. Exporte o CSV com "
                         "colunas separadas por vírgula e valores com ponto decimal (ex.: 125.50).")
    reader = csv.reader(stream, strict=True)
    records, seen = [], set()
    try:
        if tuple(next(reader, [])) != columns:
            raise ValueError(f"{side}: cabeçalho esperado: {', '.join(columns)}.")
        for row in reader:
            if not row:
                continue
            if len(records) == MAX_ROWS:
                raise ValueError(f"{side}: limite de {MAX_ROWS} registros.")
            row = [part.strip() for part in row]
            if len(row) != len(columns) or any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,39}", value) for value in row[:-1]):
                raise ValueError(f"{side}, linha {reader.line_num}: identificador ou colunas inválidos.")
            if not re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,2})?", row[-1]) or Decimal(row[-1]) <= 0:
                raise ValueError(f"{side}, linha {reader.line_num}: informe valor positivo, com ponto decimal.")
            if row[0] in seen:
                raise ValueError(f"{side}, linha {reader.line_num}: identificador duplicado.")
            seen.add(row[0])
            records.append((*row[:-1], Decimal(row[-1])))
    except csv.Error as error:
        raise ValueError(f"{side}, linha {reader.line_num}: CSV inválido.") from error
    return records


def compare(invoices, orders):
    invoice_rows = read_csv(invoices, INVOICE_HEADER, "Notas")
    order_total = dict(read_csv(orders, ORDER_HEADER, "Pedidos"))
    by_order = {}
    for invoice, order, amount in invoice_rows:
        by_order.setdefault(order, []).append((invoice, amount))
    result = []
    for invoice, order, amount in invoice_rows:
        expected = order_total.get(order)
        delta = amount - expected if expected is not None else None
        if expected is None:
            status = "no_order"
        elif len(by_order[order]) > 1:
            status = "ambiguous"
        elif delta == 0:
            status = "exact"
        elif abs(delta) <= expected * TOLERANCE:
            status = "within_tolerance"
        else:
            status = "variance"
        result.append((invoice, order, amount, expected, delta, status))
    result.extend(("", order, None, amount, None, "no_invoice")
                  for order, amount in order_total.items() if order not in by_order)
    return result


def display(value):
    return "—" if value is None or value == "" else (
        f"{value:.2f}".replace(".", ",") if isinstance(value, Decimal) else escape(value))


def render(invoices, orders, results=None, error=None, review_only=False):
    summary, table = "", ""
    if results is not None:
        exact = sum(r[-1] == "exact" for r in results)
        within = sum(r[-1] == "within_tolerance" for r in results)
        summary = f'<p role="status"><strong>{len(results)}</strong> registros · {exact} iguais · {within} na tolerância · {len(results)-exact-within} para revisar</p>'
        visible = review_rows(results) if review_only else results
        if review_only:
            summary += f'<p>Mostrando {len(visible)} registros para revisão.</p>'
        rows = "".join("<tr>" + "".join(f"<td>{display(v)}</td>" for v in (*r[:-1], LABELS[r[-1]])) + "</tr>" for r in visible)
        table = f"""<div class="table"><table><caption>Resultado da comparação (R$)</caption><thead><tr>
        <th scope="col">Nota</th><th scope="col">Pedido</th><th scope="col">Nota R$</th><th scope="col">Pedido R$</th>
        <th scope="col">Diferença</th><th scope="col">Status</th></tr></thead><tbody>{rows}</tbody></table></div>""" if rows else ("<p>Nenhum registro para revisar.</p>" if review_only else "<p>Nenhum registro para comparar.</p>")
    alert = f'<p role="alert" class="alert">{escape(error)}</p>' if error else ""
    export = '<button id="export-csv" name="action" value="export">Exportar CSV</button>' if results is not None else ""
    checked = " checked" if review_only else ""
    comparison = f'<div id="comparison-result">{summary}{table}</div>' if results is not None else ""
    return f"""<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Painel de conciliação · Demo</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#eff3f7;color:#172b42;font:16px/1.5 system-ui,sans-serif}}main{{max-width:1050px;margin:auto;padding:clamp(16px,4vw,48px)}}h1{{line-height:1.08;margin:.2em 0}}header p{{color:#3c536b}}form,.table{{background:white;border:1px solid #cbd9e5;border-radius:14px;padding:18px}}.inputs{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr));gap:16px}}label{{display:block;font-weight:650;margin:.45rem 0}}textarea{{width:100%;min-height:115px;border:1px solid #8096ab;border-radius:8px;padding:10px;font:14px/1.45 monospace}}input{{max-width:100%}}button{{background:#194065;color:white;border:0;padding:10px 16px;border-radius:8px;font:inherit;font-weight:650;margin:.4rem .3rem 0 0}}.reset{{display:inline-block;padding:10px;color:#194065;font-weight:650}}:focus-visible{{outline:3px solid #0c76c6;outline-offset:3px}}.alert{{color:#8b2220}}.table{{margin:16px 0;overflow:auto}}table{{width:100%;border-collapse:collapse;text-align:left}}caption{{font-weight:700;text-align:left}}th,td{{padding:.5em;border-bottom:1px solid #dbe4ee;white-space:nowrap}}.format{{margin:.15rem 0 .65rem;color:#3c536b;font-size:.875rem;overflow-wrap:anywhere}}.tag{{font-weight:700;color:#194065}}
</style><main><header><span class="tag">CONTAS A PAGAR / DEMONSTRAÇÃO</span><h1>Painel de conciliação</h1>
<p>Compare notas com pedidos. Veja o que bate, o que diverge e o que precisa de revisão. Use apenas dados fictícios.</p></header>
<form method="post"><div class="inputs">
<div><label for="invoices">CSV de notas</label><textarea id="invoices" name="invoices" aria-describedby="notes-format">{escape(invoices)}</textarea><p id="notes-format" class="format">Cabeçalho: <code>{",".join(INVOICE_HEADER)}</code></p><label for="fi">Abrir arquivo de notas</label><input id="fi" type="file" accept=".csv,text/csv"></div>
<div><label for="orders">CSV de pedidos</label><textarea id="orders" name="orders" aria-describedby="orders-format">{escape(orders)}</textarea><p id="orders-format" class="format">Cabeçalho: <code>{",".join(ORDER_HEADER)}</code></p><label for="fo">Abrir arquivo de pedidos</label><input id="fo" type="file" accept=".csv,text/csv"></div>
</div><p id="file-info" role="status">Cole o conteúdo ou abra um CSV em UTF-8. Separe as colunas por vírgula e use ponto no valor (ex.: 125.50). Limite de 250 KB por arquivo.</p>
<label><input id="review-scope" type="checkbox" name="scope" value="review"{checked}> Só mostrar e exportar o que precisa de revisão</label>
<button name="action" value="compare">Comparar CSVs</button>{export}<a class="reset" href="/">Restaurar exemplo</a></form>{alert}<p id="stale-result" role="status" hidden>Dados alterados. Compare novamente antes de exportar.</p>{comparison}</main>
<script>
function invalidateComparison() {{
  const result=document.getElementById('comparison-result');
  if(!result || result.hidden) return;
  result.hidden=true;
  document.getElementById('export-csv').hidden=true;
  document.getElementById('stale-result').hidden=false;
}}
document.getElementById('review-scope').addEventListener('change',invalidateComparison);
for (const [fileId, field] of [['fi','invoices'],['fo','orders']]) {{
  const input=document.getElementById(fileId), area=document.getElementById(field), info=document.getElementById('file-info');
  let readVersion=0;
  input.addEventListener('change', async () => {{
    const version=++readVersion, f=input.files[0];
    if(!f) {{ area.setCustomValidity(''); return; }}
    invalidateComparison();
    const isCurrent=()=>version===readVersion && input.files[0]===f;
    area.value=''; area.setCustomValidity('Carregando arquivo.');
    if(f.size>250000) {{ area.setCustomValidity('Arquivo acima de 250 KB.'); info.textContent='Arquivo acima de 250 KB.'; return; }}
    try {{ const s=await f.text(); if(!isCurrent()) return; area.value=s; area.setCustomValidity(''); info.textContent='Arquivo carregado.'; }}
    catch {{ if(!isCurrent()) return; area.setCustomValidity('Não foi possível ler o arquivo.'); info.textContent='Não foi possível ler o arquivo.'; }}
  }});
  area.addEventListener('input', () => {{ ++readVersion; area.setCustomValidity(''); invalidateComparison(); }});
}}
</script></html>"""


def review_rows(results):
    return [row for row in results if row[-1] not in ("exact", "within_tolerance")]


def application(environ, start_response):
    method = environ.get("REQUEST_METHOD")
    status, kind, extra = "200 OK", "text/html; charset=utf-8", []
    if environ.get("PATH_INFO") != "/":
        status, page = "404 Not Found", "Página não encontrada."
    elif method == "GET":
        page = render(INVOICE_DEMO, ORDER_DEMO)
    elif method == "POST":
        invoices, orders = "", ""
        review_only = False
        try:
            size = int(environ.get("CONTENT_LENGTH") or "0")
            if not 0 < size <= MAX_BODY:
                raise ValueError("Envio vazio ou acima do limite de tamanho.")
            body = environ["wsgi.input"].read(size).decode("ascii")
            fields = parse_qs(body, keep_blank_values=True, max_num_fields=4, errors="strict")
            for key in ("invoices", "orders", "action"):
                if len(fields.get(key, [])) != 1:
                    raise ValueError("Campos de envio inválidos.")
            invoices, orders = fields["invoices"][0], fields["orders"][0]
            if max(len(invoices.encode()), len(orders.encode())) > 250_000:
                raise ValueError("Cada CSV deve ter até 250 KB.")
            scope = fields.get("scope", [])
            if scope not in ([], ["review"]):
                raise ValueError("Filtro de revisão inválido.")
            review_only = scope == ["review"]
            result = compare(invoices, orders)
            if fields["action"] == ["export"]:
                output = io.StringIO()
                writer = csv.writer(output)
                writer.writerow(["invoice_id", "po_number", "amount_brl", "po_amount_brl", "difference_brl", "status"])
                writer.writerows(review_rows(result) if review_only else result)
                page, kind = output.getvalue(), "text/csv; charset=utf-8"
                extra = [("Content-Disposition", 'attachment; filename="conciliacao.csv"')]
            else:
                page = render(invoices, orders, result, review_only=review_only)
        except ValueError as error:
            status, page = "400 Bad Request", render(invoices[:250000], orders[:250000], error=str(error), review_only=review_only)
    else:
        status, page = "405 Method Not Allowed", "Método não aceito."
        extra = [("Allow", "GET, POST")]
    content = page.encode("utf-8")
    start_response(status, [("Content-Type", kind), ("Content-Length", str(len(content))),
                            ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"), *extra])
    return [content]


if __name__ == "__main__":
    with make_server("127.0.0.1", 8010, application) as server:
        print("Painel local: http://127.0.0.1:8010/", flush=True)
        server.serve_forever()
