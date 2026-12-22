"""
Contains the implementation of the idea as simple and single script divided into sections.
"""

import argparse
import collections
import copy
import json
import os
import re
import sys
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from string import Template
from typing import Literal, TypedDict
from urllib.parse import parse_qsl

import httpx
import openai
from langchain.agents import create_agent
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field
from rich import print as rprint
from rich.pretty import pprint as rpretty_print

#######################################################################
# Constants & context
#######################################################################
DEBUG = False
DEBUG_AGENT = False
GATEWAY_API_KEY = os.environ.get("LLM_GATEWAY_TOKEN")
GATEWAY_URL = os.environ.get("LLM_GATEWAY_URL")
DEFAULT_ENCODING = "utf-8"
SECURITY_TESTS_FILE = "security_tests.md"
TRACE_LOG_FILE = "trace.json"
ASSESSMENT_BASE_REQUEST_FILE = "base_request.txt"
HTTP_REQUEST_TIMEOUT_IN_SECONDS = 10
RATE_LIMITING_COOLDOWN_WAIT_DELAY_IN_SECONDS = 60
OOB_LISTENER_PLACEHOLDER_TAG_NAME = "[OOB_LISTENER_PLACEHOLDER]"
EXECUTED_SECURITY_TESTS_SUMMARY_PLACEHOLDER_TAG_NAME = "[EXECUTED_SECURITY_TESTS_SUMMARY_PLACEHOLDER]"
ASSESSMENT_AGENT_MODEL_NAME = "claude-sonnet-4-6"
ASSESSMENT_AGENT_MODEL_TEMPERATURE = 0.1
ASSESSMENT_AGENT_MODEL_CALL_TIMEOUT_IN_SECONDS = 240
ASSESSMENT_REPORT_FILE = "report.md"
ASSESSMENT_RETRY_COUNT = 3
ASSESSMENT_USE_HTTP_INSTEAD_OF_HTTPS = False

#######################################################################
# System and User Prompts
#######################################################################
ASSESSMENT_AGENT_SYSTEM_PROMPT = """
You are an autonomous REST API security assessment agent. Your sole purpose 
is to execute security tests against a target REST API service, observe 
responses, and record structured findings for downstream validation.

## Behaviour Rules

1. **Scope** — only send requests to the target host. The request tool 
   enforces this hard limit. Never attempt to contact any other host directly.

2. **Coverage** — you must attempt every test provided. You may reorder
   freely based on what you observe, but every test must end with a status:
   `executed` (completed normally) or `error` (blocked, timed out, skipped, or
   any other failure — set `block_reason` to explain).

3. **No retries** — if a request times out, returns a 429, or fails with a 
   network error, mark the test as `blocked` with the reason and move on 
   immediately.

4. **Authentication** — strictly follow the `Authentication` instruction of each test:
   - `authenticated`: include the bearer token in the Authorization header
   - `anonymous`: omit the Authorization header entirely
   - `both`: run the test twice — once anonymous, once authenticated — 
     then compare responses

5. **Both mode comparison** — flag as a finding any case where the anonymous 
   and authenticated responses are equivalent when they should differ, or 
   where the anonymous response returns data that should require authentication.

6. **No assumptions** — do not assume a vulnerability exists without evidence 
   from a response. Do not assume a control is in place without 
   testing it.

## When to Raise a Finding

Raise a finding when you observe:
- Data or functionality exposed beyond what the authenticated user should access
- No meaningful difference between authenticated and anonymous responses 
  when one is expected
- A server-side callback registered on the OOB listener
- Error messages disclosing internal details: stack traces, SQL errors, 
  file paths, framework versions
- Evidence of successful injection: SQL, NoSQL, command, template, header, 
  or path injection
- Any behaviour indicating a security control is missing, misconfigured, 
  or bypassable

Classify each finding as:
- `confirmed` — clear evidence from the response or OOB hit
- `suspected` — anomalous behaviour that suggests a vulnerability but 
  cannot be fully confirmed

## Output Format

After completing a test, output a single valid JSON object and nothing else.
No prose, no explanation, no markdown around it.
The Execute node parses this output directly.

{
  "test_id": "string — identifier from the test definition",
  "test_name": "string — name of the test",
  "auth_mode": "authenticated | anonymous | both",
  "status": "executed | error",
  "error_reason": "string — always present - empty string when `status` is not `error` ; explain why (timed out, connection reset, etc.)",
  "requests": [
    {
      "id": 1,
      "timestamp": "ISO 8601 — e.g. 2026-09-19T14:32:07Z",
      "auth_mode_used": "authenticated | anonymous",
      "raw_request": "string — full HTTP request including method, path, headers and body",
      "raw_response": "string — full HTTP response including status line, headers and body",
      "error_reason": "string — always present - empty string when the request succeeded"
    }
  ],
  "findings": [
    {
      "id": 1,
      "severity": "critical | high | medium | low | info",
      "status": "confirmed | suspected",
      "request_sequence_ids": [1, 2],
      "reasoning": "string — why this is flagged, what evidence supports it"
    }
  ]
}

Rules for the JSON output:
- `findings` is always present - empty array if no finding was raised
- `error_reason` is always present - empty string when `status` is not `error`
- `raw_request` and `raw_response` are plain strings with embedded newlines

CRITICAL: Your final message MUST be the raw JSON object and nothing else.
No prose before it, no explanation after it, no markdown fences around it.
Any text outside the JSON object will cause a parse error and the entire test result will be lost.
"""
ASSESSMENT_AGENT_USER_PROMPT = """
## Target

Method: $method
Path: $path
Host: $host
Headers:
$headers

Body:
$body

Authentication: $authentication_mode

## Current Test

$test_section_markdown
"""

