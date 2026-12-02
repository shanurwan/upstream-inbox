"""Start the server over stdio and call its tools through a real MCP client.
Usage: python scripts/smoke_mcp.py https://github.com/<owner>/<repo>/pull/<n>"""
import asyncio, json, sys
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent


async def main():
    p = StdioServerParameters(command=sys.executable, args=["-m", "inbox.server"], cwd=str(ROOT))
    async with stdio_client(p) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        tools = (await s.list_tools()).tools
        print([t.name for t in tools], "read-only:", all(t.annotations.read_only_hint for t in tools))
        res = await s.call_tool("read_thread", {"url": sys.argv[1], "last": 2})
        d = json.loads(res.content[0].text)
        print(d["priority"], d["reason"], [e["who"] for e in d["events"]])
        res = await s.call_tool("reply_stats", {})
        print(res.content[0].text)


asyncio.run(main())
