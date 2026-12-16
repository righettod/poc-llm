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
