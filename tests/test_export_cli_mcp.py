import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from branding_gap.cli import main, search_leads
from branding_gap.export import CSV_COLUMNS, leads_to_csv, write_csv
from branding_gap.mcp_server import handle_request


class ExportTest(unittest.TestCase):
    def test_csv_columns_and_rows(self):
        leads = search_leads("barbearia", "Moema, São Paulo", provider="demo", limit=5)
        rows = list(csv.DictReader(io.StringIO(leads_to_csv(leads))))
        self.assertEqual(list(rows[0].keys()), CSV_COLUMNS)
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0]["rank"], "1")
        self.assertGreaterEqual(int(rows[0]["score"]), int(rows[-1]["score"]))
        self.assertIn(";", rows[0]["reasons"])

    def test_write_csv_creates_parent_dirs(self):
        leads = search_leads("barbearia", "Moema, São Paulo", provider="demo", limit=3)
        with tempfile.TemporaryDirectory() as tmp:
            path = write_csv(leads, Path(tmp) / "sub" / "leads.csv")
            text = path.read_text(encoding="utf-8-sig")
            self.assertIn("score", text.splitlines()[0])


class CliTest(unittest.TestCase):
    def test_demo_search_runs_offline(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(
                ["search", "--segment", "barbearia", "--location", "Moema, São Paulo",
                 "--provider", "demo", "--limit", "3"]
            )
        self.assertEqual(code, 0)
        self.assertIn("FICTÍCIOS", out.getvalue())

    def test_json_output_is_valid(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(
                ["search", "--segment", "barbearia", "--location", "Moema",
                 "--provider", "demo", "--limit", "2", "--json"]
            )
        self.assertEqual(code, 0)
        data = json.loads(out.getvalue())
        self.assertEqual(len(data), 2)
        self.assertIn("approach_angle", data[0])

    def test_no_args_shows_help_and_example(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main([]), 0)
        self.assertIn("Exemplo rápido", out.getvalue())

    def test_module_entry_uses_sys_argv(self):
        # Regression: main(None) must read sys.argv, not show help.
        import sys
        from unittest import mock

        out = io.StringIO()
        argv = ["branding-gap", "search", "--segment", "barbearia",
                "--location", "Moema", "--provider", "demo", "--limit", "1"]
        with mock.patch.object(sys, "argv", argv), redirect_stdout(out):
            self.assertEqual(main(None), 0)
        self.assertIn("FICTÍCIOS", out.getvalue())

    def test_google_without_key_exits_2_with_instructions(self):
        import os
        from unittest import mock

        err = io.StringIO()
        with mock.patch.dict(os.environ, {}, clear=True), redirect_stderr(err):
            code = main(
                ["search", "--segment", "barbearia", "--location", "Moema",
                 "--provider", "google"]
            )
        self.assertEqual(code, 2)
        self.assertIn("GOOGLE_PLACES_API_KEY", err.getvalue())


class McpTest(unittest.TestCase):
    def test_initialize_and_tools_list(self):
        response = handle_request(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2024-11-05"}}
        )
        self.assertEqual(response["result"]["serverInfo"]["name"], "branding-gap-finder")
        tools = handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = [tool["name"] for tool in tools["result"]["tools"]]
        self.assertEqual(
            names, ["search_local_businesses", "score_business", "export_leads"]
        )

    def test_tools_call_demo_search(self):
        response = handle_request(
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
             "params": {"name": "search_local_businesses",
                        "arguments": {"segment": "barbearia",
                                      "location": "Moema, São Paulo",
                                      "provider": "demo", "limit": 2}}}
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        self.assertEqual(len(payload), 2)
        self.assertFalse(response["result"]["isError"])

    def test_notification_gets_no_response(self):
        self.assertIsNone(
            handle_request({"jsonrpc": "2.0", "method": "notifications/initialized"})
        )


if __name__ == "__main__":
    unittest.main()
