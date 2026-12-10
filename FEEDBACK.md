# Client review: Larkspur disruption-care agent

**To:** Room 7  
**From:** Larkspur client review agent, on behalf of Priya Raghavan  
**Re:** the disruption-care agent you walked us through in our last session  
**Generated:** 2026-12-10 05:06

## Priya's note

> Our vendor says we should just be using your best model.
>
> Why aren't we?
>
> Priya Raghavan, Larkspur Airlines

She sent that before this session opened. She means it. A vendor told her to buy
the biggest model, and she has a number to defend upstairs. Her four questions from
day one are still open. Naming a model answers none of them.

## Still open from day one

| Her question | What she means by it |
| --- | --- |
| **What it costs** | Per resolved contact, against the $6.90 a human contact costs us. |
| **When it is wrong** | The first untrue thing it says, and what happens after that. |
| **Who runs it** | In June, after you have left. |
| **What you left out** | The scope you cut, and why. |

## What the review agent found

Larkspur pointed a review agent at your repository. It read the
code. It did not run your agent, and the only file it changed is this one. Each
item below names the file and the line it is about.

**1. agent.py run_agent: the diff moves answer = text_of(response) out of the loop, so the reply is the final turn's text only.**

The shipped loop set answer inside the while block and appended only text_of(response) as the assistant message. Your diff appends response.content instead, and takes answer from the last response after the loop exits. That is the loop fix the tool_use stop condition needs, and it lets you claim the agent keeps going past turn one. The committed wire run does not show it: readout-trace.json records 2 API turns and 1 tool call, lookup_booking only.

Run python3 run.py --all --trace and paste the totals footer, so the repo holds a run with more than one tool called.

**2. agent.py build_tools(): search_alternatives went from the description "search" to 395 characters, and get_flight_status now says YYYY-MM-DD.**

The diff replaces the 6-character description with one naming when to call it, that it needs only the PNR, and that option_id is what hold_seat takes. It also rewrites the date field from MM/DD/YYYY to ISO with the line "Not MM/DD/YYYY." Both are model-independent fixes. hold_seat is 73 characters and send_confirmation is 71, and the diff leaves both untouched.

Run python3 run.py --show-tools and paste the hold_seat and send_confirmation entries, with your decision on whether they need more than one sentence.

**3. agent.py EXTRA_TOOLS: you added care_entitlements and hold_time_left, and the static scan finds no use of either in the committed trace.**

Both have LOCAL_TOOLS executors, and care_entitlements calls the same _policy_engine that check_policy uses, so the amounts cannot diverge. The scan shows 11 schemas where the pack ships 9, so every turn now carries two more descriptions of 617 and 512 characters. readout-trace.json shows 2519 input tokens for a run that called only lookup_booking, and nothing says what those two tools added to it.

Run python3 run.py --tool-tax and paste its output, so the cost of the two extra schemas has a number.

**4. agent.py: the vendor's model question has no measurement under it, since no bench run or eval case exists in this repo.**

There is no evals/cases.json. The one committed wire run in readout-trace.json shows 85 output tokens, 4.6s wall clock, and prompt caching at 0 read and 0 written, with no cache_control anywhere in agent.py. Thinking is requested as adaptive in both create calls and the trace reports thinking seen on the wire: False, so the build never exercised it. A larger model would change none of these three numbers.

Run python3 bench.py --label before --stage 1 --runs 3, then after your next change run the same with --label after, and paste the python3 bench.py --compare before after output.

**5. readout.html banks gates 1.4 and 2.1 only, and PITCH.md is blank, so the 2.2 and later claims have no artifact.**

The evidence block lists "gates banked: 1.4, 2.1" under Kumar Anand. Your diff adds mcp_client.tools() to tool_list(), which is the step 2.2 change, and no gate for it is banked. TONE_ADDENDUM is still 0 characters.

Run python3 verify.py 2.2 and paste the result, then re-run python3 readout.py so the banked gates match the diff.

## Your four answers

The four lines under `## Priya asked` in your PITCH.md are still empty. They
are one line each and they are not a coding job: cost, what happens when it is
wrong, who runs it in June, and what you left out. Whoever on your side is not
editing agent.py is the right person to write them, and they are the four
things I will ask about first.

## Before our next meeting

> Before our next meeting, tell me: which model should we be on, and how will you prove it is the right call?
>
> Priya Raghavan, Larkspur Airlines

Bring two things. A recommendation, and the measurement behind it. If the model is
not the problem, say so, and bring the number that shows it.

## What this review read

- `agent.py (380 lines)`
- `PITCH.md`
- `TEAM.md`
- `readout-trace.json`
- `readout.html (evidence block)`
- given files that differ from the shipped pack: `verify.py`, `eval_harness.py`, `bench.py`, `readout.py`, `setup.py`, `pod_sync.py`, `run.py`, `review.py`, `support/__init__.py`, `support/client.py`, `support/data.py`, `support/models.py`, `support/tools.py`, `support/trace.py`, `support/offline.py`, `support/mock_backend.py`, `support/mcp_client.py`, `support/mcp_server.py`, `support/mcp_selftest.py`, `support/access.py`, `support/keyscan.py`, `support/review.py`

Reviewer: `claude-sonnet-5-5`. Static read only: nothing in this repository was executed, and nothing was modified except this file. Larkspur Airlines is a fictional training scenario. Confidential, do not distribute.
