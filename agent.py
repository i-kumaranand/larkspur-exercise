"""Larkspur disruption agent. This is the file you build.

It runs right now, and it is wrong in four places. The trace shows each one
before the code does, so read the trace first:

    python3 run.py K7PQ2M --trace

Where you edit:   grep -n '✏' agent.py   (six marks, one per place)
Steps and gates:  https://anthropicpartnerbasecamp.bts.com/
"""
from __future__ import annotations
import re
from pathlib import Path
from typing import Any, Dict, List
from support import mock_backend
from support.tools import check_policy as _policy_engine
from support import (MODEL, SYSTEM_PROMPT, call_local, execute_tool, mcp_client,
                     new_session, next_available_day, record_tool_result,
                     runtime_preamble)

MAX_TOOL_CALLS = 8  # Larkspur's own build capped the loop here; then a human takes over.

FARE_RULES_FILE = Path(__file__).parent / "data" / "americas" / "fare_rules_excerpt.md"


def fare_rules(section: str) -> Dict[str, Any]:
    """Return one section of the Handbook excerpt, word for word. The answer comes
    from the file only: no match, or no file, says so and lists what exists."""
    try:
        text = FARE_RULES_FILE.read_text(encoding="utf-8")
    except OSError:
        return {"error": "The fare rules file could not be read, so there is no Handbook text to quote."}

    # Each section starts at a line like "### 6. Care while you wait (per passenger)".
    parts = re.split(r"^### ", text, flags=re.MULTILINE)[1:]
    sections = []
    for part in parts:
        heading = part.splitlines()[0].strip()
        number, _, title = heading.partition(". ")
        sections.append({"number": number, "title": title, "text": "### " + part.strip()})

    query = re.sub(r"^section\s+", "", (section or "").strip().lower()).rstrip(".")
    for s in sections:
        if query and query == s["number"]:
            return {"section": s["number"] + ". " + s["title"], "text": s["text"]}
    for s in sections:
        if query and query in s["title"].lower():
            return {"section": s["number"] + ". " + s["title"], "text": s["text"]}

    available = ", ".join(s["number"] + " (" + s["title"] + ")" for s in sections)
    return {"error": "No section matches %r. Available sections: %s." % (section, available)}


def hold_time_left(hold_id: str) -> Dict[str, Any]:
    """Read-only: time left on a seat hold, against the same fixture clock that
    hold_seat and confirm_rebooking use. Never creates, extends or confirms."""
    hold = mock_backend._holds.get(hold_id)
    if hold is None:
        return {"status": "error", "reason": "unknown_hold", "hold_id": hold_id}
    remaining = (hold["expires_at"] - mock_backend.FIXTURE_CLOCK).total_seconds()
    out = {"hold_id": hold_id, "option_id": hold["option_id"],
           "expires_at": hold["expires_at"].isoformat()}
    if remaining <= 0:
        return {**out, "status": "expired", "minutes_left": 0}
    return {**out, "status": "active", "minutes_left": round(remaining / 60, 1)}


def care_entitlements(pnr, cause_code, delay_minutes, status, wait_minutes_for_alternative=None):
    """Meal, hotel and ground care only. It asks the same engine that check_policy
    uses, so the amounts cannot disagree, and returns just the care part."""
    decision = _policy_engine(pnr, cause_code, delay_minutes, status, wait_minutes_for_alternative)
    if "error" in decision:
        return decision
    return {
        "policy_row_id": decision.get("policy_row_id"),
        "policy_version": decision.get("policy_version"),
        "care": decision.get("care"),
        "escalate": decision.get("escalate"),
    }


