
import asyncio
import sys
from pathlib import Path

# Allow Python to find the MCP server
BASE_DIR = Path(__file__).resolve().parents[1]
MCP_DIR = BASE_DIR / "mcp"
sys.path.insert(0, str(MCP_DIR))

from fastmcp import Client
from server import mcp


async def expect_rejection(client, tool_name, arguments):
    """Pass only when the MCP tool rejects invalid input."""
    try:
        result = await client.call_tool(tool_name, arguments)

        if result.is_error:
            return True

        return False

    except Exception:
        return True


async def main():
    print("\nGRIDPULSE INVALID MCP INPUT TESTS")
    print("=" * 60)

    tests = [
        (
            "Zero limit",
            "query_energy_shortage",
            {"limit": 0}
        ),
        (
            "Negative limit",
            "query_energy_shortage",
            {"limit": -5}
        ),
        (
            "Limit above maximum",
            "query_energy_shortage",
            {"limit": 100}
        ),
        (
            "Unknown dataset ID",
            "get_source_provenance",
            {"dataset_id": "unknown_dataset"}
        ),
        (
            "Invalid limit data type",
            "query_energy_shortage",
            {"limit": "five"}
        ),
    ]

    passed = 0
    failed = 0

    async with Client(mcp) as client:
        for name, tool_name, arguments in tests:
            rejected = await expect_rejection(
                client, tool_name, arguments
            )

            if rejected:
                print(f"PASS: {name} was rejected")
                passed += 1
            else:
                print(f"FAIL: {name} was accepted")
                failed += 1

    print("\n" + "=" * 60)
    print("INVALID INPUT TEST SUMMARY")
    print("=" * 60)
    print(f"Total tests: {len(tests)}")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")

    if failed == 0:
        print("\nALL INVALID INPUT TESTS PASSED.")
    else:
        print("\nSOME INVALID INPUT TESTS FAILED.")


if __name__ == "__main__":
    asyncio.run(main())
