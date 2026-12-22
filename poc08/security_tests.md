# Detect access to the service without authentication

## Baseline severity

Low

## Authentication mode

Both

## What to do

Perform the following steps:

1. Send the baseline request with authentication.
2. Send the baseline request as anonymous: remove every credential from it (`Authorization`, `Cookie`, API key and any custom authentication header).

## What to look for

If the response to the authenticated request is not a success (status code from 200 to 299), then stop and mark the test as blocked, because the comparison is not possible.

Otherwise raise a finding if the response to the anonymous request has a status code from 200 to 299 and is equivalent to the authenticated one (same structure, ignoring volatile values such as timestamps or identifiers), or still contains data that should require authentication.

Also raise a finding, noting that authentication may not be enforced before processing, if the anonymous request returns a status code from 500 to 599 while the authenticated one succeeded.

A 401, a 403, or a redirect to a login page is not a finding.

# Detect support for the XML content type

## Baseline severity

Info

## Authentication mode

Authenticated

## What to do

Convert the body to a valid XML representation and send the request using the XML content.

## What to look for

If the HTTP response code is not 415 then it indicates the XML content type is supported.

# Detect out-of-band callback triggered by X-Forwarded-For related request headers

## Baseline severity

Low

## Authentication mode

Authenticated

## What to do

Perform the following steps:

1. Send the baseline request.
2. Retrieve, via the function `get_dictionary_content`, the list of HTTP request headers to test from the URL `https://raw.githubusercontent.com/righettod/toolbox-pentest-web/refs/heads/master/dictionaries/xff-related-headers.txt`.
3. For each HTTP header, send a request adding the header with the value `[OOB_LISTENER_PLACEHOLDER]`.

## What to look for

If one request has a different response body than the response for the non-modified request then raise a finding with the parameter name.

# Detect technical information disclosure via HTTP response headers

## Baseline severity

Info

## Authentication mode

Authenticated

## What to do

Perform the following steps:

1. Retrieve, via the function `get_oshp_http_response_headers_disclosing_technical_information`, the list of HTTP response headers disclosing technical information.
2. Send the baseline request.
3. Check if the response to the baseline request contains one or several HTTP response headers disclosing technical information.

## What to look for

If the response to the baseline request contains one or several HTTP response headers disclosing technical information then raise a finding with the HTTP response header name and value.

# Detect CORS permissive configuration

## Baseline severity

Low

## Authentication mode

Authenticated

## What to do

Send the baseline request, adding the HTTP request header `Origin` with the value `https://righettod.eu` (replace the header if it is already present).

## What to look for

Raise a finding, with the values of the related HTTP response headers, if the response matches one of the following cases:

* The HTTP response header `Access-Control-Allow-Origin` has the value `https://righettod.eu` **and** the HTTP response header `Access-Control-Allow-Credentials` has the value `true`: the arbitrary origin is reflected and credentials are allowed.
* The HTTP response header `Access-Control-Allow-Origin` has the value `https://righettod.eu` **without** the HTTP response header `Access-Control-Allow-Credentials: true`: the arbitrary origin is reflected, but credentials are not allowed (lower impact).
* The HTTP response header `Access-Control-Allow-Origin` has the value `*`: any origin is allowed, but credentials cannot be used (informational).

# Detect HTTP method override capability

## Baseline severity

Info

## Authentication mode

Authenticated

## What to do

Apply this test only if the baseline request uses the HTTP method `GET`, to avoid causing any trouble on the target application. Otherwise, skip it.

Perform the following steps:

1. Send the baseline request.
2. Send the baseline request, adding all the following HTTP request headers and query string parameters at the same time:
   * HTTP request headers:
     * `x-method-override: OPTIONS`
     * `x-http-method-override: OPTIONS`
     * `x-http-method: OPTIONS`
     * `request-method: OPTIONS`
   * Query string parameters:
     * `method=OPTIONS`
     * `_method=OPTIONS`

## What to look for

If the response to the modified request contains an HTTP response header `Allow` with a list of HTTP methods (example: `Allow: GET, HEAD, OPTIONS`) and the response to the baseline request does not contain it, then raise a finding indicating that the service supports a hidden request parameter or header allowing to override the HTTP method.

# Detect acceptance of an XSS payload

## Baseline severity

Low

## Authentication mode

Authenticated

## What to do

For each parameter of the baseline request, send a request in which you replace the current parameter value by `<script src='//righettod.eu/payloads/js-remote-load-test.js'></script>`.

## What to look for

If the response status code to the modified request is from 200 to 299 then raise a finding with the parameter name because an XSS payload is accepted. A response echoing the payload is not required: the payload can be stored without being returned.

# Detect storage of an XSS payload (follow-up of 'Detect acceptance of an XSS payload')

## Baseline severity

Medium

## Authentication mode

Authenticated

## What to do

Send the baseline request. The XSS payload may have been stored by an earlier assessment, so the request itself does not contain it.

## What to look for

If the response contains `<script src='//righettod.eu/payloads/js-remote-load-test.js'></script>` (or an escaped variant such as `<script src='\/\/righettod.eu\/payloads\/js-remote-load-test.js'>` or `\u003cscript src=...`) then raise a finding because there is a potential XSS vulnerability of type stored.

# Detect technical information disclosure via the return of a stack trace

## Baseline severity

Low

## Authentication mode

Authenticated

## What to do

Send the baseline request with a malformed body: if the body is JSON, remove its closing `}`; if the request has no body, replace the value of each numeric parameter with the string `invalid` (to cause a type conversion error) and the value of each non-numeric parameter with a 1000-character string of `A`.

## What to look for

