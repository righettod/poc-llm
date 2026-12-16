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
