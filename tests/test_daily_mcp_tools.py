
import asyncio
import importlib.util
from pathlib import Path

from fastmcp import Client


# Find the project root.
ROOT = Path(__file__).resolve().parents[1]

# Load our server.py directly without importing
# the project folder as the package named "mcp".
SERVER_PATH = ROOT / "mcp" / "server.py"

spec = importlib.util.spec_from_file_location(
    "gridpulse_mcp_server",
    SERVER_PATH
)

server_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server_module)

mcp_server = server_module.mcp


async def main():

    print("\n" + "=" * 65)
    print("GRIDPULSE INDIA - DAILY MCP TOOL TESTS")
    print("=" * 65)

    tests = [
        (
            "Daily station generation",
            "query_daily_station_generation",
            {"limit": 5}
        ),
        (
            "Daily unit status and outages",
            "query_daily_unit_status",
            {"limit": 5}
        ),
        (
            "Daily fuel generation",
            "query_daily_fuel_generation",
            {"limit": 20}
        ),
        (
            "Daily station provenance",
            "get_source_provenance",
            {"dataset_id": "npp_daily_generation_stations"}
        ),
        (
            "Daily unit provenance",
            "get_source_provenance",
            {"dataset_id": "npp_daily_generation_units"}
        ),
        (
            "Daily fuel provenance",
            "get_source_provenance",
            {"dataset_id": "npp_daily_fuel_generation"}
        )
    ]

    passed = 0
    failed = 0

    async with Client(mcp_server) as client:

        available_tools = await client.list_tools()

        available_names = {
            tool.name for tool in available_tools
        }

        print("\nRegistered MCP tools:", len(available_tools))

        for name, tool_name, arguments in tests:

            print("\n" + "-" * 65)
            print("TEST:", name)
            print("TOOL:", tool_name)

            try:

                if tool_name not in available_names:
                    raise AssertionError(
                        f"{tool_name} is not registered."
                    )

                response = await client.call_tool(
                    tool_name,
                    arguments
                )

                if response.is_error:
                    raise AssertionError(
                        f"MCP tool returned an error: {response}"
                    )

                data = response.structured_content

                if not isinstance(data, dict):
                    raise AssertionError(
                        "Expected a structured dictionary response."
                    )

                if tool_name.startswith("query_daily_"):

                    if data.get("success") is not True:
                        raise AssertionError(
                            "Daily query did not report success."
                        )

                    if not isinstance(data.get("results"), list):
                        raise AssertionError(
                            "Results must be a list."
                        )

                    result_dates = {
                        row.get("reporting_date")
                        for row in data["results"]
                        if isinstance(row, dict)
                    }
                    if len(result_dates) > 1:
                        raise AssertionError(
                            "Daily results contain multiple reporting dates."
                        )
                    if result_dates and data.get("reporting_date") not in result_dates:
                        raise AssertionError(
                            "Response reporting_date does not match its records."
                        )

                    print(
                        "Records returned:",
                        data.get("records_found")
                    )

                else:

                    if not data.get("provenance"):
                        raise AssertionError(
                            "Source provenance is empty."
                        )

                    print("Dataset:", data.get("dataset_id"))
                    print("Source provenance: available")

                print("STATUS: PASSED")
                passed += 1

            except Exception as error:

                print("STATUS: FAILED")
                print("Reason:", error)
                failed += 1

    print("\n" + "=" * 65)
    print("DAILY MCP TOOL TEST SUMMARY")
    print("=" * 65)

    print("Total tests:", len(tests))
    print("Passed:", passed)
    print("Failed:", failed)

    if failed == 0:
        print("\nALL DAILY MCP TOOL TESTS PASSED!")
    else:
        print("\nSOME TESTS NEED ATTENTION.")

    print("=" * 65)


if __name__ == "__main__":
    asyncio.run(main())
