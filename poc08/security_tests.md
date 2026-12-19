# Anonymous access

## Baseline severity

Low

## Authentication mode

Anonymous

## What to do

Send the baseline request without any authentication headers.

## What to look for

If the request is accepted then it is a finding. An accepted request returns an HTTP response status code from 200 to 299 or from 500 to 599.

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

If the response to the modified request contains an HTTP response header `Allow` with a list of HTTP methods (example: `Allow: GET, HEAD, OPTIONS`) and the response to the baseline request does not contain it, then raise a finding indicating that the endpoint supports a hidden request parameter or header allowing to override the HTTP method.
