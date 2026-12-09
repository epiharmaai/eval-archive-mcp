"""End-to-end client: start the real MCP process, query tools/resources/prompts."""
import argparse
import asyncio
import json
from pathlib import Path
import sys

from mcp import Client, StdioServerParameters

ROOT = Path(__file__).resolve().parent


def params(archive):
    return StdioServerParameters(command=sys.executable,
                                 args=[str(ROOT/"eval_mcp.py"), "--archive", str(archive.resolve())])


async def probe(archive, mode):
    async with Client(params(archive), mode=mode, read_timeout_seconds=8) as client:
        tools = await client.list_tools()
        catalog = await client.read_resource("eval://archive/catalog")
        comparison = await client.call_tool("compare_runs", {
            "baseline_id":"baseline","candidate_id":"narrow-candidate",
        })
        if comparison.is_error or comparison.structured_content is None:
            raise RuntimeError("comparison failed")
        result = comparison.structured_content
        prompts = await client.list_prompts()
        return {"tool_names":sorted(t.name for t in tools.tools),
                "run_count":len(json.loads(catalog.contents[0].text)["runs"]),
                "prompt_names":[p.name for p in prompts.prompts],
                "regressions":[r["metric"] for r in result["changes"] if r["status"]=="regressed"],
                "noncomparable_count":result["noncomparable_count"]}


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive",type=Path,default=ROOT/"fixtures")
    parser.add_argument("--mode",choices=("auto","legacy"),default="auto")
    config=parser.parse_args()
    print(json.dumps(asyncio.run(probe(config.archive,config.mode)), indent=2))
