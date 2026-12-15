#!/usr/bin/env python3
"""Equivalente executável (Python) da lógica do fluxo UiPath.

Caso de estudo fictício: conciliação/validação de notas de fornecedores
antes do lançamento em contas a pagar. Sem dados reais.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

REQUIRED = [
    "invoice_id", "supplier_name", "supplier_tax_id", "po_number",
    "issue_date", "due_date", "amount_brl", "po_amount_brl",
    "cost_center", "status",
]
VALID_STATUS = {"RECEIVED", "APPROVED", "PAID"}
TOLERANCE = Decimal("0.02")  # 2%


def parse_decimal(value: str) -> Decimal | None:
    try:
        return Decimal(value)
    except (InvalidOperation, ValueError):
        return None


def parse_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def validate_rows(rows: list[dict[str, str]]) -> tuple[list[dict], list[dict]]:
    approved, exceptions = [], []
    seen: set[str] = set()

    for row in rows:
        reasons: list[str] = []
        clean = {k: (v or "").strip() for k, v in row.items()}

        for field in REQUIRED:
            if not clean.get(field):
                reasons.append(f"missing_{field}")

        invoice_id = clean.get("invoice_id", "")
        if invoice_id:
            if invoice_id in seen:
                reasons.append("duplicate_invoice_id")
            seen.add(invoice_id)

        tax_id = re.sub(r"\D", "", clean.get("supplier_tax_id", ""))
        if clean.get("supplier_tax_id") and len(tax_id) != 14:
            reasons.append("invalid_tax_id_format")

        amount = parse_decimal(clean.get("amount_brl", ""))
        po_amount = parse_decimal(clean.get("po_amount_brl", ""))
        if clean.get("amount_brl") and amount is None:
            reasons.append("invalid_amount")
        if amount is not None and amount <= 0:
            reasons.append("non_positive_amount")
        if amount is not None and po_amount is not None and po_amount > 0:
            variance = abs(amount - po_amount) / po_amount
            if variance > TOLERANCE:
                reasons.append("amount_variance_over_2pct")

        issue = parse_date(clean.get("issue_date", ""))
        due = parse_date(clean.get("due_date", ""))
        if clean.get("issue_date") and issue is None:
            reasons.append("invalid_issue_date")
        if clean.get("due_date") and due is None:
            reasons.append("invalid_due_date")
        if issue and due and due < issue:
            reasons.append("due_date_before_issue_date")

        if clean.get("status") and clean["status"] not in VALID_STATUS:
            reasons.append("unknown_status")

        if reasons:
            exceptions.append({**clean, "exception_reasons": ";".join(reasons)})
        else:
            approved.append(clean)

    return approved, exceptions


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def run(input_path: Path, output_dir: Path) -> dict:
    with input_path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != REQUIRED:
            raise ValueError(f"Unexpected header: {reader.fieldnames!r}")
        rows = list(reader)

    approved, exceptions = validate_rows(rows)
    write_csv(output_dir / "approved.csv", approved, REQUIRED)
    write_csv(output_dir / "exceptions.csv", exceptions, REQUIRED + ["exception_reasons"])

    reason_counts = Counter(
        reason
        for row in exceptions
        for reason in row["exception_reasons"].split(";")
    )
    summary = {
        "total": len(rows),
        "approved": len(approved),
        "exceptions": len(exceptions),
        "approved_amount_brl": str(
            sum(Decimal(r["amount_brl"]) for r in approved)
        ),
        "exception_reasons": dict(sorted(reason_counts.items())),
        "note": "Fictional study data. Human review required for exceptions.",
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return summary


if __name__ == "__main__":
    base = Path(__file__).resolve().parent
    input_path = Path(sys.argv[1]) if len(sys.argv) > 1 else base / "Data" / "invoices.csv"
    output_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else base / "Output"
    print(json.dumps(run(input_path, output_dir), ensure_ascii=False, indent=2))
