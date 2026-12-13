"""Behaviour of the HTTP service (step 9): what a caller such as the UiPath robot sees. Starts the
service on a free local port, with the audit log in a temporary folder. Run with the other tests:

    .venv/Scripts/python -m unittest discover -s tests -v
"""

import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.environ.get("DECISION_SRC", str(ROOT / "src")))


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        os.environ["DECISION_AUDIT_LOG"] = str(Path(cls.tmp.name) / "audit.jsonl")
        import api  # reads DECISION_AUDIT_LOG when imported
        import uvicorn

        cls.api = api
        table = api.decider.table
        test = table[table["split"] == "test"]
        for case_id, t in zip(test["case_id"], test["decision_time"]):
            if api.decider.decide(case_id, t)["decision"] == "pay":
                cls.invoice = {"case_id": case_id, "decision_time": t.isoformat()}
                break
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        cls.base = f"http://127.0.0.1:{port}"
        cls.server = uvicorn.Server(uvicorn.Config(api.app, host="127.0.0.1", port=port, log_level="warning"))
        cls.thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.thread.start()
        deadline = time.time() + 30
        while not cls.server.started:
            if time.time() > deadline:
                raise RuntimeError("the service did not start within 30 seconds")
            time.sleep(0.05)

    @classmethod
    def tearDownClass(cls):
        cls.server.should_exit = True
        cls.thread.join(timeout=10)
        cls.tmp.cleanup()
        os.environ.pop("DECISION_AUDIT_LOG", None)

    def call(self, path, body=None):
        request = urllib.request.Request(
            self.base + path, method="GET" if body is None else "POST",
            data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read() or b"null")

    def test_answer_over_http_is_the_services_decision(self):
        """If this breaks, the robot receives a different answer from the one the service makes."""
        status, body = self.call("/decide", self.invoice)
        self.assertEqual(status, 200)
        self.assertEqual(body, self.api.decider.decide(self.invoice["case_id"], self.invoice["decision_time"]))
        self.assertEqual(body["decision"], "pay")

    def test_request_that_names_no_invoice_is_refused(self):
        """If this breaks, a request that does not name an invoice still gets a decision."""
        for body in ({"case_id": self.invoice["case_id"]},
                     {"case_id": "", "decision_time": self.invoice["decision_time"]},
                     {"case_id": self.invoice["case_id"], "decision_time": "yesterday"}):
            status, _ = self.call("/decide", body)
            self.assertEqual(status, 422, body)

    def test_every_answer_is_recorded(self):
        """If this breaks, automatic payments leave no trace to audit."""
        self.call("/decide", self.invoice)
        lines = Path(os.environ["DECISION_AUDIT_LOG"]).read_text(encoding="utf-8").splitlines()
        last = json.loads(lines[-1])
        self.assertEqual((last["case_id"], last["decision"]), (self.invoice["case_id"], "pay"))
        self.assertIn("logged_at", last)

    def test_answer_that_cannot_be_recorded_is_not_paid(self):
        """If this breaks, an invoice can be paid with no record of the decision."""
        with mock.patch.object(self.api, "AUDIT", Path(self.tmp.name)):  # a folder cannot be appended to
            status, body = self.call("/decide", self.invoice)
        self.assertEqual(status, 200)
        self.assertEqual(body["decision"], "review")
        self.assertIn("could not be recorded", body["error"])

    def test_health_reports_the_validated_threshold(self):
        """If this breaks, an operator cannot see which target and threshold the service applies."""
        status, body = self.call("/health")
        self.assertEqual(status, 200)
        self.assertEqual((body["status"], body["target"], body["threshold"]),
                         ("ok", 0.02, self.api.decider.threshold))


if __name__ == "__main__":
    unittest.main()
