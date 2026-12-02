<p align="center">
  <a href="https://agnt5.com"><img src="https://agnt5.com/images/github/github-repo-sdk-banner.png" alt="AGNT5: the reliable platform for AI agents and workflows" width="100%"></a>
</p>

# AGNT5 Starter Templates

[![License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Starter templates for building durable AI agents and workflows on AGNT5 in Python, TypeScript, and Go: tool-calling agents, multi-agent handoffs, human-in-the-loop (HITL) approval, sandboxed coding agents, and MCP servers. Clone, configure, deploy.

[Documentation](https://agnt5.com/docs) · [Python SDK](https://github.com/agnt5dev/sdk-python) · [TypeScript SDK](https://github.com/agnt5dev/sdk-typescript) · [Go SDK](https://github.com/agnt5dev/sdk-go)

This repo contains starter templates for **Python**, **TypeScript**, and **Go**. See the [**Python**](python/), [**TypeScript**](typescript/), and [**Go**](go/) subfolders for language-specific setup and per-template walkthroughs.

> [!IMPORTANT]
> Templates run on the **AGNT5 CLI**. Install it before running any sample:
> ```bash
> # curl
> curl -LsSf https://agnt5.com/cli.sh | bash
>
> # or Homebrew
> brew install agnt5dev/agnt5/agnt5
> ```

## Getting Started

**Prerequisites:**
- Python 3.12+ (for Python templates), Node.js 22+ (for TypeScript templates), and/or Go 1.26+ (for Go templates)
- [Docker](https://docs.docker.com/get-started/get-docker/)
- AGNT5 CLI (see callout above)

### Create from a template

```bash
agnt5 create --template <template-name> my-project
cd my-project
```

### Run locally

```bash
agnt5 dev up
```

Open the Dev Dashboard at `http://localhost:34180` to see logs and traces.

### Execute a workflow

```bash
agnt5 run <workflow-name> --input '{"key": "value"}'
```

## Templates

| Template | Languages | Description |
|----------|-----------|-------------|
| `quickstart` | Python, TypeScript, Go | Fan-out workflow that summarizes the top Hacker News stories |
| `weather-agent` | Python, TypeScript, Go | Weather agent with Open-Meteo integration |
| `code_reviewer` | Python, TypeScript, Go | AI-powered code review with GitHub and Jira/Linear integration |
| `coding_agent` | Python, TypeScript, Go | Autonomous TDD agent running in an E2B sandbox |
| `travel_booking_customer_service` | Python, TypeScript, Go | Multi-agent travel booking assistant |
| `tutor_agent` | Python, TypeScript, Go | Multi-subject tutor with specialized handoffs |
| `hitl_deep_research` | Python, TypeScript, Go | Research pipeline with a human-in-the-loop approval gate |
| `mcp-server` | Python, TypeScript | MCP server for Claude, ChatGPT and Cursor: a function, a workflow and an agent published as tools |
| `aeo-prompt-analyzer` | Python | MCP server that audits how OpenAI, Claude and Gemini mention, cite and recommend your brand versus competitors |

See [`templates.json`](templates.json) for the authoritative manifest.

## Repository Structure

```
├── python/         # Python templates (uv + pyproject.toml)
├── typescript/     # TypeScript templates (pnpm + tsx)
├── go/             # Go templates (go modules)
├── templates.json  # Manifest used by the CLI and release pipeline
└── README.md
```

Each template includes:
- Working code you can run locally
- `agnt5.yaml` deployment manifest
- README with setup and customization notes

## SDKs and Documentation

- [AGNT5 Documentation](https://www.agnt5.com/docs)
- [AGNT5 Python SDK](https://github.com/agnt5/agnt5)
- [AGNT5 TypeScript SDK](https://www.npmjs.com/package/@agnt5/sdk)

## Contributing

Found a bug? Want to add a template? [Open an issue](https://github.com/agnt5dev/templates/issues) or submit a PR.

## License

MIT — see [LICENSE](LICENSE).

## Disclaimer

These templates are alpha-grade and intended for demonstration and as starting points for your own projects. They are not production-ready as shipped — review and harden before deploying to production workloads.