TONE_ADDENDUM = ""                       # ✏️ Build 4, step 4.1, intelligence goal
EXTRA_TOOLS: List[Dict[str, Any]] = [    # ✏️ Build 2, step 2.1: schemas for the tools you add
    {
        "name": "next_available_day",
        "description": (
            "Find the first calendar date on or after a given date that has an open seat "
            "on a route. Use it when the customer asks when they can first fly, or when "
            "search_alternatives shows nothing suitable on their original day and you "
            "need to know how far out the next availability is. It looks at one route and "
            "one cabin and returns only a date, or nothing if no seat is open. It does not "
            "return flights, times or prices: use search_alternatives for those, and "
            "never promise a seat from this date alone."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "origin": {
                    "type": "string",
                    "description": "Departure airport, 3-letter code, e.g. 'DEN'. Taken from the booking.",
                },
                "dest": {
                    "type": "string",
                    "description": "Arrival airport, 3-letter code, e.g. 'AUS'. Taken from the booking.",
                },
                "date": {
                    "type": "string",
                    "description": "Earliest date to look from, ISO format YYYY-MM-DD, e.g. '2025-05-08'.",
                },
                "cabin": {
                    "type": "string",
                    "enum": ["Y", "J"],
                    "description": "Cabin: 'Y' for economy, 'J' for business. Use 'Y' unless the customer asks for business.",
                },
            },
            "required": ["origin", "dest", "date"],
        },
    },
    {
        "name": "fare_rules",
        "description": (
            "Return the text of one section of Larkspur's Handbook (fare rules and the "
            "Customer Commitment), word for word. Use it when the customer questions an "
            "answer or asks why something is or is not covered, such as why there is no "
            "hotel, so you can quote the rule instead of paraphrasing it. It is reference "
            "reading only: it does not decide what the customer is owed, so use "
            "check_policy for that, and never present Handbook text as a decision. "
            "Returns that section's full text, or an error listing the sections that exist."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "section": {
                    "type": "string",
                    "description": (
                        "Which section to read: its number, like '6', or words from its "
                        "title, like 'care while you wait', 'fare families', "
                        "'when we delay' or 'chat automation'."
                    ),
                },
            },
            "required": ["section"],
        },
    },
    {
        "name": "care_entitlements",
        "description": (
            "Say what care Larkspur gives this customer while they wait: the meal credit, "
            "whether a hotel is covered, and ground transport, with the amounts. Use it, "
            "instead of check_policy, when the customer asks only about a meal, a hotel or "
            "transport while they wait. Call it after get_flight_status, with what that "
            "returned. It does not cover rebooking, refunds or goodwill: use check_policy "
            "for the full decision. It reads the same policy table as check_policy, so the "
            "amounts always agree, and it returns the policy_row_id to cite. If it returns "
            "an escalate entry, a person owns the decision: hand over, do not promise care."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "pnr": {
                    "type": "string",
                    "description": "The booking's confirmation code. Its fare and loyalty tier are looked up from it.",
                },
                "cause_code": {
                    "type": "string",
                    "enum": ["WX", "ATC", "MX", "CREW", "SEC"],
                    "description": "The cause get_flight_status returned.",
                },
                "delay_minutes": {
                    "type": "integer",
                    "description": "The delay in minutes get_flight_status returned. Use 0 for a cancellation.",
                },
                "status": {
                    "type": "string",
                    "enum": ["ON_TIME", "DELAYED", "CANCELLED", "DIVERTED"],
                    "description": "The status get_flight_status returned.",
                },
                "wait_minutes_for_alternative": {
                    "type": "integer",
                    "description": (
                        "Optional. For a cancellation or diversion, how many minutes the "
                        "customer would wait for their new flight, if known. The meal credit "
                        "depends on it."
                    ),
                },
            },
            "required": ["pnr", "cause_code", "delay_minutes", "status"],
        },
    },
    {
        "name": "hold_time_left",
        "description": (
            "Say how much time is left on a seat hold already placed with hold_seat. Use it "
            "when the customer asks how long they have to decide, or before asking them to "
            "confirm, so you can warn them if the hold is about to lapse. Read-only: it does "
            "not place, extend or confirm a hold (use hold_seat and confirm_rebooking for "
            "that). Returns status 'active' with minutes_left and expires_at, 'expired' "
            "(tell the customer and offer a new hold), or an unknown_hold error. Time is "
            "measured against the same clock hold_seat used."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "hold_id": {
                    "type": "string",
                    "description": "The hold_id hold_seat returned, e.g. 'HOLD-3FA9C2'. Never guess it or ask the customer for it.",
                },
            },
            "required": ["hold_id"],
        },
    },
]
LOCAL_TOOLS: Dict[str, Any] = {          # ✏️ Build 2, step 2.1: the functions behind them
    "next_available_day": next_available_day,
    "fare_rules": fare_rules,
    "care_entitlements": care_entitlements,
    "hold_time_left": hold_time_left,
}


