import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from agent_replay import ReplayMismatch, record, replay
from examples import ticket_agent


ROOT = Path(__file__).resolve().parents[1]


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.trace = json.loads((ROOT / "examples/baseline.json").read_text(encoding="utf-8"))

    def test_baseline_matches_recorded_example(self):
        self.assertEqual(self.trace, record(ticket_agent.run, {"ticket_id": "T-42"}, ticket_agent.dispatch))
        self.assertEqual(replay(ticket_agent.run, self.trace), self.trace["output"])

    def test_changed_arguments(self):
        with self.assertRaisesRegex(ReplayMismatch, "Call 2 differs"):
            replay(ticket_agent.changed, self.trace)

    def test_reordered_calls(self):
        def agent(agent_input, call_tool):
            return call_tool("get_account", {"id": "ACME"})

        with self.assertRaisesRegex(ReplayMismatch, "Call 1 differs"):
            replay(agent, self.trace)

    def test_missing_call(self):
        with self.assertRaisesRegex(ReplayMismatch, "Missing call 1"):
            replay(lambda agent_input, call_tool: None, self.trace)

    def test_unexpected_call(self):
        def agent(agent_input, call_tool):
            ticket_agent.run(agent_input, call_tool)
            return call_tool("extra", {})

        with self.assertRaisesRegex(ReplayMismatch, "Unexpected call 3"):
            replay(agent, self.trace)

    def test_changed_output(self):
        def agent(agent_input, call_tool):
            output = ticket_agent.run(agent_input, call_tool)
            return dict(output, queue="other")

        with self.assertRaisesRegex(ReplayMismatch, "Final output differs"):
            replay(agent, self.trace)

    def test_agent_cannot_hide_a_mismatch_by_catching_it(self):
        def agent(agent_input, call_tool):
            try:
                call_tool("wrong", {})
            except ReplayMismatch:
                return None

        with self.assertRaisesRegex(ReplayMismatch, "Call 1 differs"):
            replay(agent, self.trace)

    def test_object_order_and_mutating_response(self):
        def baseline(agent_input, call_tool):
            return call_tool("lookup", {"a": 1, "b": 2})

        def candidate(agent_input, call_tool):
            response = call_tool("lookup", {"b": 2, "a": 1})
            return {"item": response.pop("item")}

        trace = record(baseline, None, lambda name, arguments: {"item": 7})
        self.assertEqual(replay(candidate, trace), {"item": 7})
        self.assertEqual(trace["calls"][0]["response"], {"item": 7})

    def test_cli_exit_codes_and_existing_trace(self):
        def cli(*arguments):
            return subprocess.run(
                [sys.executable, "-m", "agent_replay", *arguments], cwd=ROOT, capture_output=True, text=True
            )

        with tempfile.TemporaryDirectory() as directory:
            trace = str(Path(directory) / "trace.json")
            arguments = (
                "record", trace, "--agent", "examples.ticket_agent:run", "--tools",
                "examples.ticket_agent:dispatch", "--input", "examples/input.json",
            )
            self.assertEqual(cli(*arguments).returncode, 0)
            self.assertEqual(cli(*arguments).returncode, 2)
            passed = cli("replay", trace, "--agent", "examples.ticket_agent:run")
            self.assertEqual(passed.returncode, 0, passed.stderr)
            self.assertIn("PASS 2 tool calls", passed.stdout)
            failed = cli("replay", trace, "--agent", "examples.ticket_agent:changed")
            self.assertEqual(failed.returncode, 1, failed.stderr)
            self.assertIn("Call 2 differs", failed.stderr)
            Path(trace).write_text('{"version": 2}', encoding="utf-8")
            invalid = cli("replay", trace, "--agent", "examples.ticket_agent:run")
            self.assertEqual(invalid.returncode, 2)
            self.assertIn("Expected a version 1 trace", invalid.stderr)


if __name__ == "__main__":
    unittest.main()