If the response to the modified request contains a stack trace (examples: `Traceback (most recent call last)`, `at com.example.Class.method(File.java:12)`, `Caused by:`, `Exception in thread`, `System.NullReferenceException`, source file paths with line numbers) and the baseline response does not, then raise a finding. A generic error message without code-level details is not a finding.

# Detect other version of the service exposed

## Baseline severity

Info

## Authentication mode

Authenticated

## What to do

If the URL contains a version identifier (examples: `/api/v1/`, `/api/service?version=1`) or an HTTP request header contains one (examples: `x-api-version: 1`, `api-version: 1.0.0`), then identify the major version number `N`. Ignore date-based versions. For each number from 1 to `N+2`, except `N`, send the baseline request with the version replaced by that number.

## What to look for

If the response to a modified request has an HTTP status code between 200 and 299, is not a generic error, and differs from the baseline response (so the server did not just ignore the unknown version and serve the default), then raise a finding with the version value that was accepted.

# Detect support for the HTTP TRACE method

## Baseline severity

Low

## Authentication mode

Authenticated

## What to do

Send the baseline request but with the HTTP method `TRACE`, without a body, and with the additional request header `X-Trace-Probe: trace-probe-7f3a`.

## What to look for

If the response status code is from 200 to 299 and the response body echoes the request sent (it contains the header `X-Trace-Probe: trace-probe-7f3a`, usually with the response header `Content-Type: message/http`), then raise a finding because the HTTP TRACE method is supported. A response with the status code 400, 403, 404, 405 or 501, or a 2xx response that does not echo the request, is not a finding.

# Detect support for WebDAV

## Baseline severity

Info

## Authentication mode

Authenticated

## What to do

Send the baseline request but with the HTTP method `OPTIONS`, without a body, and without the `Content-Type` request header.

## What to look for

If the response contains an HTTP response header `DAV` with a value made of digits, commas and spaces (example: `DAV: 1, 2`), or an HTTP response header `Allow` listing at least one of the following HTTP methods: `PROPFIND`, `PROPPATCH`, `MKCOL`, `COPY`, `MOVE`, `LOCK`, `UNLOCK`, then raise a finding because the service supports WebDAV. List the detected header and methods in the finding.

# Detect object identifier using a UUID version prone to enumeration

## Baseline severity

Info

## Authentication mode

Authenticated

## What to do

Send the baseline request. Then identify every UUID used as an object identifier in the baseline request (URL path, query string parameters, body fields) and in the response body. Ignore UUIDs present in HTTP headers (example: request or correlation identifiers) and the nil UUID `00000000-0000-0000-0000-000000000000`.

For each UUID, determine its version using the first character of the third group (example: in `6fa459ea-ee8a-3ca4-894e-db77e160355e` the version is `3`). Consider it a valid UUID only if the first character of the fourth group is `8`, `9`, `a` or `b`.

## What to look for

If at least one identifier is a UUID of version 1, 2 or 6 (time-based), then raise a finding listing the identifiers and their version. State in the finding that the risk depends on the absence of object-level authorization checks, because these versions make enumeration easier but do not allow access on their own.

UUIDs of version 4 (random), 3 and 5 (name-based), 7 (time-ordered with random bits) or 8 (custom) are not a finding. If the request and the response contain no UUID, then no finding is raised.

# Detect support for the HTTP QUERY method

## Baseline severity

Info

## Authentication mode

Authenticated

## What to do

Send the baseline request but with the HTTP method `OPTIONS`, without a body, and without the `Content-Type` request header.

## What to look for

If the response contains an HTTP response header `Allow` listing the HTTP method `QUERY` as one of its values (example: `Allow: GET, HEAD, QUERY, OPTIONS`), then raise a finding because the service supports the HTTP QUERY method. A method name only containing the text `QUERY` (example: `XQUERY`) is not a match.

# Detect support for hidden parameters

## Baseline severity

Low

## Authentication mode

Authenticated

## What to do

Perform the following steps:

1. Send the baseline request.
2. Retrieve, via the function `get_dictionary_content`, the list of HTTP parameters to test from the URL `https://raw.githubusercontent.com/PortSwigger/param-miner/refs/heads/master/resources/params`.
3. For each HTTP parameter, send a request adding the parameter with the value `X` to the URL if the request is HTTP GET or to the body in case of other HTTP methods.

## What to look for

If one request has a different response body than the response for the non-modified request then raise a finding with the parameter name.

# Detect additional security weaknesses not covered by the other security tests

## Baseline severity

Info

## Authentication mode

Authenticated

## What to do

[EXECUTED_SECURITY_TESTS_SUMMARY_PLACEHOLDER]

Using your own knowledge of REST API security (example: OWASP API Security Top 10), identify security tests that are relevant for this service, based on its HTTP method, path, headers, body and on the response to the baseline request, and that are **not already covered** by the security tests listed above.

Perform the following steps:

1. Send the baseline request.
2. Select at most 5 additional security tests. Do not repeat a test from the list above, even with a variation.
3. For each selected test, send at most 3 requests, each one modifying the baseline request with a concrete mutation (example: change a value, add or remove a header, change the HTTP method).
4. Only send non-destructive requests: do not use payloads that delete, overwrite or corrupt data, and do not send a high volume of requests (denial of service or brute force).

## What to look for

For each additional security test, compare the responses with the baseline response. Raise a finding only if an observable signal shows a weakness (example: a status code or a response body that reveals unauthorized data, a security control that is bypassed, a sensitive value in the response). A different response alone, a generic error message, or an expected rejection (example: `400`, `401`, `403`) is not a finding.

For each finding, state the name of the additional security test, the mutation used and the signal observed, and set a severity matching the worst realistic impact. If no relevant additional security test can be identified, or no weakness is observed, then no finding is raised.