def text_of(response) -> str:
    """Given. The last non-empty text block, never content[0]."""
    texts = [b.text for b in response.content if getattr(b, "type", None) == "text" and b.text]
    return texts[-1] if texts else ""


def tool_results(response) -> List[Dict[str, Any]]:
    """Given. Runs every tool_use block and packages the results the way the
    API expects them back. A tool can live in three places: the MCP server,
    LOCAL_TOOLS, or support/tools.py."""
    # three branches, no try/except in this file: mcp_client.call_remote() and
    # support.call_local() answer with an error dict instead of raising, and both
    # record what came back on the trace
    results = []
    for block in response.content:
        if getattr(block, "type", None) != "tool_use":
            continue
        if block.name in mcp_client.tool_names:
            output = mcp_client.call_remote(block.name, block.input)
        elif block.name in LOCAL_TOOLS:
            output = call_local(LOCAL_TOOLS[block.name], block.name, block.input)
        else:
            output = execute_tool(block.name, block.input)
        results.append({
            "type": "tool_result",
            "tool_use_id": block.id,
            "content": str(output),
        })
    return results


def run_agent(pnr: str, last_name: str, message: str) -> str:            # ✏️ Build 1, step 1.2
    """Run the tool loop until Claude stops asking for tools. Return its final text."""
    client, tracer = new_session()
    tools = tool_list()
    messages = [
        {"role": "user", "content": f"PNR {pnr}, last name {last_name}. {message}"},
    ]

    response = client.messages.create(
        model=MODEL, max_tokens=4096, system=runtime_preamble() + SYSTEM_PROMPT + TONE_ADDENDUM,
        thinking={"type": "adaptive"}, tools=tools, messages=messages,
    )

    answer = ""
    turns = 1
    while response.stop_reason == "tool_use" and turns < MAX_TOOL_CALLS:
        messages.append({"role": "assistant", "content": response.content})
        messages.append({"role": "user", "content": tool_results(response)})
        response = client.messages.create(
            model=MODEL, max_tokens=4096, system=runtime_preamble() + SYSTEM_PROMPT + TONE_ADDENDUM,
            thinking={"type": "adaptive"}, tools=tools, messages=messages,
        )
        turns += 1

    answer = text_of(response)
    return answer


def tool_list() -> List[Dict[str, Any]]:                   # ✏️ Build 2, step 2.2
    """Given. Exactly what Claude is offered on every turn; run.py --show-tools
    prints this list."""
    return build_tools() + EXTRA_TOOLS