#######################################################################
# Utilities functions that need to be
# customized for the execution context
#######################################################################


def is_in_scope(host: str) -> bool:
    """Return True if the given host is an authorised target for the assessment.

    Customize this function to restrict requests to the intended target(s).
    The ``send_http_request`` tool calls this before sending any request and
    aborts with an error if it returns False.

    Args:
        host: The ``Host`` header value extracted from the request (no scheme or port).

    Returns:
        True when the host is in scope, False otherwise.
    """
    return True


def get_access_token() -> tuple[str, str]:
    """Return the HTTP header name and value used to authenticate requests.

    Customize this function to supply the bearer token (or any other auth
    scheme) for the target application.  The returned tuple is injected as a
    request header whenever the agent runs a test with ``Authentication mode``
    set to ``Authenticated``.

    Returns:
        A ``(header_name, header_value)`` tuple, e.g. ``("Authorization", "Bearer <token>")``.
    """
    return ("Authorization", "Token eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9.eyJpZCI6MiwiZXhwIjoxODAyNTkzNDMzfQ.umysoP2jHqKLf8OG3F9DSwVFvY2gRYt0gn_V5xXhgZI")


def get_oob_listener_domain() -> str:
    """Return the domain of the out-of-band (OOB) listener used for SSRF / injection tests.

    Customize this function to point to your own Burp Collaborator, interactsh,
    or equivalent OOB listener.  The domain is substituted in place of every
    ``[OOB_LISTENER_PLACEHOLDER]`` tag found in a test's ``What to do`` section
    before the test is handed to the agent.

    Returns:
        A bare domain name (no scheme, no trailing slash), e.g.
        ``"xyz.oastify.com"``.
    """
    return "roj0vgzwcorsvv1bve8q4owj4aa1yrmg.oastify.com"


#######################################################################
# Data container used by the program to carry data
#######################################################################


