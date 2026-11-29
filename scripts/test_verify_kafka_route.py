"""Regression checks for the route's post-marshaling success signal."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "verify_kafka_route", Path(__file__).with_name("verify-kafka-route.py"))
route = importlib.util.module_from_spec(spec)
spec.loader.exec_module(route)


class CompletedOfferTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.log = Path(temporary.name) / "sample.log"
        self.offer = {
            "applicationid": 1, "providername": "Loan Provider",
            "providerid": "local-canister", "apr": 3.14, "created": 123,
        }

    def response(self, offer):
        self.log.write_text("[consumer] INFO ic - Loan offer: " + json.dumps(offer) + "\n")
        return route.completed_offer(self.log, "local-canister")

    def test_final_json_offer_is_accepted(self):
        self.assertEqual(self.response(self.offer), self.offer)

    def test_stored_offer_without_completed_response_times_out(self):
        # Offsets and canister state may succeed before conversion/marshaling fails.
        self.log.write_text(json.dumps(route.LOAN) + "\nERROR JSON marshaling failed\n")
        with patch.object(route.time, "monotonic", side_effect=[0, 0, 2]), \
                patch.object(route.time, "sleep"):
            with self.assertRaisesRegex(RuntimeError, "completed route JSON offer"):
                route.await_result("completed route JSON offer", 1,
                                   lambda: route.completed_offer(self.log, "local-canister"), [])

    def test_unmarked_offer_does_not_count_as_route_completion(self):
        self.log.write_text(json.dumps(self.offer) + "\n")
        self.assertIsNone(route.completed_offer(self.log, "local-canister"))

    def test_incomplete_log_line_is_retried(self):
        self.log.write_text('INFO ic - Loan offer: {"applicationid":')
        self.assertIsNone(route.completed_offer(self.log, "local-canister"))
        self.assertEqual(self.response(self.offer), self.offer)

    def test_wrong_response_is_rejected(self):
        for key, value in [("applicationid", 2), ("providername", "Other"),
                           ("providerid", "other-canister"), ("apr", None),
                           ("created", "123")]:
            with self.subTest(field=key):
                self.assertIsNone(self.response(dict(self.offer, **{key: value})))
        self.assertIsNone(self.response([self.offer]))


if __name__ == "__main__":
    unittest.main()
