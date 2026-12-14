# Clinic Ops Report — Schedule Spreadsheet to Operations Summary

**Demo video (38s):** https://wellingtonmax.github.io/freelance-solutions-portfolio/09-clinic-ops-report/clinic-ops-demo.mp4

**Client problem:** a small clinic's schedule lives in a spreadsheet or a basic booking export. The manager can see appointments, but not the operational picture: who is actually busy, how often patients do not show up, how much rescheduling churn there is, and where the idle gaps hide.

**Deliverables:** a stand-alone HTML report, a monthly summary CSV, readable Python source and repeatable unit tests. No hosting, no external services, no dependencies beyond the Python standard library.

## Run

```bash
cd 09-clinic-ops-report
python report.py sample.csv --html clinic-ops.html --csv monthly_summary.csv
python -m unittest test_report.py -v
```

Options: `--open 08:00 --close 18:00` sets the working window used for occupancy and idle-gap detection; `--idle-threshold 30` sets the minimum gap, in minutes, worth reporting.

Open `clinic-ops.html` locally. Example outputs generated from `sample.csv` are included in this folder.

## Input

One row per appointment, with exactly these columns:

```csv
appointment_id,date,start_time,duration_minutes,professional,service_type,status
```

`status` is one of `completed`, `no_show`, `rescheduled`, `cancelled`, `scheduled`.

**Privacy by design:** there is no patient column in the schema, and the script rejects files whose header does not match exactly — a stray `patient_name` column fails loudly instead of being silently ingested. The report is operational, not clinical: it never needs to know who was seen, only whether the slot was used.

## Metrics

- **Occupancy per professional per day:** booked minutes over the configured working window. Completed, no-show and scheduled appointments hold a slot; rescheduled and cancelled ones are counted but free the slot.
- **No-show rate:** no-shows over decided appointments (completed + no-shows), overall, per professional and per month.
- **Reschedules and cancellations:** counted overall and per month, so churn is visible instead of anecdotal.
- **Idle slots:** unbooked gaps of at least the threshold inside the working window, listed with date, professional and size — the raw material for filling the agenda or trimming dead hours.
- **Monthly summary:** totals, attendance and booked minutes per month, in the HTML report and as `monthly_summary.csv` for further spreadsheet work.

## Validation and integrity

Duplicate, missing or unexpected headers and surplus row cells are rejected. Duplicate appointment IDs, unknown statuses, durations outside 5–480 minutes, appointments outside the working window and overlapping appointments for the same professional are errors, not silently corrected data. Input is capped at 5 MB / 20,000 rows. Existing outputs are never overwritten, and a failed second export rolls back the first. HTML output escapes professional/service labels. The result includes a SHA-256 of the actual input bytes.

## Honest limitations

- Occupancy is only as meaningful as the working window you configure; part-time schedules, lunch breaks and room constraints are not modeled.
- A rescheduled appointment is counted where it was originally booked; the script does not follow the chain to its new slot.
- No revenue, insurance, clinical outcome or patient-level analysis — by design, and out of scope for this case.
- The report cannot verify that the exported schedule itself is complete or correct; it makes the export readable, not true.

**Demonstration only:** independent demo project built with AI assistance. All data in `sample.csv` is 100% synthetic — fictional professionals, invented appointments, no real patient or clinic records, and not paid client work.
