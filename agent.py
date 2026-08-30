#!/usr/bin/env python3

import asyncio
import json
import sys
from pathlib import Path

from openai import OpenAI
from fastmcp import Client
from fastmcp.client.transports import PythonStdioTransport

# "ollama list" to list models "ollama serve" to check status
OLLAMA_URL = "http://localhost:11434/v1"   # change port here if you moved it
MODEL = "llama3.1"                          # a tool-capable local model
SERVER = str(Path(__file__).with_name("server.py"))
LOGFILE = Path(__file__).with_name("mcp_server.log")

llm = OpenAI(base_url=OLLAMA_URL, api_key="ollama")   # key required but unused

_logf = open(LOGFILE, "w")

# Pin the subprocess to THIS interpreter so it has the same installed packages.
_transport = PythonStdioTransport(
    SERVER,
    python_cmd=sys.executable,
    log_file=_logf,
)
mcp_client = Client(_transport)


def _mcp_tools_to_openai(mcp_tools):
    return [
        {
            "type": "function",
            "function": {
                "name": t.name,
                "description": t.description or "",
                "parameters": t.inputSchema or {"type": "object", "properties": {}},
            },
        }
        for t in mcp_tools
    ]


def _unwrap(result):
    if getattr(result, "data", None) is not None:
        return result.data
    content = getattr(result, "content", None)
    if content:
        return "\n".join(getattr(b, "text", str(b)) for b in content)
    return str(result)


async def _run_turn(tools, user_msg: str) -> str:
    messages = [{"role": "user", "content": user_msg}]
    while True:
        resp = llm.chat.completions.create(
            model=MODEL, max_tokens=1024, tools=tools, messages=messages,
        )
        msg = resp.choices[0].message
        if not msg.tool_calls:
            return msg.content or ""
        messages.append(msg.model_dump(exclude_none=True))
        for call in msg.tool_calls:
            args = json.loads(call.function.arguments or "{}")
            result = await mcp_client.call_tool(call.function.name, args)
            messages.append({
                "role": "tool",
                "tool_call_id": call.id,
                "content": json.dumps(_unwrap(result), default=str),
            })


async def one_shot(user_msg: str) -> str:
    async with mcp_client:
        tools = _mcp_tools_to_openai(await mcp_client.list_tools())
        return await _run_turn(tools, user_msg)


async def repl():
    async with mcp_client:
        tools = _mcp_tools_to_openai(await mcp_client.list_tools())
        names = ", ".join(t["function"]["name"] for t in tools)
        print("Connected. Ask a question ('quit' to exit).")
        print(f"Available tools: {names}\n")
        while True:
            try:
                user_msg = input("> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                return
            if user_msg.lower() in {"quit", "exit"}:
                return
            if not user_msg:
                continue
            print(await _run_turn(tools, user_msg))


if __name__ == "__main__":
    try:
        if len(sys.argv) > 1:
            print(asyncio.run(one_shot(" ".join(sys.argv[1:]))))
        else:
            asyncio.run(repl())
    except KeyboardInterrupt:
        pass
    finally:
        _logf.close()