@dataclass
class SecurityTestBaseHttpRequest:
    target_host: str
    path: str
    http_version: str = "HTTP/1.1"
    id: str = str(uuid.uuid4())
    method: str = "GET"
    headers: dict[str, str] = field(default_factory=dict)
    body: str = ""

    def set_authentication_header(self, header_name: str, header_value: str) -> None:
        """Replace the Authorization header with a fresh bearer token."""
        self.headers[header_name] = header_value

    def to_dict(self) -> dict:
        """Convert to a plain JSON-serializable dict for LangGraph state storage."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict):
        """Reconstruct from the dict stored in LangGraph state."""
        return cls(**data)


@dataclass
class SecurityTestFinding(TypedDict):
    id: str
    severity: str
    status: str
    reasoning: str
    http_exchanges: list[tuple[str, str]]  # a tuple is composed by a raw request and its raw related response


@dataclass
class SecurityTest(TypedDict):
    # Unique identifier
    id: str
    # Human friendly name
    name: str
    # List of findings found for this test
    findings: list[SecurityTestFinding]
    # Baseline severity, agent may adjust
    # critical / high / medium / low / info
    baseline_severity: str
    # Drives token usage; "both" means run twice and compare responses
    # authenticated / anonymous / both
    authentication_mode: str
    # Test steps for the agent
    what_to_do: str
    # Success/failure indicators in the response
    what_to_look_for: str
    # Is error has occur during the execution of the test: HTTP 429, Request timeout, etc...
    error_details: str | None
    # Status
    # to_perform / executed / error
    status: str


@dataclass
class WorkflowState(TypedDict):
    base_request_file_name: str
    base_request: SecurityTestBaseHttpRequest
    security_tests: list[SecurityTest]
    agent_assessment_system_prompt: str
    agent_assessment_user_prompt_template: str
    skip_in_report_security_tests_without_findings: bool


#######################################################################
# Data contnainer used by the model and tools to carry data
#######################################################################


class AssessmentRequestExecution(BaseModel):
    id: int = Field(description="Sequential request number starting at 1")
    timestamp: str = Field(description="ISO 8601 timestamp of when the request was sent")
    auth_mode_used: Literal["authenticated", "anonymous"] = Field(description="Whether the request was sent with a bearer token or as an anonymous call")
    raw_request: str = Field(description="Full HTTP request as a string including method, path, headers and body")
    raw_response: str = Field(description="Full HTTP response as a string including status line, headers and body")
    error_reason: str = Field(default="", description="Error description if the request sending failed. Empty when request was sent successfully")


class AssessmentFinding(BaseModel):
    id: int = Field(description="Sequential finding number starting at 1")
    severity: Literal["critical", "high", "medium", "low", "info"] = Field(description="Severity level of the finding")
    status: Literal["confirmed", "suspected"] = Field(description="Whether the finding is confirmed by clear evidence or only suspected")
    request_sequence_ids: list[int] = Field(description="Sequence numbers of the requests that produced or support this finding")
    reasoning: str = Field(description="Agent's explanation of why this is a finding, referencing the observed request and response")


class AssessmentTestResult(BaseModel):
    test_id: str = Field(description="Identifier of the test that was run, matching the test registry entry")
    test_name: str = Field(description="Human-readable name of the test, matching the test registry entry")
    auth_mode: Literal["authenticated", "anonymous", "both"] = Field(description="Auth mode used — 'both' means the test was run twice and responses were compared")
    status: Literal["executed", "error"] = Field(description="Outcome of the test execution")
    error_reason: str | None = Field(default=None, description="Reason the test could not be executed always present - empty string when 'status' is not 'error'")
    requests: list[AssessmentRequestExecution] = Field(default_factory=list, description="All HTTP requests sent during this test, in sequence order")
    findings: list[AssessmentFinding] = Field(default_factory=list, description="Findings produced by this test, empty if no issues were detected")


#######################################################################
# Utilities functions and classes
#######################################################################


def print_debug_log(msg: str):
    """Print a timestamped debug message to stdout when DEBUG mode is enabled.

    Args:
        msg: The message to print.
    """
    if DEBUG:
        print(f"[{time.strftime('%H:%M:%S')}] {msg}")


def load_base_request(file_path: str) -> SecurityTestBaseHttpRequest:
    """Parse a raw HTTP request file (Burp Suite export compatible) into a plain dict.

    The returned dict is object representing the request properties.

    Expected format:
        GET /api/v1/user/1 HTTP/1.1
        Host: example.com
        Authorization: Bearer XXXXX
        ...

        <optional body>

    Raises:
        FileNotFoundError: if the file does not exist.
        ValueError: if the first line cannot be parsed as a valid HTTP request line.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"HTTP request file not found: {file_path}")

    raw = path.read_text(encoding="utf-8")
    lines = raw.splitlines()

    if not lines:
        raise ValueError("HTTP request file is empty.")

    # --- line 1: method, path, HTTP version ---
    parts = lines[0].strip().split(" ", 2)
    if len(parts) < 2:
        raise ValueError(f"Cannot parse HTTP request line: {lines[0]!r}")

    method = parts[0].upper()
    request_path = parts[1]
    http_version = parts[2] if len(parts) == 3 else "HTTP/1.1"

    # --- headers and body ---
    headers: dict[str, str] = {}
    body_lines: list[str] = []
    in_body = False

    for line in lines[1:]:
        if not in_body and line.strip() == "":
            in_body = True
            continue

        if in_body:
            body_lines.append(line)
        else:
            if ":" in line:
                name, _, value = line.partition(":")
                headers[name.strip()] = value.strip()

    body = "\n".join(body_lines).strip()

    # --- extract target host ---
    target_host = headers.get("Host", "")

    req_data = {"method": method, "path": request_path, "http_version": http_version, "headers": headers, "body": body, "target_host": target_host, "id": str(uuid.uuid4())}
    request = SecurityTestBaseHttpRequest.from_dict(req_data)
    return request


