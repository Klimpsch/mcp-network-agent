# Network Agent (local Llama + MCP)

> **Note:** This is a learning project, an exposure exercise to get hands-on with
> MCP, local LLM tool-calling, and network automation. It's not production-ready
> and isn't meant to be

Ask your network questions in plain English. A local model (via Ollama) decides
which tools to call; an MCP server runs them against your lab devices and returns
the results.

```
> run the ping test
> which devices are down?
> what interfaces are up on RTR01?
```

## Files

- `server.py` — read-only MCP server. Holds the device inventory and the tools
  (ping, interface status, IP addresses). Credentials stay here, never exposed
  to the model.
- `agent.py` — local Llama client. Launches the server, hands its tools to the
  model over Ollama's OpenAI-compatible API, and routes tool calls back.

## Setup

```bash
# 1. a tool-capable local model + Ollama running
ollama pull llama3.1
ollama serve

# 2. dependencies
pip install openai fastmcp requests keyring

# 3. device password — either keyring:
keyring set IOS-XE admin
#    or an env var (fallback if keyring isn't reachable):
export NET_PASS=Cisco123
```

Edit the `INVENTORY` block in `server.py` so the IPs match your devices (get them
from the DHCP snooping table).

## Run

```bash
python agent.py                       # interactive prompt
python agent.py "run the ping test"   # one-shot question
```

## Tools

| Tool | What it does |
|------|--------------|
| `list_devices` | Names of devices the server can query |
| `ping_test` / `ping_test_table` | Ping all devices, report up/down |
| `ping_device` | Ping one device |
| `get_interface_status` | Interface oper status (RESTCONF, IOS-XE only) |
| `get_ip_addresses` | IPv4 per interface (RESTCONF, IOS-XE only) |

## Notes

- Ping works against anything reachable. The RESTCONF tools need IOS-XE
  (e.g. CSR1000v) — classic IOSv accepts the config but doesn't serve YANG data.
- Ping runs from wherever you launch `agent.py`, so that machine must reach the
  device subnet.
- If the server subprocess crashes, its error is written to `mcp_server.log`.
- Model choice matters: `llama3.1` calls tools reliably; very small models may
  describe a call in prose instead of making it. Change `MODEL` in `agent.py`.

## Why MCP here

- **Write once, reuse anywhere** — the same server works with this agent, Claude
  Desktop, Cursor, etc., with no changes.
- **Trust boundary** — the model can only call the tools you defined, against the
  hosts in the allow-list
- **Swap the model freely** — tools live behind the protocol, so changing the LLM
  doesn't touch the network code.
- **Ask things you didn't pre-script** — e.g. "ping everything, then show interface
  status for anything down" — the model chains tools you never wired together.

For a single known action, a plain script is simpler. 
However, MCP allows to you to call functions you write in plain english and pass them to your llm.
