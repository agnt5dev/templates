"""Worker entry point for the AEO Prompt Analyzer.

Importing aeo_analyzer.server publishes the `aeo` MCP server: a worker
publishes only the servers defined in modules it imports.
"""
import asyncio
import logging
import sys

from agnt5 import Worker

from aeo_analyzer.extract import extract_positioning
from aeo_analyzer.functions import estimate_audit, suggest_prompts
from aeo_analyzer.providers import ask_model
from aeo_analyzer.server import aeo  # noqa: F401  (publishes the "aeo" MCP server)
from aeo_analyzer.workflows import prepare_audit, run_aeo_audit

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")


async def main() -> int:
    worker = Worker(
        service_name="aeo-prompt-analyzer",
        service_version="0.1.0",
        functions=[ask_model, extract_positioning, prepare_audit, suggest_prompts, estimate_audit],
        workflows=[run_aeo_audit],
    )
    await worker.run()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
