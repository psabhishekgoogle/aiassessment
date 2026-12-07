"""Standalone synthetic Model Context Protocol (MCP) server for eco standards.

Run over stdio:
    python -m trailcraft.mcp_server
"""

from __future__ import annotations

from typing import Any

from trailcraft.data.catalog import ECO_CERTIFICATIONS, EMISSION_FACTORS_KG_PER_PKM
from trailcraft.tools.common import err, ok


def lookup_eco_certification(code: str) -> dict[str, Any]:
    """Look up criteria and score bonus for a synthetic eco-lodging certification code."""
    normalized = code.strip().upper()
    entry = ECO_CERTIFICATIONS.get(normalized)
    if entry is None:
        return err(
            error_code="UNKNOWN_CERTIFICATION",
            message=f"Certification '{code}' was not found.",
            data={"available_codes": sorted(ECO_CERTIFICATIONS.keys())},
        )
    return ok(entry, message=f"Loaded synthetic standard '{normalized}'.", source_ids=[normalized])


def get_emission_factor(transit_mode: str) -> dict[str, Any]:
    """Return synthetic passenger-kilometer CO2e emission factor for a transit mode."""
    normalized = transit_mode.strip().lower()
    factor = EMISSION_FACTORS_KG_PER_PKM.get(normalized)
    if factor is None:
        return err(
            error_code="UNKNOWN_TRANSIT_MODE",
            message=f"Transit mode '{transit_mode}' has no emission factor entry.",
            data={"available_modes": sorted(EMISSION_FACTORS_KG_PER_PKM.keys())},
        )
    return ok(
        {
            "transit_mode": normalized,
            "kg_co2e_per_passenger_km": factor,
            "unit": "kg_co2e_per_pkm",
            "synthetic": True,
        },
        message=f"Emission factor for '{normalized}' is {factor} kg CO2e/pkm.",
        source_ids=[f"ef-{normalized}"],
    )


def create_mcp_server() -> Any:
    """Build a FastMCP server exposing the synthetic sustainability reference tools."""
    from mcp.server.fastmcp import FastMCP

    server = FastMCP("trailcraft-eco-standards")
    server.tool()(lookup_eco_certification)
    server.tool()(get_emission_factor)
    return server


def main() -> None:
    """Run the MCP server using stdio transport."""
    server = create_mcp_server()
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
