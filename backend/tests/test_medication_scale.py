"""The missed-dose scan reads in proportion to children on medication."""
import time
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import medication_monitor
from fake_store import Store, transactional
from medication_monitor import check_missed_medication_doses
from medication_schedule import dose_id

NOW = datetime(2026, 10, 6, 12, 0, tzinfo=timezone(timedelta(hours=5)))


def expire_cache():
    """Age the schedule cache past its TTL. time.monotonic() counts from boot, so setting
    'built' to 0 only looks expired once the machine has been up longer than the TTL,
    which a freshly started CI runner is not."""
    medication_monitor._cache["built"] = time.monotonic() - medication_monitor.SCHEDULE_TTL_SECONDS - 1
MED = {"id": "med1", "name": "Synthetic medication", "times": ["08:00", "10:00"]}


def centre(students=1000, on_medication=20):
    data = {"users/a1": {"uid": "a1", "role": "admin", "status": "approved", "centerId": "c1"},
            "users/p1": {"uid": "p1", "role": "parent", "status": "approved", "centerId": "c1"},
            "systemState/medicationMonitor": {"checkedThrough": NOW.replace(hour=0).isoformat()}}
    for n in range(students):
        data[f"students/s{n}"] = {"name": f"Child {n}", "centerId": "c1", "parentId": "p1"}
        data[f"students/s{n}/medicalProfile/main"] = {"medications": [dict(MED)] if n < on_medication else []}
    return data


class CountingStore(Store):
    """Counts document reads made through get() and get_all()."""
    def __init__(self, data):
        super().__init__(data)
        self.reads = 0


class MedicationScaleTests(unittest.TestCase):
    def setUp(self):
        medication_monitor.reset_cache()
        self.db = CountingStore(centre())
        self.patches = [patch("firebase_admin.firestore.transactional", transactional),
                        patch("medication_monitor.get_db", return_value=self.db),
                        patch("medication_monitor.is_placeholder_mode", return_value=False)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        medication_monitor.reset_cache()

    def missed(self):
        return [k for k, v in self.db.data.items() if "/medicationAdministrations/" in k and v.get("status") == "missed"]

    def test_a_thousand_students_scan_quickly_and_only_medicated_children_are_read(self):
        started = time.perf_counter()
        self.assertEqual(check_missed_medication_doses(NOW), 40)  # 20 children x 2 overdue doses
        self.assertLess(time.perf_counter() - started, 10)
        # 20 student documents plus 40 dose records, not 1,000 students.
        self.assertEqual(self.db.reads, 60)
        self.assertEqual(len(self.missed()), 40)

    def test_repeat_scans_skip_settled_doses_without_reading_them(self):
        check_missed_medication_doses(NOW)
        reads = self.db.reads
        self.assertEqual(check_missed_medication_doses(NOW + timedelta(minutes=1)), 0)
        self.assertEqual(self.db.reads, reads)

    def test_administered_doses_are_settled_and_not_alerted(self):
        for n in range(20):
            for t in ("0800", "1000"):
                self.db.data[f"students/s{n}/medicationAdministrations/" + dose_id(f"s{n}", "med1", "2026-10-06", t[:2] + ":" + t[2:])] = {"status": "administered"}
        self.assertEqual(check_missed_medication_doses(NOW), 0)
        self.assertEqual(self.missed(), [])

    def test_a_dose_corrected_to_not_given_is_caught_after_the_cache_refreshes(self):
        key = "students/s0/medicationAdministrations/" + dose_id("s0", "med1", "2026-10-06", "08:00")
        self.db.data[key] = {"status": "administered"}
        check_missed_medication_doses(NOW)
        self.db.data[key] = {"status": "not_administered", "alertSent": False}
        expire_cache()
        self.assertEqual(check_missed_medication_doses(NOW + timedelta(minutes=5)), 1)
        self.assertTrue(self.db.data[key]["alertSent"])

    def test_new_medication_is_picked_up_when_the_cache_refreshes(self):
        check_missed_medication_doses(NOW)
        self.db.data["students/s500/medicalProfile/main"] = {"medications": [dict(MED)]}
        self.assertEqual(check_missed_medication_doses(NOW + timedelta(minutes=1)), 0)  # cached
        expire_cache()
        self.assertEqual(check_missed_medication_doses(NOW + timedelta(minutes=5)), 2)

    def test_archived_children_are_not_monitored(self):
        self.db.data["students/s0"]["archivedAt"] = "2026-10-01"
        self.assertEqual(check_missed_medication_doses(NOW), 38)


if __name__ == "__main__":
    unittest.main()
