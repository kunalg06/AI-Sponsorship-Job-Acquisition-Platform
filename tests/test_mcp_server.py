import asyncio

import mcp_server.server as server_module
from mcp_server.server import mcp


def test_mcp_server_module_imports_successfully_and_exposes_an_mcpserver_instance():
    assert server_module.mcp is mcp


def test_all_four_pipeline_tools_are_registered_on_the_mcpserver_instance():
    registered = asyncio.run(mcp.list_tools())
    registered_names = {tool.name for tool in registered}

    assert registered_names == {
        "check_sponsor",
        "check_salary_threshold",
        "track_application",
        "list_applications",
    }


def test_deleting_a_job_is_not_an_mcp_tool_so_an_autonomous_client_cannot_do_it():
    # Same rule as undo: the web app can delete, an MCP client cannot (spec-delete-job-application).
    registered = asyncio.run(mcp.list_tools())
    assert not any("delete" in tool.name or "undo" in tool.name for tool in registered)
