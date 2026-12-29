# RPA Invoice Reconciliation — UiPath + Python study case

> **Nature:** independent study project inspired by a typical consulting
> accounts-payable process. All data is fictional and the project was built
> with AI assistance. It is **not client work and not professional RPA
> experience**.

## Try the local review panel

Start with the [30-second sample walkthrough](PANEL.md), no installation
needed to read it. To try the interactive version, run `python panel.py`
from this case folder and open <http://127.0.0.1:8010/>. Compare the
preloaded fictional invoices and purchase orders, then filter and export
only the rows that need review. This separate Python demo does not require
UiPath or post payments. It is not hosted on the public showcase.

## Problem

Accounts-payable teams receive supplier invoice exports and must check each
invoice before posting it. Doing that by hand is slow and error-prone; posting
a doubtful invoice automatically is worse. This robot validates every invoice
and splits the result into two queues:

- **Approved** — passed the sample validation rules; not an authorization to post.
- **Exceptions** — sent to a human with the exact reason(s) it failed.

Nothing doubtful is posted on its own.

## Validation rules

| Rule | Exception reason |
| --- | --- |
| Invoice ID already seen | `duplicate_invoice_id` |
| Amount differs from purchase order by more than 2% | `amount_variance_over_2pct` |
| Tax ID (CNPJ) not 14 digits | `invalid_tax_id_format` |
| Due date before issue date | `due_date_before_issue_date` |
| Amount ≤ 0 | `non_positive_amount` |
| Missing supplier name | `missing_supplier_name` |
| Status outside the expected set | `unknown_status` |

## Sample result

`Data/invoices.csv` contains 12 fictional invoices. Running the validation
produces **4 approved** and **8 exceptions** (3 amount variances, 1 duplicate,
1 invalid tax ID, 1 due date before issue, 1 negative amount, 1 missing
supplier, 1 unknown status), written to `Output/approved.csv`,
`Output/exceptions.csv` and `Output/summary.json`.

## UiPath flow (`Main.xaml`)

Log start → Read CSV (`Data/invoices.csv`) → Invoke Code with the validation
rules (VB.NET) → Write CSV for approved and exceptions → write summary →
Log finish. `project.json` declares the UiPath CSV and System activity
packages.

**Limit:** UiPath Studio/Robot runs on Windows. The XAML in this repository
is well-formed XML and mirrors the Python logic, but it was **not executed in
UiPath** in the environment where this case was built (Linux); opening it in
UiPath Studio may require restoring/adjusting activity packages. The logic is
proven by the Python equivalent below, which implements the same rules.

## Run and test (Python equivalent)

```bash
cd 10-rpa-invoice-reconciliation
python3 reconcile.py        # regenerates Output/ from Data/invoices.csv
python3 -m pytest tests/    # 3 tests: valid row, duplicate/variance, end-to-end sample
```

Expected summary: `total=12, approved=4, exceptions=8`.

## Where AI would fit

In a production version, AI/OCR would read invoice PDFs before this step and
extract structured fields; the validation itself stays deterministic and
auditable, with exceptions routed to human review.
