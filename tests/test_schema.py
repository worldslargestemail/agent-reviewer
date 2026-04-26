import json
import tempfile
import unittest
from pathlib import Path

from agent_reviewer.schema import load_reports


class SchemaTest(unittest.TestCase):
    def test_load_reports_accepts_utf8_bom_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            responses = Path(tmp)
            payload = {
                "agent": "correctness",
                "summary": "ok",
                "findings": [],
            }
            (responses / "correctness.json").write_text(
                json.dumps(payload), encoding="utf-8-sig"
            )

            result = load_reports(responses, ["correctness"])

            self.assertEqual(result.errors, ())
            self.assertEqual(len(result.reports), 1)
            self.assertEqual(result.reports[0].agent, "correctness")
            self.assertEqual(result.reports[0].summary, "ok")


if __name__ == "__main__":
    unittest.main()
