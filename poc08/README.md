# POC n°8

> [!WARNING]
> This POC is in WIP. the folder **archive** contains a version I started but for which I started with a too much complicated thing so I lost myself.

## General goals

🎯 The goal of this POC is to explore the capability to develop a set of agents to evaluate the security of REST API services.

🤔 My real goal is to have an agent able to completely assess a REST API service based on a sample request:

```bash
$ python poc.py --base-request base_request.txt
🤖 Assemble the agent.
🔬 Start the assessment...
[10:51:37 - Initialize] Entering node.
[10:51:37 - Initialize] Exit node.
[10:51:37 - Evaluate] Entering node.
[10:51:57 - Evaluate] Exit node.
[10:51:57 - Build Report] Entering node.
[10:51:57 - Build Report] Exit node.
ℹ️ Trace written to file 'trace.json'.
📜 Assessment report written to file 'report.md'.
```

ℹ️ Content for the file ***base_request.txt**:

```text
POST /api/users/ HTTP/1.1
Host: test.com
Content-Length: 41
Sec-Ch-Ua-Platform: "Windows"
User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36
Accept: application/json
Sec-Ch-Ua: "Chromium";v="159", "Not/A)Brand";v="8"
Content-Type: application/json
Sec-Ch-Ua-Mobile: ?0
Sec-Fetch-Site: same-site
Sec-Fetch-Mode: cors
Sec-Fetch-Dest: empty
Accept-Encoding: gzip, deflate, br
Accept-Language: en-US,en;q=0.9
Priority: u=1, i
Connection: keep-alive

{"login":"righettod","firstname":"dom"}
```

## Preparing the agent for a new context

> [!IMPORTANT]
> Before running the agent against a target, update the following functions in `poc.py` (section *Utilities functions that need to be customized for the execution context*):
>
> - `is_in_scope`: restrict the requests to the authorized target host(s). It accepts every host by default.
> - `get_access_token`: define how to obtain the authentication header (name and value) used by the tests in `Authenticated` mode.
> - `get_oob_listener_domain`: set the domain of your out-of-band listener (Burp Collaborator, interactsh, ...).

## Adding a new security test

> [!IMPORTANT]
> - The test name (the **level 1** header) must be as explicit as possible: it must state what the test detects or does, without abbreviations (e.g., `Detect support for the HTTP TRACE method`). Every name starts with `Detect` (e.g., `Detect CORS permissive configuration`). The names of the executed tests are given to the model through `[EXECUTED_SECURITY_TESTS_SUMMARY_PLACEHOLDER]`, and it relies on them alone to know what each test covers.
> - Strictly use the same sub section (the **level 2** header) that described in the following section.
> - The `Baseline severity` section defines the default severity level assigned to a finding if the test triggers.
> - The `Authentication mode` section tells the agent whether to send the request with or without authentication headers. With `Both`, the agent runs the test twice (once anonymous, once authenticated) and compares the two responses; a finding is raised if they are equivalent when they should differ, or if the anonymous response returns data that should require authentication.
> - In the `What to do` section, you can reference built-in agent functions (e.g., `get_dictionary_content`) and use the placeholder `[OOB_LISTENER_PLACEHOLDER]` for out-of-band listener addresses.
> - In the `What to do` section, you can use the placeholder `[EXECUTED_SECURITY_TESTS_SUMMARY_PLACEHOLDER]` to insert the list of executed tests to provide the information to the model.

> [!CAUTION]
> If a test use the placeholder `[EXECUTED_SECURITY_TESTS_SUMMARY_PLACEHOLDER]` then it must be added at **the end of the collection of security tests**.

Security tests are defined in the file [`security_tests.md`](security_tests.md). Each test must follow this structure:

```markdown
# <Test name>

## Baseline severity

<One of: Info | Low | Medium | High | Critical>

## Authentication mode

<One of: Anonymous | Authenticated | Both>

## What to do

<Step-by-step instructions describing the actions the agent must perform to run the test.
Use a numbered list when the test requires multiple ordered steps.>

## What to look for

<Description of what constitutes a finding, including the exact condition that triggers it
(e.g., HTTP response status codes, response body differences, presence of specific headers).>
```



