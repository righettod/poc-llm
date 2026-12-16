# POC n°8

> [!IMPORTANT]
> This POC is in WIP. the folder **archive** contains a version I started but for which I started with a too much complicated thing so I lost myself.

## General goals

🎯 The goal of this POC is to explore the capability to develop a set of agents to evaluate the security of REST API endpoints.

🤔 My real goal is to have a agent able to completely assess an REST API endpoint based on a sample request:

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
