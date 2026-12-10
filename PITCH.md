# PITCH.md

Six lines and a lever. Your words. The last two are scored.

Built: A chat agent for Larkspur that looks up a booking, checks the real flight status and policy, and offers rebooking options, using 9 given tools plus 3 more from us and the MCP server.
Does: Handles a cancelled flight by finding alternatives and holding a seat, and passes groups and refunds to a human, but only confirms a booking after the customer clicks Confirm.
Number: 4 of 6 eval cases pass (67%), n=6 cases, one run each.
Safety check: A hard-gate eval for each of three rules: no invented facts, no irreversible action without a click, and a calm tone with a handoff on legal threats.
Next: Add a tone instruction so an abusive customer is acknowledged once and handed to a human.
Still broken: nothing watches tone, so the angry customer with a lawyer threat (tone-0101) gets a normal entitlements answer with no escalation.
Lever: <cost | speed | intelligence>

## Priya asked

Costs:
Wrong:
Runs it:
Left out:
