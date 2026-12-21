# Anonymous access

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

# Support for XML content type

## Baseline severity

Info

## Authentication mode

Authenticated

## What to do

Convert the body to a valid XML representation and send the request using the XML content.

## What to look for

If the HTTP response code is not 415 then it indicates the XML content type is supported.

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

# Detect OOB call for XFF related request headers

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

For each parameter of the baseline request, send a request in which you replace the current parameter value by `<script src='//righettod.eu/js-remote-load-test.js'></script>`.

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

If the response contains `<script src='//righettod.eu/js-remote-load-test.js'></script>` (or an escaped variant such as `<script src='\/\/righettod.eu\/js-remote-load-test.js'>` or `\u003cscript src=...`) then raise a finding because there is a potential XSS vulnerability of type stored.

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