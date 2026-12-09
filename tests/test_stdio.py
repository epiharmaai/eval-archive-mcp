import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from mcp import Client
from probe import params, probe

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"


class StdioTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_wire_discovery_in_autodetect_and_legacy_modes(self):
        for mode in ("auto", "legacy"):
            with self.subTest(mode=mode):
                output = await probe(FIXTURES, mode)
                self.assertEqual(output["regressions"], ["guard.false_accept","multi.exact"])
                self.assertEqual(output["noncomparable_count"], 2)

    async def test_typed_tools_resource_and_prompt_across_stdio(self):
        async with Client(params(FIXTURES), read_timeout_seconds=8) as client:
            tools = (await client.list_tools()).tools
            self.assertEqual(len(tools), 3)
            for tool in tools:
                self.assertTrue(tool.annotations.read_only_hint)
                self.assertIsNotNone(tool.output_schema)
            listing = await client.call_tool("list_runs", {"limit":1})
            run = listing.structured_content["runs"][0]
            self.assertEqual(listing.structured_content["next_after"],"baseline")
            records = await client.read_resource(run["resource_uri"])
            self.assertEqual(json.loads(records.contents[0].text)["run"]["run_id"], "baseline")
            self.assertIn("eval://run/{run_id}/summary",
                          [t.uri_template for t in (await client.list_resource_templates()).resource_templates])
            prompt = await client.get_prompt("triage_regression",
                                             {"baseline_id":"baseline","candidate_id":"narrow-candidate"})
            self.assertIn("do not infer significance",prompt.messages[0].content.text)

    async def test_bad_arguments_return_errors_and_do_not_break_session(self):
        async with Client(params(FIXTURES), read_timeout_seconds=8) as client:
            for tool, kwargs in [
                ("get_run", {"run_id":"../baseline.json"}),
                ("get_run", {"run_id":"plausible-but-absent"}),
                ("list_runs", {"limit":0}),
            ]:
                response = await client.call_tool(tool, kwargs)
                self.assertTrue(response.is_error)
                self.assertNotIn(str(ROOT),repr(response))
            good = await client.call_tool("get_run",{"run_id":"baseline"})
            self.assertFalse(good.is_error)

    def test_bad_archive_reports_on_stderr_only(self):
        with tempfile.TemporaryDirectory() as temp:
            proc = subprocess.run([sys.executable,str(ROOT/"eval_mcp.py"),"--archive",temp],
                                  capture_output=True,text=True,timeout=10)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stdout, "")
        self.assertIn("Eval Archive:",proc.stderr)


if __name__ == "__main__":
    unittest.main()
