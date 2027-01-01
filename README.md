# Agent Replay Kit

Run a Python agent against recorded tool responses and catch changes to its tool calls and final output. The included ticket-routing agent runs offline using Python's standard library. You only need Python 3.9 or newer.

## Try it

From the repository root, replay the checked-in example:

```sh
python3 -m agent_replay replay examples/baseline.json --agent examples.ticket_agent:run
```

Expected result: `PASS 2 tool calls and final output matched`.

Replay a version with an intentional regression:

```sh
python3 -m agent_replay replay examples/baseline.json --agent examples.ticket_agent:changed
```

The second call fails because the modified agent sends `acme` in place of `ACME`. The report shows the expected and actual tool names and arguments. Exit status is `0` for success, `1` for a replay mismatch, and `2` for an invalid trace, configuration error, or agent exception.

## Check your own agent

1. Expose a synchronous Python callable, such as `my_agent.run(agent_input, call_tool)`. Route tool calls through `call_tool(name, arguments)` with a string name and a JSON object of arguments. Return the final result as JSON-compatible data.
2. Provide an input JSON file and a dispatcher such as `my_tools.dispatch(name, arguments)`. During recording, the dispatcher returns each tool response. It can read local fixtures or invoke your tools.
3. Run these commands from a directory where `agent_replay`, the agent module, and the dispatcher module are importable:

   ```sh
   python3 -m agent_replay record local-baseline.json \
     --agent examples.ticket_agent:run \
     --tools examples.ticket_agent:dispatch \
     --input examples/input.json
   python3 -m agent_replay replay local-baseline.json --agent examples.ticket_agent:run
   ```

Use a new trace filename when capturing another baseline. During replay, each matching tool call receives its saved response and the dispatcher is never loaded. Added, missing, reordered, and changed calls fail the check. JSON object key order is ignored. The same comparison applies to the agent's final output.

The replay runner executes the agent module you provide. For an offline test, use a local agent or stub any model calls and other external dependencies inside your agent. This version supports synchronous agents and successful JSON tool responses. The trace stores input, arguments, responses, and output in plain text. Review traces before committing them and use fixtures without personal data or secrets.

## Development

```sh
python3 -m unittest discover -s tests -v
```

Released under the MIT license.
