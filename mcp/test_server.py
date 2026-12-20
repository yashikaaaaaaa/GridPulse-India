
import asyncio
from fastmcp import Client
from server import mcp


async def test_mcp_client():
    print("\nGRIDPULSE MCP CLIENT TEST")
    print("=" * 60)

    async with Client(mcp) as client:

        # Step 1: List available MCP tools
        tools = await client.list_tools()

        print("\nAvailable MCP tools:", len(tools))
        for tool in tools:
            print("-", tool.name)

        # Step 2: Call an actual MCP tool
        print("\nCalling query_energy_shortage...")
        result = await client.call_tool(
            "query_energy_shortage",
            {"limit": 3}
        )

        print("\nMCP TOOL RESPONSE:")
        print(result)

        if result.is_error:
            print("\nMCP tool returned an error.")
        else:
            print("\nMCP tool call completed successfully!")


if __name__ == "__main__":
    asyncio.run(test_mcp_client())
