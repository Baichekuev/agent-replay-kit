"""Record and replay synchronous Python agents with JSON tool calls."""

import argparse
import importlib
import json
from pathlib import Path
import sys


class ReplayMismatch(Exception):
    """The agent's behavior differs from the recorded run."""


def _encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False)


def _snapshot(value):
    return json.loads(_encode(value))


def _reject_constant(value):
    raise ValueError(f"Invalid JSON constant: {value}")


def _read_json(path):
    with path.open(encoding="utf-8") as source:
        return json.load(source, parse_constant=_reject_constant)


def record(agent, agent_input, dispatch):
    """Capture the input, ordered tool calls and responses, and final output."""
    calls = []

    def call_tool(name, arguments):
        if not isinstance(name, str) or not name or not isinstance(arguments, dict):
            raise ValueError("Tool calls need a name and a JSON object of arguments")
        call = {"name": name, "arguments": _snapshot(arguments)}
        call["response"] = _snapshot(dispatch(name, arguments))
        calls.append(call)
        return _snapshot(call["response"])

    saved_input = _snapshot(agent_input)
    output = agent(_snapshot(saved_input), call_tool)
    return {"version": 1, "input": saved_input, "calls": calls, "output": _snapshot(output)}


def _validate(trace):
    if not isinstance(trace, dict) or type(trace.get("version")) is not int or trace["version"] != 1:
        raise ValueError("Expected a version 1 trace")
    if "input" not in trace or "output" not in trace or not isinstance(trace.get("calls"), list):
        raise ValueError("Trace needs input, output, and a calls array")
    for index, call in enumerate(trace["calls"], start=1):
        if (not isinstance(call, dict) or not isinstance(call.get("name"), str)
                or not call["name"] or not isinstance(call.get("arguments"), dict)
                or "response" not in call):
            raise ValueError(f"Invalid recorded tool call {index}")
    _encode(trace)


def replay(agent, trace):
    """Run the agent with saved tool responses and compare its behavior."""
    _validate(trace)
    calls = trace["calls"]
    position = 0
    mismatch = None

    def call_tool(name, arguments):
        nonlocal position, mismatch
        if mismatch is not None:
            raise mismatch
        actual = _encode({"name": name, "arguments": arguments})
        if position == len(calls):
            mismatch = ReplayMismatch(f"Unexpected call {position + 1}: {actual}")
            raise mismatch
        call = calls[position]
        expected = _encode({"name": call["name"], "arguments": call["arguments"]})
        if actual != expected:
            mismatch = ReplayMismatch(
                f"Call {position + 1} differs\n  expected {expected}\n  actual   {actual}"
            )
            raise mismatch
        position += 1
        return _snapshot(call["response"])

    try:
        output = agent(_snapshot(trace["input"]), call_tool)
    except Exception:
        if mismatch is not None:
            raise mismatch from None
        raise
    if mismatch is not None:
        raise mismatch
    if position < len(calls):
        raise ReplayMismatch(f"Missing call {position + 1}: {calls[position]['name']}")
    expected_output = _encode(trace["output"])
    actual_output = _encode(output)
    if actual_output != expected_output:
        raise ReplayMismatch(
            f"Final output differs\n  expected {expected_output}\n  actual   {actual_output}"
        )
    return output


def _load_callable(reference):
    module, separator, attribute = reference.partition(":")
    if not separator or not module or not attribute:
        raise ValueError(f"Expected module:callable, got {reference!r}")
    target = getattr(importlib.import_module(module), attribute)
    if not callable(target):
        raise ValueError(f"{reference!r} is not callable")
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    record_parser = commands.add_parser("record", help="write a new baseline trace")
    record_parser.add_argument("trace", type=Path)
    record_parser.add_argument("--agent", required=True, metavar="MODULE:CALLABLE")
    record_parser.add_argument("--tools", required=True, metavar="MODULE:CALLABLE")
    record_parser.add_argument("--input", type=Path, required=True)
    replay_parser = commands.add_parser("replay", help="check an agent against a baseline")
    replay_parser.add_argument("trace", type=Path)
    replay_parser.add_argument("--agent", required=True, metavar="MODULE:CALLABLE")
    args = parser.parse_args(argv)

    try:
        if args.command == "record":
            if args.trace.exists():
                raise FileExistsError(f"Trace already exists: {args.trace}")
            trace = record(_load_callable(args.agent), _read_json(args.input), _load_callable(args.tools))
            payload = json.dumps(trace, indent=2, ensure_ascii=True, allow_nan=False)
            with args.trace.open("x", encoding="utf-8") as destination:
                destination.write(payload + "\n")
            print(f"RECORDED {len(trace['calls'])} tool calls to {args.trace}")
        else:
            trace = _read_json(args.trace)
            replay(_load_callable(args.agent), trace)
            print(f"PASS {len(trace['calls'])} tool calls and final output matched")
    except ReplayMismatch as error:
        print(f"FAIL {error}", file=sys.stderr)
        return 1
    except Exception as error:
        print(f"ERROR {type(error).__name__}: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
