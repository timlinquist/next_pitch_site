"""Tests use temporary fictional athlete data, never real report folders."""
import copy
import http.client
import importlib.util
import json
import tempfile
import threading
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("progress_report", TOOL / "report.py")
report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(report)


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name) / "alex" / "2027-01"
        report.create("Alex Example", TOOL / "examples/fictional-athlete.json", self.folder,
                      period_id="2027-01", drive_folder_id="example-folder")

    def test_create_and_rebuild_preserve_edits(self):
        data = report.read(self.folder)
        data["summary"] = "Coach revised this summary."
        (self.folder / "report.json").write_text(json.dumps(data))
        report.rebuild(self.folder)
        self.assertEqual(report.read(self.folder)["summary"], data["summary"])
        self.assertIn(data["summary"], (self.folder / "index.html").read_text())
        self.assertEqual(json.loads((self.folder / "athlete.json").read_text())["drive_athlete_folder_id"], "example-folder")

    def test_no_overwrite_and_period_isolation(self):
        original = (self.folder / "report.json").read_bytes()
        with self.assertRaises(FileExistsError):
            report.create("Other", None, self.folder)
        other = self.folder.parent / "2027-02"
        report.create("Alex Example", None, other)
        self.assertEqual((self.folder / "report.json").read_bytes(), original)
        self.assertEqual(report.read(other)["velocity"], "")
        self.assertNotIn("50 → 54", (other / "index.html").read_text())

    def test_schema_rejects_invalid_values(self):
        valid = report.read(self.folder)
        for key, value in [("schema_version", 1), ("athlete", None), ("plan", [["short"]]),
                           ("highlights", [{"label":"test"}]), ("summary", "x" * 12001)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                report.validate({**valid, key:value})
        with self.assertRaises(ValueError):
            report.validate({**valid, "private_internal_notes":"not a public report field"})

    def test_report_text_cannot_escape_script(self):
        data = report.read(self.folder)
        data["summary"] = '</script><script>alert("bad")</script>'
        html = report.render(data)
        self.assertNotIn(data["summary"], html)
        self.assertIn('\\u003c/script>', html)

    def test_slug(self):
        self.assertEqual(report.slug("../Alex Example"), "alex-example")
        with self.assertRaises(ValueError):
            report.slug("../")


class ServerTests(unittest.TestCase):
    def setUp(self):
        ReportTests.setUp(self)
        self.http = report.make_server(self.folder, 0)
        self.worker = threading.Thread(target=self.http.serve_forever, daemon=True)
        self.worker.start()
        self.addCleanup(self.stop)

    def stop(self):
        self.http.shutdown()
        self.http.server_close()
        self.worker.join(timeout=2)

    def request(self, method, path="/api/report", data=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.http.server_port, timeout=5)
        payload = json.dumps(data).encode() if data is not None else None
        merged = {"Content-Type":"application/json", **(headers or {})}
        connection.request(method, path, payload, merged)
        response = connection.getresponse()
        status, raw = response.status, response.read()
        connection.close()
        return status, json.loads(raw) if path == "/api/report" or status != 200 else raw

    def test_save_reload_and_conflict(self):
        _, first = self.request("GET")
        data = copy.deepcopy(first["data"])
        data["plan"].append(["New component", "Coach prescription"])
        code, result = self.request("POST", data=data, headers={"If-Match":first["revision"]})
        self.assertEqual(code, 200)
        _, loaded = self.request("GET")
        self.assertEqual(loaded["data"], data)
        self.assertEqual(loaded["revision"], result["revision"])
        self.assertIn("New component", (self.folder / "index.html").read_text())
        code, _ = self.request("POST", data=first["data"], headers={"If-Match":first["revision"]})
        self.assertEqual(code, 409)
        self.assertEqual(report.read(self.folder), data)

    def test_invalid_request_leaves_report_intact(self):
        original = (self.folder / "report.json").read_bytes()
        self.assertEqual(self.request("POST", data={})[0], 400)
        self.assertEqual(self.request("POST", data={}, headers={"Origin":"https://other.example"})[0], 403)
        self.assertEqual(self.request("GET", headers={"Host":"other.example"})[0], 403)
        self.assertEqual(self.request("GET", "/athlete.json")[0], 404)
        self.assertEqual((self.folder / "report.json").read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
