"""The `aeo` MCP server: which components MCP clients (Claude, ChatGPT,
Cursor, Codex, ...) see as tools.

A connected worker serves it at https://api.agnt5.com/mcp/{project}/{env}/aeo, and
`agnt5 dev` at a dev URL only you can sign in to. Clients sign in with AGNT5;
every tool call runs as a durable AGNT5 run you can open in Studio.

The worker publishes a server only when its module is imported, so app.py
imports this one. The server's name is part of its URL and matches
mcp.servers in agnt5.yaml.
"""
from __future__ import annotations

from agnt5 import MCPServer

from aeo_analyzer.functions import estimate_audit, suggest_prompts
from aeo_analyzer.workflows import run_aeo_audit

aeo = MCPServer(
    "aeo",
    title="AEO Prompt Analyzer",
    instructions=(
        "Audit how AI assistants (OpenAI, Claude, Gemini, with web search) mention, cite and recommend a "
        "brand versus its competitors. If the user has no prompts, draft them with suggest_prompts and let "
        "them review the list. Before a large audit, call estimate_audit and confirm the number of model "
        "calls. run_aeo_audit hands back a run at once and takes several minutes: follow it with get_run, "
        "then present summary_markdown and answer follow-up questions from the report's data. Say that "
        "rates come from API answers with web search, not the consumer apps."
    ),
)

aeo.add_function("suggest_prompts", suggest_prompts, annotations={"readOnlyHint": True, "openWorldHint": True})
aeo.add_function("estimate_audit", estimate_audit, annotations={"readOnlyHint": True})

# The audit runs for minutes, so a call returns a run handle at once and the
# client follows it with the built-in get_run tool.
aeo.add_workflow(
    "run_aeo_audit",
    run_aeo_audit,
    mode="background",
    annotations={"readOnlyHint": True, "openWorldHint": True},
)
