# AEO Prompt Analyzer

See how AI assistants talk about your brand. This template asks OpenAI, Claude
and Gemini the questions your buyers ask, with web search on and several times
each. It reports how often each brand is **mentioned**, **cited** and
**recommended**, which **sources** the answers rely on, and where
**competitors appear and you don't**.

It runs on [AGNT5](https://agnt5.com) as an MCP server. Add it to Claude,
ChatGPT, Cursor or Codex as a connector, then ask:

> Run an AEO audit for Financial Cents (financial-cents.com) vs TaxDome and
> Karbon on 20 buying-intent prompts for small accounting firms.

The assistant drafts the prompts, confirms how many calls the audit makes, and
starts it. The audit runs as a durable AGNT5 workflow, so it keeps going after
the chat moves on, retries rate limits, and resumes after a worker restart
without paying for an answer twice.

## Example result

A real audit, 2 prompts × 2 models × 2 samples:

| Brand | Mention rate | Share of voice | Citation rate | Avg rank | gpt-6-luna | claude-sonnet-5-5 |
|---|---|---|---|---|---|---|
| **Financial Cents** | 75% | 32% | 62% | 2.8 | 50% | 100% |
| TaxDome | 100% | 42% | 50% | 1.2 | 100% | 100% |
| Karbon | 62% | 26% | 25% | 2.8 | 50% | 75% |

> **Most-cited domains:** financial-cents.com (5), getcanopy.com (5), getuku.com (4), karbonhq.com (2), …
>
> **Gaps (1):** "Which client portal should a 5-person CPA firm use?" on gpt-6-luna: TaxDome
>
> **Also recommended, not tracked:** Canopy (7), SmartVault (4), Uku (3), …

The last two columns are mention rates per model.

## What you can ask

Once the connector is added, talk to your assistant in plain language. It
picks the tools.

**Start an audit**

- "Run an AEO audit for Acme (acme.com) vs HubSpot and Pipedrive on these 10 prompts: …"
- "I sell practice management software to small accounting firms. Draft 20 buyer questions, then audit Financial Cents against TaxDome and Karbon."
- "Audit only OpenAI and Claude, with 5 samples per prompt."
- "How many calls would 30 prompts on all three models take, and how long?"
- "How is the audit going?"

**Questions about the results**

The report holds the data for these, so the assistant answers from it without
running anything new:

| Question | Answered from |
|---|---|
| How often do the models mention us, and how does that compare with competitors? | Mention rate and share of voice per brand |
| Which model mentions us least? | `brands[].by_model` |
| On which prompts do we never appear, and who appears instead? | `gaps.prompts` |
| Which websites do the answers cite, and which of them are ours? | `citations.top_domains`, `top_urls` |
| Which sources sit behind the answers where competitors win? | `gaps.domains` |
| Where do we rank when the models list options? | Average rank and top-3 rate |
| How do the answers describe us: positive, neutral or negative? | Sentiment counts |
| Which brands get recommended that we aren't tracking? | `other_brands` |
| Which prompts give the least consistent answers? | Per-sample mentions in `prompts[].cells` |
| How many answers failed, and why? | `coverage` |
| How many tokens did each model use? | `usage` |

**What it can't answer yet**

- Changes over time. Each audit is one snapshot, so comparing this week with
  last week means running the same audit twice and asking the assistant to
  compare the two reports.
- What the ChatGPT, Claude or Gemini consumer apps show. The answers come from
  the APIs ([Limits](#limits)).
- The exact wording of one particular answer. Full answers are in the run's
  step outputs in AGNT5 Studio, not in the report.

## Contents

- [What you can ask](#what-you-can-ask)
- [Quick start](#quick-start)
- [Connect a client](#connect-a-client)
- [Tools](#tools)
- [How an audit works](#how-an-audit-works)
- [The report](#the-report)
- [Configuration](#configuration)
- [Cost and time](#cost-and-time)
- [Project layout](#project-layout)
- [Limits](#limits)
- [Troubleshooting](#troubleshooting)

## Quick start

You need the [AGNT5 CLI](https://agnt5.com/docs/install-cli) (signed in with
`agnt5 auth login`), [uv](https://docs.astral.sh/uv/), and an API key for at
least one of OpenAI, Anthropic or Google Gemini.

### 1. Set up the project

```bash
agnt5 create aeo-prompt-analyzer --template python/aeo-prompt-analyzer
cd aeo-prompt-analyzer
uv sync
cp .env.example .env                          # add the provider keys you have
```

### 2. Run it locally

```bash
agnt5 dev
```

Once the worker registers, `agnt5 dev` prints the MCP server's dev URL. Try
an audit from the CLI. Keep test audits small, because every answer is a paid
web-search call:

```bash
agnt5 run workflow run_aeo_audit --timeout 15m -i '{
  "brand": {"name": "Financial Cents", "domain": "financial-cents.com"},
  "competitors": [{"name": "TaxDome", "domain": "taxdome.com"}],
  "prompts": ["What is the best practice management software for a small accounting firm?"],
  "samples": 1
}'
```

### 3. Run your worker

To serve clients beyond your own machine, run the worker on a host you
choose, such as Railway or a server of your own. The worker connects out to
AGNT5, which serves the MCP server's URL, so the host needs no public URL or
open port.

1. In Studio, open the project's **Settings → Environments**. Open an
   environment's **⋯** menu, choose **Run your own workers**, select
   **Connect**, then **Create key** and copy the key.
2. On your host, set:
   - `AGNT5_ENVIRONMENT` to the environment's name.
   - `AGNT5_API_KEY_FILE` to the path of a file that holds only the key.
     Keep the key in your host's secret settings, not in the code.
   - `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` and `GEMINI_API_KEY`, for the
     providers you use, in the host's secret settings too.
3. Install the dependencies with `uv sync`, start the worker with
   `uv run python app.py`, and keep it running. It shows on the project's
   **Workers** page once it connects.

[Run workers on your own host](https://agnt5.com/docs/run/self-hosted-workers)
covers each setting, and [Run workers on Railway](https://agnt5.com/docs/integrations/railway-workers)
walks through one host.

Once the worker connects, `agnt5 mcp list --env <environment>` prints the
server's URL, `https://api.agnt5.com/mcp/<project>/<environment>/aeo`.

Providers without a key are skipped. A worker with only OpenAI and Anthropic
keys audits those two, and the report says Gemini was skipped.

## Connect a client

Every client signs in with AGNT5 before it can call a tool, and every call
runs as a durable run you can open in AGNT5 Studio.

| Client | How |
|---|---|
| claude.ai | Settings → Connectors → Add custom connector → paste the URL → sign in |
| ChatGPT | Settings → Apps & Connectors → add a connector with the URL → sign in |
| Claude Code | `agnt5 mcp connect aeo --env <environment> --client claude-code`, then `/mcp` → `aeo` → sign in |
| Cursor, VS Code, Codex | `agnt5 mcp connect aeo --env <environment> --client cursor` (or `vscode`, `codex`) |

To connect a client to your local worker instead, use `--dev` in place of
`--env <environment>`. Only you can sign in to a dev server.

If a client can't connect, `agnt5 mcp check aeo --env <environment>` probes
the server the way a client does and names the step that fails.

## Tools

| Tool | What it does | Returns |
|---|---|---|
| `suggest_prompts` | Drafts buying-intent prompts for a category. It never names your brand, so the answers show whether models bring it up unprompted. | `{prompts: [...]}` |
| `estimate_audit` | Counts the model calls an audit makes and estimates its duration, so the assistant can confirm before spending. | Calls per model, total calls, minutes |
| `run_aeo_audit` | Runs the audit. A call returns a run handle at once; the client follows it with the built-in `get_run` tool, and claude.ai and ChatGPT show a live run card. | The report |

`run_aeo_audit` arguments:

| Argument | Required | Default | Description |
|---|---|---|---|
| `brand` | yes | | `{name, domain, aliases?}`, the brand you're auditing |
| `prompts` | yes | | Buyer questions, up to 50 |
| `competitors` | | `[]` | Brands to compare against, up to 10, each `{name, domain, aliases?}` |
| `models` | | One per provider with a key | `provider/model` names, for example `["openai/gpt-6-luna"]` |
| `samples` | | `3` | How many times each model answers each prompt (1–5) |
| `web_search` | | `true` | Let models search the web |

## How an audit works

```
run_aeo_audit
 1. prepare      validate the input; pick the models whose API key is set
 2. ask          every prompt × model × sample, in parallel (4 at a time per provider)
 3. extract      a second model call reads each answer: recommendation order, sentiment
 4. report       aggregate in code and return the report
```

- **Each answer is its own checkpointed step**, keyed by model, prompt and
  sample. After a crash the run resumes at the next missing answer.
- **Failures stay contained.** Rate limits and server errors are retried with
  backoff. A rejected key or empty balance fails that model's answers at once,
  with no retries and no extra spend, and the rest of the audit carries on.
  The report's `coverage` section shows what was collected.
- **Answers are the model's own.** Prompts go to each model with no system
  prompt, through AGNT5's `lm.generate` with its built-in web search. The one
  exception is described under [Limits](#limits).
- **The evidence is kept.** Each answer's full text, its links and the searches
  the model ran are in the run's step outputs in AGNT5 Studio.

## The report

`run_aeo_audit` returns one JSON object. `summary_markdown` holds the headline
tables, ready to show in chat; the rest is the data behind them.

| Field | Contents |
|---|---|
| `brands[]` | Per brand, overall and per model: mention rate, share of voice, citation rate, average rank, top-3 rate, sentiment counts |
| `prompts[].cells` | Per prompt and model: samples mentioning each brand, your best rank, top cited domains |
| `citations` | The most-cited domains and URLs, with the tracked brand that owns each domain |
| `gaps` | Prompts where a competitor appears and you never do, and the sources behind those answers |
| `other_brands` | Brands the answers recommend that you don't track |
| `coverage` | Answered, empty and failed answers per model, with error messages |
| `usage` | Input and output tokens per model, for working out cost |
| `audit` | The inputs, the models used, any models skipped, start and finish times |
| `notes` | What the numbers do and don't mean |

### Definitions

Every rate is over **answered** responses. Failed calls are excluded and
reported under `coverage`.

| Metric | Definition |
|---|---|
| Mention rate | Answers that name the brand ÷ answered. A name, alias or domain in the prose counts. |
| Citation rate | Answers that link a page on the brand's domain or a subdomain ÷ answered |
| Share of voice | Answers mentioning the brand ÷ mentions of all tracked brands |
| Rank | The brand's place in the answer's recommendation list, 1 being first |
| Top-3 rate | Answers ranking the brand 1–3 ÷ answered |
| Sentiment | How answers that mention the brand portray it: positive, neutral or negative |

Mentions and citations are matched in code
([matching.py](src/aeo_analyzer/matching.py)), never by a model. Whole words
only, and URLs and email addresses don't count as mentions. A link's own text,
such as `[hubspot.com](…)`, counts as a citation, not a mention. Subdomains
count as the brand's domain; lookalikes such as `hubspot.com.example.net`
don't. Rank and sentiment come from the extraction call
([extract.py](src/aeo_analyzer/extract.py)).

## Configuration

Set these in `.env` for `agnt5 dev`, or in your host's secret settings where the worker runs.

| Variable | Default | Purpose |
|---|---|---|
| `OPENAI_API_KEY` | | Enables OpenAI answers. Also needed by the extraction and suggestion models, which default to OpenAI. |
| `ANTHROPIC_API_KEY` | | Enables Claude answers |
| `GEMINI_API_KEY` or `GOOGLE_API_KEY` | | Enables Gemini answers |
| `AEO_OPENAI_MODEL` | `openai/gpt-6-luna` | OpenAI model to audit |
| `AEO_ANTHROPIC_MODEL` | `anthropic/claude-sonnet-5-5` | Claude model to audit |
| `AEO_GOOGLE_MODEL` | `google/gemini-4-hydrogen` | Gemini model to audit |
| `AEO_EXTRACTOR_MODEL` | `openai/gpt-6-luna` | Reads each answer for rank and sentiment |
| `AEO_SUGGESTER_MODEL` | `openai/gpt-6-luna` | Drafts prompts for `suggest_prompts` |
| `AEO_PROVIDER_CONCURRENCY` | `4` | Answers in flight per provider |
| `AEO_EXTRACT_CONCURRENCY` | `8` | Extraction calls in flight |

The defaults use one model per provider: the one a buyer most likely meets in
that provider's own assistant. More samples are worth more than more models:
answers vary between asks, and three samples per model give a rate you can
trust.

## Cost and time

An audit makes two model calls per answer: the answer itself, with web search,
and the extraction call, without.

| Audit | Answers | Model calls | Rough duration |
|---|---|---|---|
| 5 prompts × 2 models × 1 sample | 10 | 20 | 2 minutes |
| 20 prompts × 2 models × 3 samples | 120 | 240 | 11 minutes |
| 20 prompts × 3 models × 3 samples | 180 | 360 | 11 minutes |

Providers run side by side, so adding a model adds calls but little time.
Web search makes inputs large: in testing, an OpenAI answer read about 27,000
input tokens and a Claude answer about 14,000. The `usage` section of each
report gives the real token counts, so you can price an audit with your own
rates. Ask the assistant to run `estimate_audit` before a large audit.

## Project layout

```
app.py                       worker entry point; importing server.py publishes the MCP server
agnt5.yaml                   AGNT5 project config; names the "aeo" MCP server
src/aeo_analyzer/
  server.py                  the MCP server and its three tools
  workflows.py               run_aeo_audit: prepare, ask, extract, report
  providers.py               ask_model: one question to one model, with web search
  extract.py                 extract_positioning: recommendation order and sentiment
  functions.py               suggest_prompts, estimate_audit
  matching.py                mentions, citations and domain ownership, in code
  report.py                  metrics, the summary and the size limit
  inputs.py                  input validation and the tools' argument schemas
  config.py                  models, concurrency and limits
```

## Limits

- **API answers, not the consumer apps.** Answers come from each provider's API
  with web search on. They approximate what the ChatGPT, Claude and Gemini apps
  show a signed-in user, but they aren't the same.
- **Claude is asked to link its sources.** Claude's web-search answers come
  back without source URLs, so Claude gets one extra instruction: link the
  pages it used. It asks for links only, not different content. OpenAI links
  its sources without being asked, and Gemini's sources come back with its
  answers. A citation is a page the answer links or a source the provider
  returns.
- **A citation is a link, not an endorsement.** A domain counts as cited when
  an answer links one of its pages.
- **Answers vary between asks.** Treat small differences in rates as noise,
  especially with one sample.
- **Generic names can over-match.** A brand called "Close" or "Notion" can
  match ordinary words. Add aliases and the domain to be precise.
- **Size.** Up to 50 prompts, 10 competitors and 5 samples per audit. The
  report stays under the 100,000-character limit for MCP tool output. On very
  large audits it trims detail and lists what it trimmed under `trimmed`.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| The run fails with "Missing API keys for …" | A model you named has no key. Set it where the worker runs and restart the worker, or leave that model out. |
| The run fails with "No provider API key is set" | No provider has a key. Set at least one. |
| One model's answers all fail with 401 | That provider rejected the key. Replace it, then restart the worker. |
| Gemini answers fail with 402 | The Gemini project is out of prepaid credits. Top it up in Google AI Studio. |
| A changed key has no effect | A running worker keeps the value it started with. Restart it. |
| A client can't connect | Run `agnt5 mcp check aeo --env <environment>`. It names the failing step. |
| The audit seems stuck | Ask the assistant for the run's status (it calls `get_run`), or open the run in AGNT5 Studio. |

## Credits

Brand-matching rules follow [OpenSEO](https://github.com/every-app/open-seo)
(MIT, © Every App).
