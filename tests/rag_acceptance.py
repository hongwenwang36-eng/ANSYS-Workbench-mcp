"""Run the real CPU models and round-trip citations through the MCP stdio protocol."""

import asyncio
import os
import sys
import time
from datetime import timedelta
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    root = Path(__file__).resolve().parents[1]
    server = StdioServerParameters(
        command=sys.executable,
        args=[str(root / "mcp_server.py")],
        cwd=str(root),
        env=dict(os.environ),
    )
    cases = [
        (
            "search_examples",
            "柔性挡板双向流固耦合如何传递力和位移？",
            "fsi-baffle.md",
            "增量位移传回流体",
            {},
        ),
        (
            "search_commands",
            "谐响应的扫频范围用什么命令设置？",
            "harmonic.inp",
            "harfrq",
            {"software": "MAPDL", "module": "dynamics"},
        ),
        (
            "search_errors",
            "FlexNet -97,121 vendor daemon is down",
            "mapdl-license.md",
            "-97,121",
            {},
        ),
    ]
    async with (
        stdio_client(server) as (read, write),
        ClientSession(
            read, write, read_timeout_seconds=timedelta(minutes=5)
        ) as session,
    ):
        await session.initialize()

        async def call(name, args):
            response = await session.call_tool(name, args)
            if response.isError:
                raise RuntimeError(response.content)
            return response.structuredContent

        for name, query, filename, expected, filters in cases:
            started = time.perf_counter()
            result = await call(
                name, dict(query=query, version="2025 R1", limit=5, **filters)
            )
            assert result["backend"] == "qwen3-chroma", result["backend"]
            assert all(h["version"] == "2025 R1" for h in result["hits"])
            matches = [
                (i, h)
                for i, h in enumerate(result["hits"], 1)
                if Path(h["path"]).name == filename and expected in h["text"].casefold()
            ]
            if not matches:
                raise AssertionError(
                    (
                        query,
                        [(Path(h["path"]).name, h["section"]) for h in result["hits"]],
                    )
                )
            rank, hit = matches[0]
            doc = await call(
                "get_document",
                {
                    "document_id": hit["document_id"],
                    "offset": hit["chunk_offset"],
                    "limit": 1,
                    "generation": result["generation"],
                },
            )
            assert doc["chunks"][0]["text"] == hit["text"]
            print(
                f"{name}: rank {rank}, {filename}, lines {hit['lines']}, "
                f"{time.perf_counter() - started:.1f}s",
                flush=True,
            )
        older = await call(
            "search_commands", {"query": "harfrq", "version": "2022 R2", "limit": 3}
        )
        assert all(h["version"] == "2022 R2" for h in older["hits"])
        print(f"2022 R2: {len(older['hits'])} release-matched hits", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
