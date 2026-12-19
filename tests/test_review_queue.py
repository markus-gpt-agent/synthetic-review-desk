import unittest

from ops_pack import core, review_queue as queue


class ReviewQueue(unittest.TestCase):
    def setUp(self):
        self.db = core.connect()
        self.addCleanup(self.db.close)
        queue.intake(self.db)

    def test_replayed_events_and_cross_channel_copy_are_not_queue_entries(self):
        before = queue.snapshot(self.db)
        self.assertEqual(before["summary"], {"received": 3, "duplicates": 1, "triage": 1})
        self.assertEqual(len(before["items"]), 2)
        self.assertEqual(queue.intake(self.db)["already_seen"], 4)
        self.assertEqual(queue.snapshot(self.db), before)

    def test_assignment_has_no_approval_authority(self):
        fields = {"id": "email:m8", "team": "finance"}
        self.assertFalse(queue.assign(self.db, dict(fields, status="approved"))["ok"])
        self.assertFalse(core.decide(self.db, fields["id"], "unknown@partner.example", True)["ok"])
        self.assertEqual(queue.assign(self.db, fields)["status"], "pending_approval")
        self.assertFalse(queue.assign(self.db, fields)["ok"])
        self.assertEqual(queue.snapshot(self.db)["summary"]["triage"], 0)

    def test_conflict_retains_original_and_blocks_approval(self):
        before = queue.snapshot(self.db)
        self.assertEqual(queue.correction(self.db)["conflicts"], 1)
        self.assertEqual(queue.correction(self.db)["already_seen"], 0)
        after = queue.snapshot(self.db)
        self.assertEqual(after["items"], before["items"])
        self.assertEqual(after["summary"], before["summary"])
        self.assertEqual(len(after["conflicts"]), 1)
        self.assertEqual(after["conflicts"][0]["changes"]["amount"], {
            "original": 3100, "incoming": 3500})
        self.assertEqual(queue.intake(self.db)["already_seen"], 4)
        self.assertEqual(queue.assign(self.db, {"id": "email:m8", "team": "finance"})["status"],
                         "pending_approval")
        self.assertIn("resolve the intake conflict", core.decide(
            self.db, "email:m8", "fin@company.example", True)["error"])

    def test_body_only_change_conflicts_but_envelope_change_does_not(self):
        event = {"source": "synthetic", "external_id": "1", "body": "Original", "amount": 100}
        core.ingest(self.db, [event])
        self.assertEqual(core.ingest(self.db, [dict(event, created_at="2026-03-01")])["already_seen"], 1)
        self.assertEqual(core.ingest(self.db, [dict(event, body="Correction")])["conflicts"], 1)
        self.assertEqual(queue.snapshot(self.db)["conflicts"][0]["changes"], {
            "body": {"original": "Original", "incoming": "Correction"}})