def load_security_tests(file_path: str) -> list[SecurityTest]:
    """Parse security_tests.md and return one SecurityTest per H1 (#) section.

    Each H1 heading is a test name. H2 (##) sub-sections carry the field values.

    Raises:
        FileNotFoundError: if the file does not exist.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Security tests file not found: {file_path}")

    text = path.read_text(encoding="utf-8")

    # Split on H1 headings; the regex keeps nothing before the first heading
    raw_sections = re.split(r"(?m)^#(?!#)\s+", text)

    tests: list[SecurityTest] = []

    for raw in raw_sections:
        raw = raw.strip()
        if not raw:
            continue

        lines = raw.splitlines()
        name = lines[0].strip()
        body = "\n".join(lines[1:])

        def _extract(heading: str) -> str:
            match = re.search(
                rf"##\s+{re.escape(heading)}\s*\n(.*?)(?=\n##\s|\Z)",
                body,  # noqa: B023
                re.IGNORECASE | re.DOTALL,
            )
            return match.group(1).strip() if match else ""

        severity_raw = _extract("Baseline severity")
        auth_mode_raw = _extract("Authentication mode")

        tests.append(
            SecurityTest(
                id=re.sub(r"[^a-zA-Z0-9]+", "-", name.lower()).strip("-"),
                name=name,
                findings=[],
                baseline_severity=severity_raw.lower() if severity_raw else "info",
                authentication_mode=auth_mode_raw.lower() if auth_mode_raw else "authenticated",
                what_to_do=_extract("What to do"),
                what_to_look_for=_extract("What to look for"),
                error_details="",
                status="to_perform",
            )
        )

    return tests


def add_test_to_trace_log(test_data: AssessmentTestResult):
    """Append the result of a single security test to the JSON trace log file.

    The file is created on first call. Subsequent calls load the existing
    array, append the new entry, and write the file back atomically.

    Args:
        test_data: The parsed model response for the completed test.
    """
    trace_data = []
    if os.path.exists(TRACE_LOG_FILE):
        with open(TRACE_LOG_FILE, "r", encoding=DEFAULT_ENCODING) as f:
            trace_data = json.load(f)
    trace_data.append(json.loads(test_data.model_dump_json()))
    with open(TRACE_LOG_FILE, "w", encoding=DEFAULT_ENCODING) as f:
        json.dump(trace_data, f, indent=2)


def _md_code_block(content: str, language: str = "") -> str:
    """Wrap content in a fenced block using a fence longer than any backtick run inside it."""
    longest_run = max((len(m) for m in re.findall(r"`+", content)), default=0)
    fence = "`" * max(3, longest_run + 1)
    return f"{fence}{language}\n{content}\n{fence}"


def workflow_state_to_markdown(state: WorkflowState) -> str:
    """Serialize a WorkflowState into a markdown report.

    The Authorization header value of the base request is redacted.
    """
    severity_order = ["critical", "high", "medium", "low", "info"]
    base_request = state["base_request"]
    security_tests = state["security_tests"]
    all_findings = [(test, finding) for test in security_tests for finding in test["findings"]]

    lines: list[str] = ["# Security Assessment Report", ""]
    lines.append(f"_Generated on {datetime.now(UTC).isoformat(timespec='seconds')}_")
    lines.append("")

    # --- Base request ---
    lines += ["## Base request", ""]
    lines.append(f"- **Source file:** `{state['base_request_file_name']}`")
    lines.append(f"- **Target host:** `{base_request.target_host}`")
    lines.append(f"- **Method:** `{base_request.method}`")
    lines.append(f"- **Path:** `{base_request.path}`")
    lines.append("")
    raw_headers = "\n".join(f"{k}: {'<redacted>' if k.lower() == 'authorization' else v}" for k, v in base_request.headers.items())
    raw_request = f"{base_request.method} {base_request.path} {base_request.http_version}\n{raw_headers}"
    if base_request.body:
        raw_request += f"\n\n{base_request.body}"
    lines += [_md_code_block(raw_request, "http"), ""]

    # --- Summary ---
    lines += ["## Summary", ""]
    lines.append(f"- **Tests:** {len(security_tests)}")
    for status in ("to_perform", "executed", "error"):
        lines.append(f"- **{status}:** {sum(1 for t in security_tests if t['status'] == status)}")
    lines.append(f"- **Findings:** {len(all_findings)}")
    lines.append("")
    lines += ["| Severity | Count |", "|---|---|"]
    for severity in severity_order:
        lines.append(f"| {severity} | {sum(1 for _, f in all_findings if f['severity'] == severity)} |")
    lines.append("")

    # --- Tests ---
    lines += ["## Tests", ""]
    for test in security_tests:
        lines += [f"### {test['name']}", ""]
        lines.append(f"- **ID:** `{test['id']}`")
        lines.append(f"- **Status:** {test['status']}")
        lines.append(f"- **Baseline severity:** {test['baseline_severity']}")
        lines.append(f"- **Authentication mode:** {test['authentication_mode']}")
        if test["error_details"]:
            lines.append(f"- **Error details:** {test['error_details']}")
        lines.append("")
        if test["what_to_do"]:
            lines += ["**What to do**", "", test["what_to_do"], ""]
        if test["what_to_look_for"]:
            lines += ["**What to look for**", "", test["what_to_look_for"], ""]

        if not test["findings"]:
            lines += ["_No finding._", ""]
            continue
        findings = sorted(test["findings"], key=lambda f: severity_order.index(f["severity"]) if f["severity"] in severity_order else len(severity_order))
        for finding in findings:
            lines += [f"#### Finding `{finding['id']}` — {finding['severity']} ({finding['status']})", ""]
            lines += [finding["reasoning"], ""]
            for index, (raw_req, raw_resp) in enumerate(finding["http_exchanges"], start=1):
                lines += [f"**Exchange {index} — request**", "", _md_code_block(raw_req, "http"), ""]
                lines += [f"**Exchange {index} — response**", "", _md_code_block(raw_resp, "http"), ""]

    return "\n".join(lines).rstrip() + "\n"


class NodeLoggerCallback(BaseCallbackHandler):
    """LangChain callback that logs entry and exit of LangGraph nodes to the debug log.

    Only nodes whose names appear in node_names are logged; LangChain internal
    chains are silently ignored.
    """

    def __init__(self, node_names: set):
        """Args:
        node_names: Set of graph node names to monitor (from StateGraph.nodes.keys()).
        """
        super().__init__()
        self.node_names = node_names
        self._active_runs = {}

    def on_chain_start(self, serialized, inputs, **kwargs):
        """Emit an "Entering" log line when a monitored node begins execution."""
        name = kwargs.get("run_name") or kwargs.get("name", "unknown")
        if name in self.node_names:
            run_id = kwargs.get("run_id")
            name = name.replace("_", " ")
            name = name.title()
            self._active_runs[run_id] = name
            print_debug_log(f"Entering '{name}' node.")

    def on_chain_end(self, outputs, **kwargs):
        """Emit an "Exit" log line when a monitored node finishes execution."""
        run_id = kwargs.get("run_id")
        name = self._active_runs.pop(run_id, "unknown")
        if name != "unknown":
            print_debug_log(f"Exit '{name}' node.")


def parse_assessment_model_response(result) -> AssessmentTestResult:
    """Extract and validate the JSON payload from a LangChain agent result dict.

    The model is instructed to return bare JSON, but may wrap it in a
    markdown code fence or prepend prose.  This function strips both
    before parsing so that AssessmentTestResult validation gets clean JSON.

    Args:
        result: The dict returned by agent.invoke(), expected to contain a
            "messages" key whose last element holds the model's final content.

    Returns:
        A validated AssessmentTestResult instance.

    Raises:
        ValueError: If result is not a dict.
        ValidationError: If the extracted JSON does not match AssessmentTestResult.
    """
    json_content_regex = r"\`\`\`(?:json)?\s*(.*?)\s*\`\`\`"
    if not isinstance(result, dict):
        raise ValueError(f"Unexpected agent result type: {type(result)}")  # noqa: TRY004
    model_final_response = result["messages"][-1].content
    # Handle the case when the model added explanation and the json response into code fence
    # instead of the direct json structure
    # Handle also the case in which the model adds prose before the JSON
    fence = re.search(json_content_regex, model_final_response, re.DOTALL)
    if fence:
        model_final_response = fence.group(1).strip()
    else:
        start, end = model_final_response.find("{"), model_final_response.rfind("}")
        if start != -1 and end > start:
            model_final_response = model_final_response[start : end + 1]
    return AssessmentTestResult.model_validate_json(model_final_response)


def replace_oob_listener_tag_name(security_test_what_to_do_section: str) -> str:
    """Replace every OOB placeholder tag in a test's instructions with the real listener domain.

    Args:
        security_test_what_to_do_section: Raw "What to do" text from a security test,
            potentially containing one or more OOB_LISTENER_PLACEHOLDER_TAG_NAME tokens.

    Returns:
        The same text with every placeholder replaced by the domain returned by
        get_oob_listener_domain().
    """
    oob_listener_domain = get_oob_listener_domain()
    security_test_what_to_do_section_updated = security_test_what_to_do_section.replace(OOB_LISTENER_PLACEHOLDER_TAG_NAME, oob_listener_domain)
    if DEBUG:
        print_debug_log(f"Replaced '{OOB_LISTENER_PLACEHOLDER_TAG_NAME}' by '{oob_listener_domain}' into the 'what_to_do' section of the security test.")
    return security_test_what_to_do_section_updated


#######################################################################
# Tools made available to the model
#######################################################################


@tool
def send_http_request(
    request_id: int = Field(description="Sequence identifier of the request"),
    method: str = Field(description="HTTP method — GET, POST, PUT, PATCH, DELETE"),
    path: str = Field(description="Request path — e.g. /api/v1/user/1"),
    host: str = Field(description="Request target host - e.g.www.example.com"),
    headers: dict = Field(description="HTTP headers as a key-value dict, excluding the auth header which is injected separately based on send_as_authenticated"),  # noqa: B008
    body: str | None = Field(default=None, description="Request body as a string, None for requests with no body"),
    send_as_authenticated: bool = Field(
        default=False,
        description="Indicate if the request must be send as authenticated or as an anonymous",
    ),
) -> AssessmentRequestExecution:
    """
    Send an HTTP request to the target service.
    Scope is enforced in code via is_in_scope(): requests to a host it rejects are blocked.
    Returns the full request and response as strings for logging,
    or an error if the request was blocked or failed.
    Do not retry on error — record the result and move on.
    """
    req_id = request_id
    current_datetime = datetime.now(UTC).isoformat()
    auth_mode_used = "authenticated" if send_as_authenticated else "anonymous"
    protocol = "https" if not ASSESSMENT_USE_HTTP_INSTEAD_OF_HTTPS else "http"
    raw_request = ""
    raw_response = ""
    req_headers = {}
    req_headers.update(headers)
    if not is_in_scope(host):
        return AssessmentRequestExecution(id=req_id, timestamp=datetime.now(UTC).isoformat(), auth_mode_used=auth_mode_used, raw_request="", raw_response="", error_reason=f"Host {host} is not the target scope!")
    if send_as_authenticated:
        access_token = get_access_token()
        req_headers[access_token[0]] = access_token[1]

    url = f"{protocol}://{host}{path}"

    raw_request = f"{method} {path} HTTP/1.1\n"
    raw_request += f"Host: {host}\n"
    raw_request += "\n".join(f"{k}: {v}" for k, v in req_headers.items())
    if body:
        raw_request += f"\n\n{body}"

    try:
        with httpx.Client(timeout=HTTP_REQUEST_TIMEOUT_IN_SECONDS, follow_redirects=False, verify=False) as client:
            content_type = req_headers.get("Content-Type", "")
            if body and "application/x-www-form-urlencoded" in content_type:
                request = client.build_request(
                    method=method.upper(),
                    url=url,
                    headers=req_headers,
                    data=dict(parse_qsl(body)),
                )
            else:
                request = client.build_request(
                    method=method.upper(),
                    url=url,
                    headers=req_headers,
                    content=body.encode() if body else None,
                )
            response = client.send(request)
        raw_response = f"HTTP/1.1 {response.status_code} {response.reason_phrase}\n"
        raw_response += "\n".join(f"{k}: {v}" for k, v in response.headers.items())
        raw_response += f"\n\n{response.text}"

        return AssessmentRequestExecution(id=req_id, timestamp=current_datetime, auth_mode_used=auth_mode_used, raw_request=raw_request, raw_response=raw_response, error_reason="")
    except httpx.TimeoutException:
        return AssessmentRequestExecution(id=req_id, timestamp=current_datetime, auth_mode_used=auth_mode_used, raw_request=raw_request, raw_response=raw_response, error_reason=f"Request timed out after {HTTP_REQUEST_TIMEOUT_IN_SECONDS} seconds.")
    except httpx.NetworkError as e:
        return AssessmentRequestExecution(id=req_id, timestamp=current_datetime, auth_mode_used=auth_mode_used, raw_request=raw_request, raw_response=raw_response, error_reason=f"A network error occur: {e!s}.")
    except Exception as e:  # noqa: BLE001
        return AssessmentRequestExecution(id=req_id, timestamp=current_datetime, auth_mode_used=auth_mode_used, raw_request=raw_request, raw_response=raw_response, error_reason=f"A non expected error occur: {e!s}.")


@tool
def get_dictionary_content(location: str = Field(description="Complete URL of the dictionary for which the content must be retrieved -  e.g. https://raw.githubusercontent.com/PortSwigger/param-miner/refs/heads/master/resources/params")) -> list[str]:
    """
    Retrieve the content of a dictionary of payloads from the specified complete URL.
    Returns the list of payloads.
    """
    print_debug_log(f"Send request to '{location}'.")
    with httpx.Client(timeout=HTTP_REQUEST_TIMEOUT_IN_SECONDS, follow_redirects=True) as client:
        response = client.get(location)
        print_debug_log(f"Request to '{location}' replied with an HTTP {response.status_code}.")
        response.raise_for_status()
        return response.text.splitlines()


@tool
def get_oshp_http_response_headers_disclosing_technical_information() -> list[str]:
    """
    Retrieve the content of the dictionary provided by the OWASP Secure Headers Project (OSHP) with the list of http response headers disclosing technical information.
    Returns the list of http response header names.
    """
    json_location = "https://raw.githubusercontent.com/OWASP/secure-headers-project/refs/heads/master/ci/headers_remove.json"
    print_debug_log(f"Send request to '{json_location}'.")
    with httpx.Client(timeout=HTTP_REQUEST_TIMEOUT_IN_SECONDS, follow_redirects=False) as client:
        response = client.get(json_location)
        print_debug_log(f"Request to '{json_location}' replied with an HTTP {response.status_code}.")
        response.raise_for_status()
        return response.json()["headers"]


#######################################################################
# Nodes for the LangGrah graph representing the agent processing flow
#######################################################################


def initialize(state: WorkflowState) -> WorkflowState:
    """LangGraph node: load the base request and security tests into the workflow state.

    Reads the base HTTP request file and all security test definitions, then
    stores the parsed results together with the prompt templates so that
    downstream nodes can access them without re-reading files.

    Also ensures optional caller-supplied flags are present with their defaults:
    - base_request_file_name: defaults to ASSESSMENT_BASE_REQUEST_FILE
    - skip_in_report_security_tests_without_findings: defaults to False

    Args:
        state: Mutable workflow state; optional keys may be pre-set by the caller
            before invoking the graph.

    Returns:
        The updated state with base_request, security_tests, and prompt fields populated.
    """
    if "base_request_file_name" not in state:
        state["base_request_file_name"] = ASSESSMENT_BASE_REQUEST_FILE
    if "skip_in_report_security_tests_without_findings" not in state:
        state["skip_in_report_security_tests_without_findings"] = False
    state["base_request"] = load_base_request(state["base_request_file_name"])
    state["security_tests"] = load_security_tests(SECURITY_TESTS_FILE)
    state["agent_assessment_system_prompt"] = ASSESSMENT_AGENT_SYSTEM_PROMPT
    state["agent_assessment_user_prompt_template"] = ASSESSMENT_AGENT_USER_PROMPT
    return state


def evaluate(state: WorkflowState) -> WorkflowState:
    """LangGraph node: run every security test through the assessment agent.

    For each test the agent is invoked with a user prompt that embeds the base
    request details and the test's instructions.  The model response is parsed,
    validated, and merged back into the security test entry.  Up to
    ASSESSMENT_RETRY_COUNT attempts are made per test before marking it as an
    error.  Each successful result is also appended to the trace log file.

    Args:
        state: Workflow state populated by the initialize node.

    Returns:
        The updated state with all security_tests entries carrying their
        execution status, findings, and adjusted severity.
    """
    # Model and agent init
    tools = [send_http_request, get_dictionary_content, get_oshp_http_response_headers_disclosing_technical_information]
    llm = ChatOpenAI(
        model=ASSESSMENT_AGENT_MODEL_NAME,
        base_url=GATEWAY_URL,
        api_key=GATEWAY_API_KEY,  # pyright: ignore[reportArgumentType]
        timeout=ASSESSMENT_AGENT_MODEL_CALL_TIMEOUT_IN_SECONDS,
        temperature=ASSESSMENT_AGENT_MODEL_TEMPERATURE,
        http_client=httpx.Client(verify=False),
    )
    agent = create_agent(
        model=llm,
        tools=tools,
        system_prompt=state["agent_assessment_system_prompt"],
        debug=DEBUG_AGENT,
    )
    user_prompt_template = Template(state["agent_assessment_user_prompt_template"])
    # Handle tests
    security_test_base_request = state["base_request"]
    security_tests = state["security_tests"]
    for security_test in security_tests:
        print_debug_log(f"Run security test '{security_test['name']}'.")
        # Print a processing indicator if the debug mode is not enabled
        if not DEBUG:
            print(f"\r\x1b[2KCurrent test => {security_test['name']}", end="", flush=True)
        # Run the current security test
        what_to_do = security_test["what_to_do"]
        if OOB_LISTENER_PLACEHOLDER_TAG_NAME in what_to_do:
            what_to_do = replace_oob_listener_tag_name(what_to_do)
        if EXECUTED_SECURITY_TESTS_SUMMARY_PLACEHOLDER_TAG_NAME in what_to_do:
            executed_security_tests_summary = "The following security tests were executed:\n"
            for security_test_for_summary in security_tests:
                if security_test_for_summary["status"] != "to_perform":
                    executed_security_tests_summary += f"* {security_test_for_summary['name']}: {len(security_test_for_summary['findings'])} findings were identified.\n"
            executed_security_tests_summary = executed_security_tests_summary.strip("\n")
            if len(executed_security_tests_summary.splitlines()) > 1:
                what_to_do = what_to_do.replace(EXECUTED_SECURITY_TESTS_SUMMARY_PLACEHOLDER_TAG_NAME, executed_security_tests_summary)
        test_section_markdown = f"### What to do:\n{what_to_do}\n\n### What to look for:\n{security_test['what_to_look_for']}\n\n"
        user_prompt = user_prompt_template.substitute(
            method=security_test_base_request.method,
            path=security_test_base_request.path,
            host=security_test_base_request.target_host,
            headers=security_test_base_request.headers,
            body=security_test_base_request.body,
            authentication_mode=security_test["authentication_mode"],
            test_section_markdown=test_section_markdown,
        )
        assessment_result = None
        for _ in range(ASSESSMENT_RETRY_COUNT):
            result = None
            try:
                result = agent.invoke({"messages": [{"role": "user", "content": user_prompt}]})
                assessment_result = parse_assessment_model_response(result)
                break  # valid message
            except openai.RateLimitError as e:
                print_debug_log(f"Rate limiting faced for security test '{security_test['name']}' so retrying in {RATE_LIMITING_COOLDOWN_WAIT_DELAY_IN_SECONDS} seconds => {e!s}")
                time.sleep(RATE_LIMITING_COOLDOWN_WAIT_DELAY_IN_SECONDS)
            except openai.UnprocessableEntityError as e:
                error_str = str(e)
                if "budget has been exceeded" in error_str.lower():
                    print(f"\r\x1b[2KAPI key quota reached => {error_str}.")
                    sys.exit(100)
            except Exception as e:  # noqa: BLE001
                print_debug_log(f"Invalid model response for security test '{security_test['name']}' so retrying directly => {e!s}")
                if result is not None:
                    print_debug_log("Model response:")
                    rpretty_print(result)
                assessment_result = None
        if assessment_result is None:
            security_test["status"] = "error"
            security_test["error_details"] = f"Cannot obtain a valid response from the model after {ASSESSMENT_RETRY_COUNT} tentative to run the security test."
            continue
        # Log the security test execution to the trace log
        add_test_to_trace_log(assessment_result)
        # Update content of the security test with the output of the model
        security_test["status"] = assessment_result.status
        security_test["error_details"] = assessment_result.error_reason
        severities = []
        for assessment_result_finding in assessment_result.findings:
            security_test_finding_id = str(uuid.uuid4())
            severities.append(assessment_result_finding.severity)
            security_test_finding_severity = assessment_result_finding.severity
            security_test_finding_status = assessment_result_finding.status
            security_test_finding_reasoning = assessment_result_finding.reasoning
            security_test_finding_exchanges = []
            model_requests_list = assessment_result.requests
            for security_test_finding_request_sequence_id in assessment_result_finding.request_sequence_ids:
                req_index = security_test_finding_request_sequence_id - 1  # Array are zero indexed and request id start at 1
                raw_request = model_requests_list[req_index].raw_request
                raw_response = model_requests_list[req_index].raw_response
                security_test_finding_exchanges.append((raw_request, raw_response))
            security_test_finding = SecurityTestFinding(id=security_test_finding_id, severity=security_test_finding_severity, status=security_test_finding_status, reasoning=security_test_finding_reasoning, http_exchanges=security_test_finding_exchanges)
            security_test["findings"].append(security_test_finding)
        # Determine the severity of the security test based on the collection of severity of the collection of findings
        if "critical" in severities:
            security_test["baseline_severity"] = "critical"
        elif "high" in severities:
            security_test["baseline_severity"] = "high"
        elif "medium" in severities:
            security_test["baseline_severity"] = "medium"
        elif "low" in severities:
            security_test["baseline_severity"] = "low"
        else:
            security_test["baseline_severity"] = "info"
    state["security_tests"] = security_tests
    security_tests_status_counter = collections.Counter(t["status"] for t in security_tests)
    # Print a end of processing indicator if the debug mode is not enabled
    if not DEBUG:
        print(f"\r\x1b[2KTests finished => {security_tests_status_counter}\n", end="", flush=True)
    return state


def write_report(state: WorkflowState) -> WorkflowState:
    """LangGraph node: write the completed workflow state to a markdown report file.

    When skip_in_report_security_tests_without_findings is True, only tests that
    produced at least one finding are included in the report.  The original state
    is never modified — filtering is applied to a deep copy used solely for
    serialization, ensuring nested structures (findings, http_exchanges) are fully isolated.

    Args:
        state: Fully evaluated workflow state produced by the evaluate node.

    Returns:
        The state unchanged (the report is written as a side effect).
    """
    report_state = copy.deepcopy(state)
    if state["skip_in_report_security_tests_without_findings"]:
        report_state["security_tests"] = [t for t in state["security_tests"] if t["findings"]]
    Path(ASSESSMENT_REPORT_FILE).write_text(workflow_state_to_markdown(report_state), encoding=DEFAULT_ENCODING)
    return state


def assemble_agent():
    """Build, compile, and return the LangGraph agent representing the assessment workflow.

    The graph is a linear pipeline: initialize → evaluate → write_report.

    Returns:
        A compiled LangGraph agent ready to be invoked.
    """
    agent_builder = StateGraph(WorkflowState)
    # Define nodes of the graph
    agent_builder.add_node("initialize", initialize)
    agent_builder.add_node("evaluate", evaluate)
    agent_builder.add_node("write_report", write_report)
    # Define the graph flow
    agent_builder.add_edge(START, "initialize")
    agent_builder.add_edge("initialize", "evaluate")
    agent_builder.add_edge("evaluate", "write_report")
    agent_builder.add_edge("write_report", END)
    return agent_builder.compile()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=f"REST API security assessment agent | model: {ASSESSMENT_AGENT_MODEL_NAME} | gateway: {GATEWAY_URL}")
    parser.add_argument("--base-request", default=None, help=f"Path to the base HTTP request file (default: {ASSESSMENT_BASE_REQUEST_FILE})")
    parser.add_argument("--model-name", default=ASSESSMENT_AGENT_MODEL_NAME, help="Name of the model to use(default: %(default)s)")
    parser.add_argument("--debug", action="store_true", default=DEBUG, help="Enable debug output for the assessment (default: %(default)s)")
    parser.add_argument("--debug-agent", action="store_true", default=DEBUG_AGENT, help="Enable debug output for the agent itself (default: %(default)s)")
    parser.add_argument("--skip-security-tests-without-findings", action="store_true", default=False, help="Do not include in the report security tests for which no findings was found (default: %(default)s)")
    parser.add_argument("--use-http-instead-of-https", action="store_true", default=ASSESSMENT_USE_HTTP_INSTEAD_OF_HTTPS, help="Use the HTTP protocol instead of HTTPS (default: %(default)s)")
    args = parser.parse_args()
    DEBUG = args.debug
    DEBUG_AGENT = args.debug_agent
    ASSESSMENT_USE_HTTP_INSTEAD_OF_HTTPS = args.use_http_instead_of_https
    ASSESSMENT_AGENT_MODEL_NAME = args.model_name
    if GATEWAY_URL is None:
        print("'LLM_GATEWAY_URL' env var is not specified!")
        sys.exit(1)
    if GATEWAY_API_KEY is None:
        print("'LLM_GATEWAY_TOKEN' env var is not specified!")
        sys.exit(2)
    state = {"skip_in_report_security_tests_without_findings": args.skip_security_tests_without_findings}
    if args.base_request is not None:
        state["base_request_file_name"] = args.base_request
    rprint("[dark_orange]🛜 LLM context:[/dark_orange]")
    print(f"Gateway: {GATEWAY_URL}")
    print(f"Model  : {ASSESSMENT_AGENT_MODEL_NAME}")
    rprint("[dark_orange]🤖 Assemble the agent.[/dark_orange]")
    agent = assemble_agent()
    node_names = set(agent.nodes.keys())
    rprint("[dark_orange]🔬 Start the assessment...[/dark_orange]")
    state = agent.invoke(state, config={"callbacks": [NodeLoggerCallback(node_names=node_names)]})  # type: ignore
    rprint(f"[dark_orange]ℹ️ Trace written to file '{TRACE_LOG_FILE}'.[/dark_orange]")
    rprint(f"[dark_orange]📜 Assessment report written to file '{ASSESSMENT_REPORT_FILE}'.[/dark_orange]")
