import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reconcile import run, validate_rows  # noqa: E402

BASE = {
    "invoice_id": "NF-1", "supplier_name": "Fornecedor Ficticio",
    "supplier_tax_id": "11222333000181", "po_number": "PO-1",
    "issue_date": "2026-12-01", "due_date": "2026-12-20",
    "amount_brl": "100.00", "po_amount_brl": "100.00",
    "cost_center": "OPS", "status": "RECEIVED",
}


def test_valid_row_is_approved():
    approved, exceptions = validate_rows([BASE])
    assert len(approved) == 1 and exceptions == []


def test_duplicate_and_variance_are_exceptions():
    rows = [BASE, dict(BASE), dict(BASE, invoice_id="NF-2", amount_brl="120.00")]
    approved, exceptions = validate_rows(rows)
    assert len(approved) == 1
    reasons = [r["exception_reasons"] for r in exceptions]
    assert "duplicate_invoice_id" in reasons[0]
    assert "amount_variance_over_2pct" in reasons[1]


def test_sample_file_end_to_end(tmp_path):
    base = Path(__file__).resolve().parents[1]
    summary = run(base / "Data" / "invoices.csv", tmp_path)
    assert summary["total"] == 12
    assert summary["approved"] == 4
    assert summary["exceptions"] == 8
    assert (tmp_path / "approved.csv").exists()
    assert (tmp_path / "exceptions.csv").exists()
    assert (tmp_path / "summary.json").exists()
