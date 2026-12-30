# Letting Claude Code read SharePoint and OneDrive (Microsoft 365)

Read on 29 Dec 2026 from the official documentation. Every option below needs an administrator of the Microsoft
tenant (IT, at a company) to grant consent. **Before using it with company documents, check your organisation's
rules** on putting internal documents into AI tools or repos.

| Option | Needs | Notes |
|---|---|---|
| **0. Sync OneDrive to the machine**, then `tools/kb/build_kb.py` (or `cpk_init.py start --docs <folder>`) | The OneDrive app, read access to the library | No admin, no MCP. Simplest. |
| **1. Claude's Microsoft 365 connector** | An Entra Global Administrator consents for the tenant; you connect it at claude.ai > Customize > Connectors | Read and search unless the admin enables writes. Available in Claude Code when signed in with a claude.ai account (`/mcp` to see it). **Not** available when Claude Code runs with an API key or a `claude setup-token` token, so the orchestrator and CI cannot use it. No `.mcp.json` needed. |
| **2. Microsoft's Work IQ MCP** (`workiq.mcp.json`) | The admin enables Work IQ for the tenant, consents to `WorkIQ.Read`; billed in Copilot Credits | Preview. Microsoft names GitHub Copilot CLI and VS Code; **Claude Code is not mentioned, not tested**. Entra sign-in is discovered through OAuth. |

Not used: Agent 365's own SharePoint and OneDrive MCP servers (Microsoft marks them legacy, not for new projects),
and third-party SharePoint MCP servers.

Sources:
- Microsoft 365 connector: https://claude.com/docs/connectors/microsoft/365
- Using claude.ai connectors in Claude Code: https://code.claude.com/docs/en/mcp#use-mcp-servers-from-claude-ai
- Work IQ MCP: https://learn.microsoft.com/en-us/microsoft-365/copilot/extensibility/work-iq/mcp/overview
- SharePoint in Work IQ: https://techcommunity.microsoft.com/blog/SPBlog/introducing-sharepoint-tools-in-work-iq/4569917
- Agent 365 MCP servers are legacy: https://learn.microsoft.com/en-us/microsoft-agent-365/tooling-servers-overview
