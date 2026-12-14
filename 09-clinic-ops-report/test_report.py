import csv
import io
from pathlib import Path
import tempfile
import unittest

from report import analyze, monthly_csv, process, render_html

SAMPLE = """appointment_id,date,start_time,duration_minutes,professional,service_type,status
A1,2026-11-02,08:00,60,Dr. Almeida (fictional),consultation,completed
A2,2026-11-02,09:00,60,Dr. Almeida (fictional),consultation,no_show
A3,2026-11-02,11:00,60,Dr. Almeida (fictional),consultation,completed
A4,2026-11-02,13:00,30,Dr. Almeida (fictional),follow-up,rescheduled
A5,2026-11-03,08:00,60,Dr. Barros (fictional),follow-up,completed
A6,2026-12-01,08:00,60,Dr. Barros (fictional),follow-up,cancelled
"""


class ClinicOpsTests(unittest.TestCase):
    def rows(self, text=SAMPLE):
        return list(csv.DictReader(io.StringIO(text)))

    def test_core_metrics(self):
        result = analyze(self.rows())
        self.assertEqual(result["appointments"], 6)
        self.assertEqual(result["completed"], 3)
        self.assertEqual(result["no_show"], 1)
        self.assertEqual(result["rescheduled"], 1)
        # No-show rate is over decided appointments (completed + no_show).
        self.assertEqual(result["no_show_rate_pct"], 25.0)

    def test_occupancy_and_idle_gaps(self):
        result = analyze(self.rows())
        day = next(o for o in result["occupancy_by_day"]
                   if o["professional"].startswith("Dr. Almeida"))
        # 3 booked hours inside a 10-hour window; rescheduled holds no slot.
        self.assertEqual(day["booked_minutes"], 180)
        self.assertEqual(day["occupancy_pct"], 30.0)
        gaps = [(s["from"], s["to"]) for s in result["idle_slots"]
                if s["professional"].startswith("Dr. Almeida")]
        self.assertIn(("10:00", "11:00"), gaps)
        self.assertIn(("12:00", "18:00"), gaps)

    def test_monthly_summary(self):
        result = analyze(self.rows())
        months = {m["month"]: m for m in result["monthly_summary"]}
        self.assertEqual(months["2026-11"]["total"], 5)
        self.assertEqual(months["2026-12"]["cancelled"], 1)
        text = monthly_csv(result)
        self.assertTrue(text.startswith("month,total,completed"))
        self.assertIn("2026-11,5,3,1,25.0,1,0,0,240", text)

    def test_reject_duplicate_and_unknown_status(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            analyze(self.rows() + self.rows()[:1])
        rows = self.rows()
        rows[0]["status"] = "attended"
        with self.assertRaisesRegex(ValueError, "unknown status"):
            analyze(rows)

    def test_reject_overlap_and_outside_window(self):
        rows = self.rows()
        rows[1]["start_time"] = "08:30"
        with self.assertRaisesRegex(ValueError, "overlapping"):
            analyze(rows)
        rows = self.rows()
        rows[0]["start_time"] = "07:30"
        with self.assertRaisesRegex(ValueError, "outside the working window"):
            analyze(rows)

    def test_html_escapes_untrusted_labels(self):
        rows = self.rows()
        rows[0]["professional"] = "<script>alert(1)</script>"
        page = render_html(analyze(rows))
        self.assertIn("&lt;script&gt;", page)
        self.assertNotIn("<script>", page)

    def test_pipeline_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source.csv"
            source.write_text(SAMPLE, encoding="utf-8")
            result = process(source, root / "out.html", root / "out.csv")
            self.assertEqual(result["appointments"], 6)
            self.assertTrue((root / "out.html").read_text().startswith("<!doctype html>"))
            self.assertIn("2026-11", (root / "out.csv").read_text())
            with self.assertRaises(FileExistsError):
                process(source, root / "out.html", root / "out2.csv")

    def test_reject_patient_column_in_header(self):
        # Privacy by design: a patient column is not part of the schema and
        # must be rejected, not silently ingested.
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source.csv"
            source.write_text(SAMPLE.replace("status", "patient_name"), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "CSV header must contain exactly"):
                process(source, root / "out.html", root / "out.csv")
            self.assertFalse((root / "out.html").exists())


if __name__ == "__main__":
    unittest.main()
