"""Start the GUI in debug mode, with both MCP servers on for a coding agent.

Run `python main_debug.py`. Debug mode starts the `ba` bridge on 127.0.0.1:47823 and ok-script's own MCP on
127.0.0.1:8775. `.mcp.json` points Claude Code at both. The `Enable MCP Server` switch turns both off.
"""

import ok

from src.config import config

if __name__ == "__main__":
    config["debug"] = True
    config["mcp"]["enabled"] = True
    ok.OK(config).start()
