"""Optional ADK McpToolset connector spawning the local synthetic MCP standards server."""

from __future__ import annotations

import sys
from typing import Any

from trailcraft.config import Settings
from trailcraft.observability.logging import get_logger

logger = get_logger(__name__)


def build_eco_standards_mcp_toolset(settings: Settings) -> Any | None:
    """Return an ADK McpToolset when `TRAILCRAFT_ENABLE_MCP=true`, otherwise None."""
    if not settings.enable_mcp:
        return None
    from google.adk.tools.mcp_tool import McpToolset, StdioConnectionParams
    from mcp import StdioServerParameters

    logger.info("enabling_mcp_toolset", extra={"server_module": "trailcraft.mcp_server"})
    return McpToolset(
        connection_params=StdioConnectionParams(
            server_params=StdioServerParameters(
                command=sys.executable,
                args=["-m", "trailcraft.mcp_server"],
            ),
            timeout=settings.mcp_timeout_seconds,
        ),
        tool_filter=["lookup_eco_certification", "get_emission_factor"],
    )
