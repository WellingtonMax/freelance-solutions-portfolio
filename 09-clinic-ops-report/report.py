"""Build an offline clinic operations report from a fictional schedule CSV.

Privacy by design: the input schema has no patient column at all. The report
only aggregates operational facts (occupancy, no-shows, reschedules, idle
gaps) that a clinic manager can act on without touching clinical data.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
from collections import defaultdict
from datetime import date, time
from html import escape
from pathlib import Path

REQUIRED = {"appointment_id", "date", "start_time", "duration_minutes",
            "professional", "service_type", "status"}
STATUSES = {"completed", "no_show", "rescheduled", "cancelled", "scheduled"}
# Statuses that held a slot on the day (rescheduled/cancelled freed it).
BOOKED = {"completed", "no_show", "scheduled"}
MAX_BYTES = 5_000_000
MAX_ROWS = 20_000
MIN_DURATION = 5
MAX_DURATION = 480


def _minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def _clock(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _rate(part: int, whole: int) -> float:
    return round(part / whole * 100, 1) if whole else 0.0


def analyze(rows, open_time: time = time(8, 0), close_time: time = time(18, 0),
            idle_threshold: int = 30):
    """Aggregate schedule rows into operational metrics.

    Occupancy is booked minutes over the configured working window, per
    professional per day. Idle gaps are unbooked stretches of at least
    ``idle_threshold`` minutes inside that window.
    """
    if _minutes(close_time) <= _minutes(open_time):
        raise ValueError("close time must be after open time")
    window = _minutes(close_time) - _minutes(open_time)
    seen = set()
    totals = defaultdict(int)
    by_month = defaultdict(lambda: defaultdict(int))
    by_professional = defaultdict(lambda: defaultdict(int))
    # (professional, day) -> list of (start_min, end_min) booked intervals
    booked = defaultdict(list)
    appointments = 0

    for index, row in enumerate(rows, start=2):
        if index > MAX_ROWS + 1:
            raise ValueError("CSV row limit exceeded")
        if None in row:
            raise ValueError(f"CSV line {index}: unexpected extra columns or malformed row")
        try:
            identifier = (row.get("appointment_id") or "").strip()
            professional = (row.get("professional") or "").strip()
            service = (row.get("service_type") or "").strip()
            status = (row.get("status") or "").strip().lower()
            if not identifier or not professional or not service:
                raise ValueError("missing appointment ID, professional or service type")
            if identifier in seen:
                raise ValueError("duplicate appointment ID")
            if status not in STATUSES:
                raise ValueError(f"unknown status {status!r}")
            day = date.fromisoformat((row.get("date") or "").strip())
            start = time.fromisoformat((row.get("start_time") or "").strip())
            duration = int((row.get("duration_minutes") or "").strip())
            if not MIN_DURATION <= duration <= MAX_DURATION:
                raise ValueError("invalid duration_minutes")
            start_min = _minutes(start)
            end_min = start_min + duration
            if start_min < _minutes(open_time) or end_min > _minutes(close_time):
                raise ValueError("appointment outside the working window")
        except ValueError as exc:
            raise ValueError(f"CSV line {index}: {exc}") from exc
        seen.add(identifier)
        appointments += 1
        totals[status] += 1
        month = day.strftime("%Y-%m")
        by_month[month][status] += 1
        by_month[month]["total"] += 1
        by_professional[professional][status] += 1
        by_professional[professional]["total"] += 1
        if status in BOOKED:
            booked[(professional, day.isoformat())].append((start_min, end_min))
            by_month[month]["booked_minutes"] += duration
            by_professional[professional]["booked_minutes"] += duration

    occupancy = []
    idle_slots = []
    for (professional, day), intervals in sorted(booked.items()):
        intervals.sort()
        for (_, prev_end), (next_start, _) in zip(intervals, intervals[1:]):
            if next_start < prev_end:
                raise ValueError(
                    f"overlapping appointments for {professional} on {day}")
        booked_minutes = sum(end - start for start, end in intervals)
        occupancy.append({
            "professional": professional,
            "date": day,
            "booked_minutes": booked_minutes,
            "occupancy_pct": _rate(booked_minutes, window),
            "appointments": len(intervals),
        })
        cursor = _minutes(open_time)
        for start, end in intervals + [(_minutes(close_time), _minutes(close_time))]:
            gap = start - cursor
            if gap >= idle_threshold:
                idle_slots.append({
                    "professional": professional,
                    "date": day,
                    "from": _clock(cursor),
                    "to": _clock(start),
                    "minutes": gap,
                })
            cursor = max(cursor, end)

    decided = totals["completed"] + totals["no_show"]
    monthly = []
    for month in sorted(by_month):
        entry = by_month[month]
        month_decided = entry["completed"] + entry["no_show"]
        monthly.append({
            "month": month,
            "total": entry["total"],
            "completed": entry["completed"],
            "no_show": entry["no_show"],
            "rescheduled": entry["rescheduled"],
            "cancelled": entry["cancelled"],
            "scheduled": entry["scheduled"],
            "no_show_rate_pct": _rate(entry["no_show"], month_decided),
            "booked_minutes": entry["booked_minutes"],
        })

    professionals = []
    for name in sorted(by_professional):
        entry = by_professional[name]
        prof_decided = entry["completed"] + entry["no_show"]
        days = [o for o in occupancy if o["professional"] == name]
        professionals.append({
            "professional": name,
            "total": entry["total"],
            "completed": entry["completed"],
            "no_show": entry["no_show"],
            "rescheduled": entry["rescheduled"],
            "no_show_rate_pct": _rate(entry["no_show"], prof_decided),
            "avg_occupancy_pct": round(
                sum(o["occupancy_pct"] for o in days) / len(days), 1) if days else 0.0,
            "active_days": len(days),
        })

    return {
        "appointments": appointments,
        "completed": totals["completed"],
        "no_show": totals["no_show"],
        "rescheduled": totals["rescheduled"],
        "cancelled": totals["cancelled"],
        "scheduled": totals["scheduled"],
        "no_show_rate_pct": _rate(totals["no_show"], decided),
        "reschedule_rate_pct": _rate(totals["rescheduled"], appointments),
        "working_window": f"{_clock(_minutes(open_time))}-{_clock(_minutes(close_time))}",
        "idle_threshold_minutes": idle_threshold,
        "idle_slots": idle_slots,
        "idle_minutes_total": sum(slot["minutes"] for slot in idle_slots),
        "occupancy_by_day": occupancy,
        "professionals": professionals,
        "monthly_summary": monthly,
    }


def render_html(report):
    prof_rows = "".join(
        f'<tr><td>{escape(p["professional"])}</td><td>{p["total"]}</td>'
        f'<td>{p["completed"]}</td><td>{p["no_show"]}</td>'
        f'<td>{p["no_show_rate_pct"]:.1f}%</td><td>{p["rescheduled"]}</td>'
        f'<td>{p["avg_occupancy_pct"]:.1f}%</td><td>{p["active_days"]}</td></tr>'
        for p in report["professionals"]
    )
    month_rows = "".join(
        f'<tr><td>{escape(m["month"])}</td><td>{m["total"]}</td>'
        f'<td>{m["completed"]}</td><td>{m["no_show"]}</td>'
        f'<td>{m["no_show_rate_pct"]:.1f}%</td><td>{m["rescheduled"]}</td>'
        f'<td>{m["cancelled"]}</td><td>{m["booked_minutes"]}</td></tr>'
        for m in report["monthly_summary"]
    )
    idle_rows = "".join(
        f'<tr><td>{escape(s["date"])}</td><td>{escape(s["professional"])}</td>'
        f'<td>{escape(s["from"])}–{escape(s["to"])}</td><td>{s["minutes"]}</td></tr>'
        for s in report["idle_slots"][:50]
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Clinic Ops Report — Demo</title>
<style>
body{{font:16px/1.5 system-ui,sans-serif;background:#f3f6fb;color:#18243a;margin:0;padding:clamp(1rem,3vw,2rem);overflow-wrap:break-word}}
main{{max-width:60rem;margin:auto;min-width:0}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,160px),1fr));gap:1rem}}
.card,section{{background:white;border-radius:14px;padding:1.3rem;margin:1rem 0;box-shadow:0 3px 15px #19315a0a}}
.card b{{font-size:1.45rem;display:block}}
table{{border-collapse:collapse;width:100%;overflow-wrap:anywhere}}td,th{{text-align:left;padding:10px;border-bottom:1px solid #e5e7eb}}
.note{{font-size:.9rem;color:#526078}}@media print{{body{{background:white}}.card,section{{box-shadow:none;border:1px solid #ccc}}}}
</style></head><body><main><h1>Clinic Ops Report</h1>
<p class="note">Fictional schedule sample · generated offline · no patient data in the input schema.</p>
<div class="cards">
<div class="card">Appointments<b>{report["appointments"]}</b></div>
<div class="card">Completed<b>{report["completed"]}</b></div>
<div class="card">No-show rate<b>{report["no_show_rate_pct"]:.1f}%</b></div>
<div class="card">Rescheduled<b>{report["rescheduled"]}</b></div>
<div class="card">Idle time found<b>{report["idle_minutes_total"]} min</b></div>
</div>
<section><h2>By professional</h2><table><caption>Occupancy and attendance by professional</caption>
<thead><tr><th>Professional</th><th>Total</th><th>Completed</th><th>No-shows</th><th>No-show rate</th><th>Rescheduled</th><th>Avg occupancy</th><th>Active days</th></tr></thead>
<tbody>{prof_rows or '<tr><td colspan="8">No appointments in this report.</td></tr>'}</tbody></table></section>
<section><h2>Monthly summary</h2><table><caption>Appointments by month</caption>
<thead><tr><th>Month</th><th>Total</th><th>Completed</th><th>No-shows</th><th>No-show rate</th><th>Rescheduled</th><th>Cancelled</th><th>Booked minutes</th></tr></thead>
<tbody>{month_rows or '<tr><td colspan="8">No appointments in this report.</td></tr>'}</tbody></table></section>
<section><h2>Idle slots (≥ {report["idle_threshold_minutes"]} min, window {escape(report["working_window"])})</h2>
<table><caption>Largest unbooked gaps inside the working window</caption>
<thead><tr><th>Date</th><th>Professional</th><th>Gap</th><th>Minutes</th></tr></thead>
<tbody>{idle_rows or '<tr><td colspan="4">No idle slots at this threshold.</td></tr>'}</tbody></table></section>
<p class="note">Occupancy = booked minutes over the configured working window. Rescheduled and cancelled appointments are counted but do not hold a slot. This is an operational view, not a clinical or financial report.</p>
</main></body></html>"""


