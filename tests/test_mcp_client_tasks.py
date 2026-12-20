
import asyncio
import sys
from pathlib import Path

# Locate the project and MCP server
BASE_DIR = Path(__file__).resolve().parents[1]
MCP_DIR = BASE_DIR / "mcp"

sys.path.insert(0, str(MCP_DIR))

from fastmcp import Client
from server import mcp


# Ten scripted MCP tasks
TASKS = [
    {
        "name": "Discover energy shortage datasets",
        "tool": "discover_datasets",
        "args": {"question": "Which states have electricity shortages?", "top_k": 3},
    },
    {
        "name": "Discover peak demand datasets",
        "tool": "discover_datasets",
        "args": {"question": "Compare peak demand across states", "top_k": 3},
    },
    {
        "name": "Discover generation datasets",
        "tool": "discover_datasets",
        "args": {"question": "Show electricity generation by fuel type", "top_k": 3},
    },
    {
        "name": "Query electricity shortages",
        "tool": "query_energy_shortage",
        "args": {"limit": 5},
    },
    {
        "name": "Query peak demand",
        "tool": "query_peak_demand",
        "args": {"limit": 5},
    },
    {
        "name": "Query generation by fuel",
        "tool": "query_generation_by_fuel",
        "args": {"limit": 5},
    },
    {
        "name": "Query top power stations",
        "tool": "query_top_power_stations",
        "args": {"limit": 5},
    },
    {
        "name": "Retrieve energy dataset provenance",
        "tool": "get_source_provenance",
        "args": {"dataset_id": "cea_power_supply_energy"},
    },
    {
        "name": "Retrieve peak dataset provenance",
        "tool": "get_source_provenance",
        "args": {"dataset_id": "cea_power_supply_peak"},
    },
    {
        "name": "Retrieve NPP dataset provenance",
        "tool": "get_source_provenance",
        "args": {"dataset_id": "npp_monthly_generation_actual"},
    },
]


async def run_tests():
    print("\n" + "=" * 65)
    print("       GRIDPULSE INDIA - MCP SCRIPTED CLIENT TESTS")
    print("=" * 65)

    passed = 0
    failed = 0

    async with Client(mcp) as client:

        # Check that all required tools are registered
        available_tools = await client.list_tools()
        available_names = {tool.name for tool in available_tools}

        print(f"\nRegistered MCP tools: {len(available_names)}")

        for task_number, task in enumerate(TASKS, start=1):
            print("\n" + "-" * 65)
            print(f"TASK {task_number}: {task['name']}")
            print(f"Tool: {task['tool']}")

            try:
                if task["tool"] not in available_names:
                    raise RuntimeError("Required MCP tool is not registered")

                result = await client.call_tool(
                    task["tool"],
                    task["args"]
                )

                if result.is_error:
                    raise RuntimeError("MCP tool returned an error")

                if not result.content:
                    raise RuntimeError("MCP tool returned an empty response")

                print("STATUS: PASSED")
                print("Response received successfully.")

                passed += 1

            except Exception as error:
                print("STATUS: FAILED")
                print(f"Reason: {error}")

                failed += 1

    print("\n" + "=" * 65)
    print("                 TEST SUMMARY")
    print("=" * 65)
    print(f"Total tasks : {len(TASKS)}")
    print(f"Passed      : {passed}")
    print(f"Failed      : {failed}")

    if failed == 0:
        print("\nALL 10 SCRIPTED MCP TASKS PASSED.")
    else:
        print("\nSOME TASKS NEED ATTENTION.")

    print("=" * 65)


if __name__ == "__main__":
    asyncio.run(run_tests())
