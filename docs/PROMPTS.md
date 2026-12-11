# Prompts

A record of the prompts used to build FinAlly with coding agents, in order.

## Planning: PLAN.md review (2026-11-28)

1. `/doc-review PLAN.md`

   > Review the documentation file in the planning folder called PLAN.md and add questions, clarifications or feedback to a new section at the end, along with any opportunities to simplify

2. > for the chart which one do you recommend?

3. > yes

   (Apply the charting recommendation to PLAN.md.)

4. > I've updated the comments at the end of PLAN.md with my feedback and removed the simplifications that I disagree with. Please now review the remaining issues, and incorporate the solutions throughout PLAN.md, letting me know any questions.

   ("Comments at the end of PLAN.md" refers to the temporary review section, since folded into Sections 5–13.)

5. > create PROMPTS.md and go ahead with the defaults

6. > review the file in the planning/PLAN.md and write your review in the planning/REVIEW.md file. Replace the review file that already exists.

7. > Are the items in High priority section in REVIEW.md resolved?

8. > yes

   (Apply the high- and medium-priority fixes from REVIEW.md to PLAN.md.)

## Planning: reviewer agent review (2026-11-29)

9. > User the reviewer agent to carry out a review

   (The `reviewer` agent wrote a new `planning/REVIEW.md`: 4 high-, 6 medium- and 8 low-priority items, plus notes on the pending non-PLAN changes.)

10. > yes apply the high and medium priority fixes to PLAN.md and record the all prompt to PROMPTS.md forwards

    (Applied REVIEW.md items 1–10 to PLAN.md; from now on every prompt is appended here.)

11. > commit all the changes and new files and afterwards you don't need to review the PROMPT.md file

    (Committed all pending changes on the `start` branch. From now on, reviews skip PROMPTS.md.)

## Docs: README (2026-11-29)

12. > please make a concise README.md for the projecty

    (Rewrote README.md: overview, status, features, stack, quick start, layout, doc links.)

## Environment: WSL2 check (2026-11-30)

13. > can you check whether the WSL2 is available in my computer

    (WSL2 is installed: default distro Ubuntu on version 2, plus docker-desktop.)

14. > do i need to install vs code in wsl if i want to develop project in the same way I am working?

    (No: keep VS Code on Windows and connect to Ubuntu with the WSL extension; install Claude Code inside WSL.)

15. > how to install those tools in ubuntu?

    (Gave Ubuntu install commands for git, uv/Python 3.12, Node 22 via nvm, Claude Code, and the Docker check.)

16. > how to install gh

    (Gave GitHub CLI install steps for Ubuntu/WSL (official apt repo) and Windows (winget), then `gh auth login`.)

17. > I installed gh but when I open another terminal in the vs code the command was not recognised. but when I open external terminal it worked what's the problem?

    (VS Code terminals inherit the PATH VS Code had at launch; fully restart VS Code or refresh PATH in the session.)

## Planning: market data research (2026-12-01)