def monthly_csv(report) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(["month", "total", "completed", "no_show", "no_show_rate_pct",
                     "rescheduled", "cancelled", "scheduled", "booked_minutes"])
    for entry in report["monthly_summary"]:
        writer.writerow([entry["month"], entry["total"], entry["completed"],
                         entry["no_show"], f'{entry["no_show_rate_pct"]:.1f}',
                         entry["rescheduled"], entry["cancelled"],
                         entry["scheduled"], entry["booked_minutes"]])
    return buffer.getvalue()


def process(source: Path, html_path: Path, csv_path: Path,
            open_time: time = time(8, 0), close_time: time = time(18, 0),
            idle_threshold: int = 30):
    paths = [source.resolve(), html_path.resolve(), csv_path.resolve()]
    if len(set(paths)) != 3:
        raise ValueError("input and output paths must be different")
    if (html_path.exists() or html_path.is_symlink()
            or csv_path.exists() or csv_path.is_symlink()):
        raise FileExistsError("report output already exists; choose new output paths")
    with source.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("CSV input exceeds 5 MB limit")
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    if not reader.fieldnames:
        raise ValueError("CSV header is required")
    if len(reader.fieldnames) != len(set(reader.fieldnames)):
        raise ValueError("duplicate CSV header fields are not allowed")
    if set(reader.fieldnames) != REQUIRED:
        raise ValueError(f"CSV header must contain exactly: {', '.join(sorted(REQUIRED))}")
    result = analyze(reader, open_time, close_time, idle_threshold)
    result["input_sha256"] = hashlib.sha256(raw).hexdigest()
    html_path.parent.mkdir(parents=True, exist_ok=True)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    # Prepare both payloads before creating either output, and roll back the
    # first if the second write fails (same pattern as the other cases).
    payloads = [(html_path, render_html(result)), (csv_path, monthly_csv(result))]
    created = []
    try:
        for path, payload in payloads:
            with path.open("x", encoding="utf-8", newline="") as stream:
                created.append((path, os.fstat(stream.fileno())))
                stream.write(payload)
    except OSError:
        for path, original in reversed(created):
            try:
                current = path.lstat()
                if (current.st_dev, current.st_ino) == (original.st_dev, original.st_ino):
                    path.unlink()
            except OSError:
                pass  # Preserve the original failure.
        raise
    return result


def main():
    parser = argparse.ArgumentParser(description="Offline clinic operations report generator")
    parser.add_argument("source", type=Path)
    parser.add_argument("--html", type=Path, default=Path("clinic-ops.html"))
    parser.add_argument("--csv", type=Path, default=Path("monthly_summary.csv"))
    parser.add_argument("--open", dest="open_time", default="08:00",
                        help="Working window start, HH:MM")
    parser.add_argument("--close", dest="close_time", default="18:00",
                        help="Working window end, HH:MM")
    parser.add_argument("--idle-threshold", type=int, default=30,
                        help="Minimum idle gap, in minutes, to report")
    args = parser.parse_args()
    report = process(args.source, args.html, args.csv,
                     time.fromisoformat(args.open_time),
                     time.fromisoformat(args.close_time),
                     args.idle_threshold)
    print(f"Appointments: {report['appointments']} | Completed: {report['completed']} | "
          f"No-show rate: {report['no_show_rate_pct']:.1f}% | "
          f"Rescheduled: {report['rescheduled']} | "
          f"Idle: {report['idle_minutes_total']} min")


if __name__ == "__main__":
    main()
