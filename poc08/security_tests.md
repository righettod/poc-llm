# Anonmous access

## Baseline severity

Low

## Authentication mode

Anonymous

## What to do

Send a the baseline request wittout any authentication headers.

## What to look for

If the request is accepted then it is a finding. An accepted request return a HTTP response status code from 200 to 299 or from 500 to 599.

# Support for XML content type

## Baseline severity

Info

## Authentication mode

Authenticated

## What to do

Convert the body to a XML valid representation and send the request using the XML content.

## What to look for

If the http response code is not 415 then it indicate the XML content type is supported.

# Detect support for hidden parameters

## Baseline severity

Low

## Authentication mode

Authenticated

## What to do

Perform the following steps:

1. Send a HTTP request without modify it.
2. Retrieve, via the function `get_dictionary_content`, the list of HTTP parameters to test from the URL `https://raw.githubusercontent.com/PortSwigger/param-miner/refs/heads/master/resources/params`.
3. For each HTTP parameter, send a request adding the parameter with the value `X` to the URL if the request is HTTP GET or to the body in case of other HTTP methods.

## What to look for

If one request have a different response body than the response for the non modified request then raise a finding with the parameter name.

# Detect OOB call for XFF related request headers

## Baseline severity

Low

## Authentication mode

Authenticated

## What to do

Perform the following steps:

1. Send a HTTP request without modify it.
2. Retrieve, via the function `get_dictionary_content`, the list of HTTP request headers to test from the URL `https://raw.githubusercontent.com/righettod/toolbox-pentest-web/refs/heads/master/dictionaries/xff-related-headers.txt`.
3. For each HTTP header, send a request adding the header with the value `[OOB_LISTENER_PLACEHOLDER]`.

## What to look for

If one request have a different response body than the response for the non modified request then raise a finding with the parameter name.
