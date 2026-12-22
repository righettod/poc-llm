# CLAUDE.md

POC n°8: a LangGraph agent (`poc.py`, single script) that assesses one REST API service, described by a sample HTTP request, against the security tests defined in `security_tests.md`. See `README.md` for the goal, usage and the test template; this file only records what is not obvious from the code.

## Ground rules

- `poc.py` is the only live code. **Ignore `archive/`**: it is an abandoned, over-complicated attempt, not a reference.
- Run: `python poc.py --base-request base_request.txt` (`--debug`, `--debug-agent`, `--skip-security-tests-without-findings` also exist). Outputs `trace.json` and `report.md`.
- Console progress lines use `\r\x1b[2K` to clear the whole line. Do not go back to space padding.

## Security tests (`security_tests.md`)

### Parser constraints (`load_security_tests` in `poc.py`)

- One **H1 (`# `)** = one test. The H1 text is the test name; the ID is derived from it (non-alphanumerics become `-`). Punctuation is fine.
- The test name must be **as explicit as possible**: say what the test detects or does, without abbreviations (e.g. `Detect support for the HTTP TRACE method`, not `TRACE`). Every name starts with `Detect` (e.g. `Detect CORS permissive configuration`). Besides display, the names of the executed tests are given to the model through `[EXECUTED_SECURITY_TESTS_SUMMARY_PLACEHOLDER]`, and the final test relies on them alone to avoid repeating a test already executed.
- The four **H2** sections are looked up by exact title (case-insensitive): `Baseline severity`, `Authentication mode`, `What to do`, `What to look for`. A misspelled H2 does not fail: the field silently becomes empty, and severity falls back to `info` and auth mode to `authenticated`. Check the spelling.
- Do not use H1 or H2 headings inside a section body.
- Severity values are lowercase-compared; auth mode is `Authenticated`, `Anonymous` or `Both`. `Both` runs the test twice (anonymous, then authenticated) and compares the responses (see the agent prompt in `poc.py`).
- In `What to do` you may call agent functions by name (e.g. `get_dictionary_content`) and use `[OOB_LISTENER_PLACEHOLDER]`.

### How authentication is applied

- `Authentication mode` is **not enforced by code**. It is part of the test text given to the model, and the system prompt (rule 4 in `poc.py`) tells the model how to read it.
- For each request, the **model** decides via the `send_as_authenticated` parameter of `send_http_request` (default `False` = anonymous). The code only reacts to that flag: when true, it injects the header returned by `get_access_token()`. The result records what was really used (`auth_mode_used`).
- `Both` therefore means the model is *asked* to run the test twice (anonymous, then authenticated) and compare. The code does not run it twice.
- Consequence for test writing: if a test depends on a specific mode, say it clearly in `What to do`, and do not assume the code guarantees it. A model that omits the flag silently sends an anonymous request.

### Each test runs in its own, isolated agent context

The model does not know the other tests or their results. Consequences:

- A test must be fully self-contained: say exactly what to send and exactly what to conclude.
- Cross-test links go through the **target's state**, using a fixed marker string. Example: `Detect acceptance of an XSS payload` plants the marker; `Detect storage of an XSS payload` looks for the same marker in a response, possibly planted by an earlier run on another service. Both tests hardcode the same string, so **change them together**. The second one only triggers if the write services were assessed first.

### Conventions for writing or changing a test

- **Terminology:** always say "service" for an API service / API endpoint (never "endpoint") in `security_tests.md` and in the docs.

- Give **concrete mutations**, not intentions ("remove the closing `}`", "replace numeric values with `invalid`"), so the agent behaves the same on every run. Cover requests with no body (GET) when relevant.
- Conclude from **observable signals**: list indicators or examples, and say what is not a finding (e.g. a generic error message is not a stack trace).
- **Compare with the baseline response** when the same signal could already be present or when the server could ignore the change (default version, echoed value).
- Judge acceptance by status code when the server may not echo the data back (any 2xx), and do not require more than the test can see.
- Choose the baseline severity for the worst realistic case; `Info` for capability detection, `Low` for disclosure or acceptance, higher only when exploitation is evident.
- Mind side effects: tests replay the baseline request, which may create or modify data for non-GET methods.
- Keep the file and the README template consistent when the structure changes.

## Editing `poc.py`

- Agent tools are `@tool` functions (`send_http_request`, `get_dictionary_content`, `get_oshp_http_response_headers_disclosing_technical_information`). Adding a test that needs new data usually means adding a tool, then referencing it by name in `What to do`.
- `send_http_request` checks `is_in_scope(host)` before sending anything and aborts if it returns False. Keep that check when changing it.

### Context-specific functions (manual update before each assessment)

The section "Utilities functions that need to be customized for the execution context" at the top of `poc.py` holds three functions the user edits by hand for every target. They are deliberately not read from config or the environment.

- `is_in_scope(host)`: the scope guard. It returns `True` for every host by default, so **no scope is enforced until it is customized**.
- `get_access_token()`: returns the `(header_name, header_value)` injected for tests with `Authentication mode` set to `Authenticated`. This is where to implement how a token is obtained.
- `get_oob_listener_domain()`: the domain substituted for `[OOB_LISTENER_PLACEHOLDER]` in a test's `What to do` section.

Rules when working on `poc.py`:
- Do not turn these into generic or config-driven code on your own, and do not change their signatures. Other code calls them as they are.
- Their current values (token, OOB domain) are **dummy values used during development of the POC**. Keep them as they are unless asked.
- Planned: once the POC is stable, these functions will be extracted to a dedicated Python file. Until then they stay in `poc.py`, so do not move them preemptively.
- Before the first run against a real target, remind the user to review all three.
- Dependencies are in `requirements.txt` (httpx, langchain, langgraph, pydantic, rich).