18. > please carry out comprehensive research and write 3 documents to the planning directory.
    > Research the API from Massive(formerly Polygon.io) for retrieving realtime and end of day prices for multiple tickers.
    > Write documentation with code examples in MASSIVE_API.md.
    > Use that to design the unified Python API that we should use in this project for retrieving stock prices that uses the Massive API if MASSIVE_API_KEY is set otherwise use a simulator; document this in MARKET_INTERFACE.md.
    > Finally, document the approach for the simulator in MARKET_SIMULATOR.md.
    > This is the approach and code structure for simulating stock prices.

    (Wrote planning/MASSIVE_API.md, MARKET_INTERFACE.md and MARKET_SIMULATOR.md. Found that Massive's free tier has no snapshot endpoint and only end-of-day data, so the interface adds an end-of-day fallback mode.)

19. > please update the PLAN.md

    (Updated PLAN.md from the market data research: listed the three new docs in §4 and §6, corrected the free-tier note in §5, and rewrote the Massive section in §6 with the plan limits and the snapshot / end-of-day modes.)

20. > okay commit all the files

    (Committed all pending changes on the `start` branch, including the three market data docs.)

## Planning: market data design (2026-12-03)

21. > Please read all the documents in the planning directory. Then design the market data backend in detail.
    > Write a new document called MARKET_DATA_DESIGN.md that has code snippets and examples to implement all the market data functionality(unified API, simulator, Massive API)

    (Wrote planning/MARKET_DATA_DESIGN.md with full code for every market data module, validated against a 35-test suite before writing. Closes 12 gaps found in MARKET_INTERFACE.md.)

22. > I can't see the generated file in my repository dgkwon/finally

    (The file was on branch `claude/kind-feynman-e24pl3`, not `main`.)

23. > please create a pr

    (Opened dgkwon/finally#2 to merge the design doc into `main`.)

24. > please add the prompt to docs/PROMPTS.md whenever it is added

    (Added a UserPromptSubmit hook, `.claude/hooks/log-prompt.sh`, that appends every prompt here as the next numbered entry; backfilled prompts 21–24.)

25. > create a pr for this

    (dgkwon/finally#2 had already merged without the hook, so the hook goes in its own PR.)

## Build: market data backend (2026-12-03)

26. > Read all the documents in the planning directory, then build the complete Market Data backend in the backend directory.
    > This should include:
    >
    > 1. The Massive API interface
    > 2. The unified market data interface
    > 3. The market data simulator
    >    Include full unit tests

    (Built the `backend/` uv project from planning/MARKET_DATA_DESIGN.md: `app/market/` with the unified interface and price cache, the GBM simulator, the Massive client (snapshot and end-of-day modes) and the SSE stream, plus a minimal `app/main.py`. 83 unit tests pass; a live run streamed all 10 default tickers.)

## Review: market data backend (2026-12-04)

27. > Please read all the documentation in the planning folder.
    > The Market Data backend has been implemented with tests.
    > Please carry out a complehensive code reivew, run all tests, and write your conclusiond to a file MARKET_DATA_REVIEW.md in the planning folder.

    (Reviewed `backend/` against PLAN.md and the market data design docs; all 83 tests pass, with no flakes over 9 runs, and a live run streamed 10 tickers. Wrote planning/MARKET_DATA_REVIEW.md: approve, with 2 medium findings in the Massive client, 9 low and 4 docs.)

28. > create a pr and merge the changes

    (Committed `backend/`, planning/MARKET_DATA_REVIEW.md and this log on a branch, opened a PR and merged it.)

29. > fix the two medium issues from the review

    (M1: in EOD mode the poll loop retries after 60 s, not 1 h, until the end-of-day data has loaded. M2: `massive_api.py` raises `ValueError` for a wrong-shaped JSON reply, so `add_ticker` turns it into `MarketDataUnavailableError` (400) instead of a 500. Added tests for both.)

30. > create a pr in github

    (Committed the M1/M2 fixes on a branch and opened a PR; not merged.)

31. > please switch to main branch and pull

    (Switched to `main` and pulled.)

## Demo: market simulator terminal demo (2026-12-04)

32. > Please create a text based demo program that could be run in terminal under backend directory.
    > So it could prove that the market data simulator is working and able to generate market data.

    (Added `backend/market_demo.py`: runs the real `SimulatorSource` and `PriceCache`, draws a live price board with flashes and sparklines, then prints a summary and checks: every ticker priced and moving, about a third of tickers changing per tick, and same-sector returns correlating more than cross-sector ones. Options: `-s` seconds, `-t` tickers, `--seed`, `--plain`.)

33. > so how to run the demo program? show me the example command

    (Explained how to run `backend/market_demo.py`, with example commands.)

34. > Please document the demo program

    (Added a "Market simulator demo" section to `backend/README.md`: how to run it, the options, the board columns, the summary checks and what each one proves, and notes on short runs. Also made an invalid `-t` ticker a one-line error instead of a traceback, and dropped duplicate tickers.)

35. > it looks like that uv is not installed in my pc. how to install it?

    (Explained how to install `uv` on Windows.)

## Setup: VS Code Python extension terminal activation (2026-12-05)

36. > after installing python extension from micorsoft I got this when I open new terminal. what is this?
    >
    > PS C:\Courses\AI Coder Vibe Coder to Agentic Engineer\projects\finally> (Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned) ; (& "c:\Courses\AI Coder Vibe Coder to Agentic Engineer\projects\finally\backend\.venv\Scripts\Activate.ps1")
    > (finally-backend) PS C:\Courses\AI Coder Vibe Coder to Agentic Engineer\projects\finally>

    (Explained that the Python extension auto-activates the `backend/.venv` virtual environment in new terminals, and how to turn it off.)

37. > commit all chnages and open a pr and merge

    (Committed the market demo, its README section and the prompt log on a new branch, opened a pull request and merged it.)

## Setup: project plugin settings (2026-12-07)

38. > please commit the changes and open a pr and merge

    (Committed the `.claude/settings.json` change that clears the project's enabled plugins, and the prompt log, on a new branch, opened a pull request and merged it.)

## Docs: market data summary (2026-12-07)

39. > I moved market data related documents in planning directory to archive.
    > Please review the programs in backend/app/market and summarise it to MARKET_DATA_SUMMARY.md in planning directory.
    > This summary should include architecture, description of modules, key design decisions, test suite, demo app and Usage for Downstream Code.

    (Reviewed `backend/app/market`, its tests and the demo, ran the suite (95 passed), and wrote `planning/MARKET_DATA_SUMMARY.md`.)

40. > commit the changes and open a pr and merge it

    (Committed the archived market data docs, the new summary and the prompt log on a new branch, opened a pull request and merged it.)

41. > Please update the PLAN.md to reflect the changes and commit it, open a pr and merge it.

    (Updated `planning/PLAN.md`: the directory tree shows `MARKET_DATA_SUMMARY.md` and the `archive/` folder, Section 6 points to the summary and the archived docs, and the build order marks market data and the Massive client as done. Committed it on a new branch, opened a pull request and merged it.)

## Build: agent team for the rest of the platform (2026-12-09)

42. > Create an Agent team to complete the project as defined.
    > Team-members: a Frontend-engineer to work on frontend, a Backend API Engineer on the backend, a Database engineer to work on all DB related code, an LLM engineer on the LLM calls.
    > While all team-members should work on unit tests, there should be an integration tester team-member that builds and runs end-to-end Playwright tests when ready, reporting issues back to be fixed ty team-members.
    > Finally, a Devops engineer for the docker container and the scripts.

    (Wrote a team contract in `planning/TEAM.md` (module ownership and the internal Python interfaces between the DB, API and LLM layers) and launched six agents: frontend, backend API, database, LLM, DevOps and an integration tester.)

43. > Option 1, start the devops engineer again

    (Tried to restart the DevOps engineer; the auto-mode safety check blocked it a second time, so the Docker work is still open.)

44. > I just ran the docker engine. try the option 1 again

    (Docker Desktop was running (engine 29.9.3); the DevOps engineer started this time, to write and verify the Dockerfile, start/stop scripts and `.env.example`.)

45. > how to allow powershell in my permission settings?

    (Explained how to add a narrow allow rule for the two Windows scripts in `.claude/settings.local.json`, and the alternatives.)

46. > I created the file and allowed the permission.

    (Asked the DevOps engineer to run and verify the Windows start/stop scripts under the new allow rules.)

47. > yes

    (Removed the `finally-data` Docker volume holding the DevOps engineer's test trades, so the next start begins with a fresh $10,000 portfolio.)

48. > are we still waiting for the end-to-end test?

    (Checked the integration tester's Docker E2E run.)

49. > I'd like to test the app before commit. how can i test it?

    (Explained how to start the app with the Windows start script and what to try.)

50. > why do i need to run using powershell command? can i run using just the script like  scripts/start_windows.ps1?

    (Explained PowerShell's execution policy and how to run the script directly with `.\scripts\start_windows.ps1`.)

51. > I got this error when running .\scripts\start_windows.ps1 -Build

    (The Docker build failed: `frontend/lib/` was never committed because the root `.gitignore` Python rule `lib/` matched it, and a branch switch then deleted the files. Recovered them from the frontend agent's transcript, re-added the offline/online stream handling the tests expect, and anchored the rule to `/lib/`.)

52. > commit the changes and push it

    (Committed the restored `frontend/lib/` files, the `.gitignore` fix and the prompts log on `agent-teams`, and pushed.)