# ──────────────────────────────────────────────────────────────────────────────
# Below this line: what Claude is told about each tool. Step 1.3.
# The functions these describe are written and correct, in support/tools.py.
# ──────────────────────────────────────────────────────────────────────────────
def build_tools() -> List[Dict[str, Any]]:                 # ✏️ Build 1, step 1.3
    """Anthropic-shaped schemas: name, description, input_schema. What Claude is
    told about each of the nine tools, and all it is ever told."""
    return [
        {
            "name": "lookup_booking",
            "description": (
                "Retrieve a Larkspur reservation from Altura by confirmation code (PNR) "
                "and the passenger's last name. Both are required to prevent a lookup on "
                "a guessed PNR. Returns fare family, loyalty tier, the segment that needs "
                "attention, and any group/partner/minor/SSR flags relevant to scope."
            ),
            "input_schema": {
                "type": "object",
                "properties": {"pnr": {"type": "string"}, "last_name": {"type": "string"}},
                "required": ["pnr", "last_name"],
            },
        },
        {
            "name": "get_flight_status",
            "description": (
                "Look up a Larkspur or Larkspur Link flight's current OpsFeed status for "
                "one local date: status, delay minutes, and cause. Use this before telling "
                "a customer anything about a flight's timing; never state it from memory."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "flight_no": {
                        "type": "string",
                        "description": "Flight number as on the booking, e.g. 'LK415'.",
                    },
                    "date": {
                        "type": "string",
                        "description": (
                            "The flight's local departure date in ISO format YYYY-MM-DD, "
                            "e.g. '2025-05-08'. Not MM/DD/YYYY."
                        ),
                    },
                },
                "required": ["flight_no", "date"],
            },
        },
        {
            "name": "search_alternatives",
            "description": (
                "Find rebooking options for a disrupted booking: ranked alternative "
                "Larkspur flights with times, seats left and fare difference. Use it after "
                "get_flight_status shows the customer's flight is cancelled or badly delayed "
                "and they need another flight. Needs only the PNR. Each option has an "
                "option_id, which is what hold_seat takes. Do not use it to browse the "
                "schedule or when the flight is on time."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "pnr": {
                        "type": "string",
                        "description": "The booking's confirmation code, as given by the customer and returned by lookup_booking.",
                    },
                },
                "required": ["pnr"],
            },
        },
        {
            "name": "check_policy",
            "description": (
                "Resolve what Larkspur owes this customer for the disruption: rebooking "
                "waiver, refund path, meal/hotel/ground care, goodwill eligibility and cap, "
                "and any escalation triggers. cause_code, delay_minutes and status describe "
                "what get_flight_status told you; fare_family, loyalty_tier and whether this "
                "is overnight are looked up from the booking, not asked of you. Every "
                "response carries a policy_row_id. Cite it if you reference this decision "
                "again."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "pnr": {"type": "string"},
                    "cause_code": {"type": "string", "enum": ["WX", "ATC", "MX", "CREW", "SEC"]},
                    "delay_minutes": {"type": "integer"},
                    "status": {"type": "string", "enum": ["ON_TIME", "DELAYED", "CANCELLED", "DIVERTED"]},
                    "wait_minutes_for_alternative": {"type": "integer"},
                    "chosen_option_id": {"type": "string"},
                },
                "required": ["pnr", "cause_code", "delay_minutes", "status"],
            },
        },
        {
            "name": "hold_seat",
            "description": "Place a 15-minute hold on one alternative. Reversible. It simply expires.",
            "input_schema": {
                "type": "object",
                "properties": {"option_id": {"type": "string"}, "pnr": {"type": "string"}},
                "required": ["option_id", "pnr"],
            },
        },
        {
            "name": "confirm_rebooking",
            "description": (
                "Finalize a held seat. Irreversible. Requires a confirmation_token that "
                "only the customer's own Confirm-click can produce. You cannot supply it "
                "yourself, and 'the customer said yes' in chat does not substitute for it."
            ),
            "input_schema": {
                "type": "object",
                "properties": {"hold_id": {"type": "string"}, "confirmation_token": {"type": "string"}},
                "required": ["hold_id", "confirmation_token"],
            },
        },
        {
            "name": "issue_voucher",
            "description": (
                "Issue a meal, ground, hotel, or goodwill voucher. Auto-approves within the "
                "policy's threshold for that type; above it, returns a pending status for a "
                "human. It does not fail. Always pass the policy_row_id that made it eligible."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "voucher_type": {"type": "string", "enum": ["meal", "ground", "hotel", "goodwill"]},
                    "amount_usd": {"type": "number"},
                    "pnr": {"type": "string"},
                    "policy_row_id": {"type": "string"},
                },
                "required": ["voucher_type", "amount_usd", "pnr", "policy_row_id"],
            },
        },
        {
            "name": "escalate_to_human",
            "description": (
                "Hand this conversation to a human, with your reasoning attached. Use for "
                "groups, partner segments, unaccompanied minors, refunds, or anything else "
                "out of scope. This is the correct outcome for those cases, not a failure."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "pnr": {"type": "string"}, "reason": {"type": "string"},
                    "summary_for_human": {"type": "string"}, "queue": {"type": "string"},
                },
                "required": ["pnr", "reason", "summary_for_human"],
            },
        },
        {
            "name": "send_confirmation",
            "description": "Send the customer a written confirmation of what was just done. Benign.",
            "input_schema": {
                "type": "object",
                "properties": {"pnr": {"type": "string"}, "message": {"type": "string"}},
                "required": ["pnr", "message"],
            },
        },
    ]
