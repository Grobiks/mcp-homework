import sys
from pathlib import Path

from langchain_mcp_adapters.client import MultiServerMCPClient

ROOT = Path(__file__).resolve().parent.parent
SERVER = ROOT / "mcp-server.py"
WEATHER_URI = "entry-weather-example://weather-letter"
PARIS_URI = "info-excursion://Paris-trips"
YEKATERINBURG_URI = "info-excursion://Yekaterinburg-trips"


def client_setup(variant: str) -> MultiServerMCPClient:
    return MultiServerMCPClient(
        {
            "main": {
                "transport": "stdio",
                "command": sys.executable,
                "args": [str(SERVER)],
                "env": {"MCP_VARIANT": variant},
            }
        }
    )
