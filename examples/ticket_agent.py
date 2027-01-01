"""A deterministic agent that routes a support ticket using two tools."""


def dispatch(name, arguments):
    fixtures = {
        "get_ticket": {"subject": "Invoice discrepancy", "account_id": "ACME"},
        "get_account": {"plan": "enterprise"},
    }
    return fixtures[name]


def _route(agent_input, call_tool, priority_queue):
    ticket = call_tool("get_ticket", {"id": agent_input["ticket_id"]})
    account = call_tool("get_account", {"id": ticket["account_id"]})
    queue = priority_queue if account["plan"] == "enterprise" else "billing"
    return {"ticket_id": agent_input["ticket_id"], "queue": queue}


def run(agent_input, call_tool):
    return _route(agent_input, call_tool, "priority-billing")


def changed(agent_input, call_tool):
    ticket = call_tool("get_ticket", {"id": agent_input["ticket_id"]})
    account = call_tool("get_account", {"id": ticket["account_id"].lower()})
    return {"ticket_id": agent_input["ticket_id"], "queue": account["plan"]}
