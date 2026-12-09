# Testing changes on AGNT5

This project runs on AGNT5. Test each change on your own **dev session**: a dev
deployment for the current git branch, so runs from other branches, worktrees
and agents never reach your code, and yours never reach theirs.

## Test a change

1. Start this branch's worker in the background. It reloads on file changes.

   ```bash
   agnt5 dev -d -o json
   ```

   It never prompts. Keep `data.studio_url`, `data.mcp_servers` and
   `data.session.deployment_id` from the output. Running it again reports the
   worker that is already running.

2. Run a component against it:

   ```bash
   agnt5 run estimate_audit --input '{"prompts": 2}'
   agnt5 run suggest_prompts --input '{"category": "CRM for small accounting firms", "count": 5}'
   agnt5 run workflow run_aeo_audit --timeout 15m --input '{"brand": {"name": "Acme", "domain": "acme.com"}, "prompts": ["best crm for a small accounting firm?"], "models": ["openai/gpt-6-luna"], "samples": 1}'
   ```

   Keep test audits small (one model, one or two prompts, one sample): every
   answer is a paid web-search call.

   `agnt5 components --deployment <data.session.deployment_id>` lists what
   the worker registered; `agnt5 dev logs` shows its output.

3. Check the MCP server the way a client sees it:

   ```bash
   agnt5 mcp check aeo --dev
   ```

4. End your final message to the human with `data.studio_url`. It opens Studio
   on this session, so they can try the change themselves.

## Exit codes

- `3`: this branch's session is live in another checkout. Start a separate
  one with `agnt5 dev -d -o json --session <new-name>`, or take it over with
  `--replace`.
- `4`: not authenticated. In a cloud sandbox, set `AGNT5_API_KEY` to a
  personal API key; project service keys are refused.
- `5`: no project found. Set `AGNT5_PROJECT` to the project ref in
  `.agnt5/project-ref`.

`agnt5 dev stop` stops this checkout's worker.

## MCP

`src/aeo_analyzer/server.py` defines the `aeo` MCP server; `app.py` imports
it, which is what publishes it. `run_aeo_audit` is the long-running tool
(`mode="background"`): a call hands back a run handle at once and the client
follows it with the built-in `get_run` tool. `data.mcp_servers` lists each
server the session publishes with its dev `url`: only the developer who
started the session can sign in to it, so it is for a human's MCP client,
not for you. Connect one with `agnt5 mcp connect aeo --dev --client claude-code`.

Provider keys (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`) go in
`.env` for `agnt5 dev`; `prepare_audit` fails the run before any model call
when a requested provider's key is missing.
