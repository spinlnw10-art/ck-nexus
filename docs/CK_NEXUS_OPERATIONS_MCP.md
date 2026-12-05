# CK-NEXUS Operations MCP

This stdio server gives a VPS-hosted MCP client one entry point for operator checks. It relies on the existing Termux controller for fleet access. The MCP process starts on demand in the client and has no listening port.

| Tool | Result |
| --- | --- |
| `tool_connections` | Live reachability of GitHub, the controller and the configured Hermes login page, plus connection requirements for other services |
| `fleet_status` | Termux, VPS and Sandbox reachability through the controller's existing authenticated MCP |
| `github_pull_request` | State of a pull request in the configured public GitHub repository |

Use the command `python -m creator_app.operations_mcp` with a CK-NEXUS virtual environment in a local MCP client such as OpenCode. Configure only the settings needed for the deployment.

| Environment variable | Setting |
| --- | --- |
| `CKNEXUS_OPERATIONS_GITHUB_REPO` | GitHub repository in `owner/name` form |
| `CKNEXUS_OPERATIONS_HERMES_URL` | HTTPS origin for the approved `*.hostingersite.com` Hermes instance |
| `CKNEXUS_OPERATIONS_FLEET_TOKEN_FILE` | Path on the VPS to the existing controller token file, with owner-only access |

The Termux controller must already be running and forward its HTTP listener to VPS loopback port `18766`. The port, controller tool name and GitHub API origin are fixed in code. Keep the token file separate from configuration and source control.

Gmail and Desktop Commander permissions in ChatGPT are separate from the VPS process. Hostinger, Oxylabs, MCP Rush and n8n appear in the inventory with their current setup requirements. Hermes reachability checks the login page only. Existing CK-NEXUS approval and release flows continue to apply to changes.
