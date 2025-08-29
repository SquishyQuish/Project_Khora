# khora_rsi_c_working/kernel/tools/ingest_archive.py
import asyncio
import logging
import sys
import yaml
import importlib
from pathlib import Path
from dotenv import load_dotenv
import os
import time
import argparse
import json
import re
from typing import Any

# Add project root to sys.path to allow kernel imports
project_root = Path(__file__).resolve().parents[2]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from kernel.core.noetic_bus import NoeticBus
from kernel.services.neo4j_driver_service import Neo4jDriverService
from kernel.services.embedding_service import EmbeddingService
from kernel.services.ekg_interaction_service import EKGInteractionService
from kernel.agents.fact_extractor_agent import FactExtractorAgent
from kernel.agents.pattern_synthesizer_agent import PatternSynthesizerAgent

# Configure logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("ArchiveIngestor")
logging.getLogger("neo4j").setLevel(logging.WARNING)
logging.getLogger("sentence_transformers").setLevel(logging.WARNING)


class MinimalKernel:
    """A lightweight container to set up essential services for the ingestion script."""
    def __init__(self):
        self.bus = NoeticBus()
        self.neo4j_driver = None
        self.embedding_service = None
        self.ekg_service = None
        self.fact_extractor = None
        self.pattern_synthesizer = None

    async def startup(self):
        logger.info("Starting up minimal kernel for ingestion...")
        load_dotenv(project_root / ".env")
        self.bus.start()

        # Neo4j Driver
        neo4j_config = {
            "uri": os.environ.get("NEO4J_URI"),
            "user": os.environ.get("NEO4J_USER"),
            "password": os.environ.get("NEO4J_PASSWORD"),
            "database": os.environ.get("NEO4J_DATABASE", "neo4j")
        }
        self.neo4j_driver = Neo4jDriverService(name="IngestNeo4jDriver", neo4j_config=neo4j_config)
        await self.neo4j_driver.connect()

        # Core Services (instantiated directly, not via config)
        self.embedding_service = EmbeddingService(name="EmbeddingService", bus=self.bus)
        await self.embedding_service.async_setup()
        
        self.ekg_service = EKGInteractionService(name="EKGInteractionService", bus=self.bus, neo4j_driver_service=self.neo4j_driver)

        # We need a model service to run the agents
        from kernel.core.chimera_model_service import ChimeraModelService
        self.model_service = ChimeraModelService(bus=self.bus)

        # ARCHITECTURAL INTENT: A minimal kernel must still be a WHOLE kernel.
        # We must instantiate all dependencies required by the agents we use.
        from kernel.services.ekg_seer_service import EKGSeerService
        self.seer_service = EKGSeerService(name="EKGSeerService", bus=self.bus)

        from kernel.services.reality.arbor_system import ArborSystem
        self.arbor_system = ArborSystem(name="ArborSystem", bus=self.bus, gene_id="ARBOR_SYSTEM_PROMPT")
        # The ArborSystem also needs its gene and EKG sync to function correctly.
        await self.arbor_system.async_setup()
        await self.arbor_system.sync_from_ekg()

        # Agents
        self.fact_extractor = FactExtractorAgent(name="FactExtractorAgent", bus=self.bus, gene_id="FACT_EXTRACTOR_AGENT_PROMPT")
        await self.fact_extractor.async_setup()

        self.pattern_synthesizer = PatternSynthesizerAgent(name="PatternSynthesizerAgent", bus=self.bus, gene_id="PATTERN_SYNTHESIZER_AGENT_PROMPT")
        await self.pattern_synthesizer.async_setup()

        from kernel.agents.memory_weaver_agent import MemoryWeaverAgent
        self.memory_weaver = MemoryWeaverAgent(name="MemoryWeaverAgent", bus=self.bus, gene_id="MEMORY_WEAVER_AGENT_PROMPT", embedding_service=self.embedding_service)
        await self.memory_weaver.async_setup()

        logger.info("Minimal kernel is online.")

    def _construct_prompt_object(self, gene_data: dict) -> Any:
        from kernel.core.system_prompt_models import SystemPrompt, SystemPromptExecutionParameters
        return SystemPrompt(
            persona=gene_data["persona"],
            reasoning_protocol=gene_data["reasoning_protocol"],
            cognitive_architecture=gene_data["cognitive_architecture"],
            execution_parameters=SystemPromptExecutionParameters(**gene_data.get("execution_parameters", {})),
        )

    async def shutdown(self):
        logger.info("Shutting down minimal kernel...")
        await self.bus.stop()
        if self.neo4j_driver:
            await self.neo4j_driver.close()
        logger.info("Shutdown complete.")


class ArchiveIngestor:
    # ARCHITECTURAL INTENT: Define a concurrency limit to prevent overwhelming API rate limits
    # and system resources. This value can be tuned based on performance.
    CONCURRENCY_LIMIT = 20

    def __init__(self, kernel: MinimalKernel, archive_path: Path):
        self.kernel = kernel
        self.archive_path = archive_path

    async def run_ingestion(self):
        logger.info(f"Reading noetic archive from {self.archive_path}...")
        
        if not self.archive_path.is_file():
            logger.critical(f"FATAL: The specified archive file does not exist or is not a file.")
            logger.critical(f"Checked path: {self.archive_path.resolve()}")
            return

        with open(self.archive_path, 'r', encoding='utf-8') as f:
            content = f.read()

        version_markers = re.findall(r'([vV]\d+\.\d+.*?)\n', content)
        document_texts = re.split(r'[vV]\d+\.\d+.*?\n', content)
        
        documents_to_process = list(zip(version_markers, document_texts[1:])) if len(document_texts) > len(version_markers) else []

        if not documents_to_process:
            logger.critical("FATAL: No version markers (e.g., 'v27.2') found. Cannot split into documents.")
            return

        logger.info(f"Successfully chunked the archive into {len(documents_to_process)} documents.")
        
        semaphore = asyncio.Semaphore(self.CONCURRENCY_LIMIT)

        # --- PHASE 1: Parallel Holon Creation ---
        logger.info(f"--- Phase 1: Creating {len(documents_to_process)} Holons with concurrency limit of {self.CONCURRENCY_LIMIT} ---")
        creation_tasks = []
        for title, text in documents_to_process:
            task = asyncio.create_task(self._create_holon_for_document(title.strip(), text.strip(), semaphore))
            creation_tasks.append(task)
        
        results = await asyncio.gather(*creation_tasks, return_exceptions=True)
        
        holon_map = {}
        for i, res in enumerate(results):
            if isinstance(res, Exception):
                logger.error(f"Task for document '{documents_to_process[i][0]}' failed: {res}")
            elif res:
                holon_map[documents_to_process[i][0].strip()] = res

        logger.info(f"--- Phase 1 Complete: Successfully created {len(holon_map)} primary Holons. ---")

        # --- PHASE 2: Parallel Relationship Weaving ---
        logger.info(f"--- Phase 2: Weaving relationships for {len(holon_map)} Holons with concurrency limit of {self.CONCURRENCY_LIMIT} ---")
        weaving_tasks = []
        for title, holon_id in holon_map.items():
            task = asyncio.create_task(self._weave_relationships_for_holon(title, holon_id, semaphore))
            weaving_tasks.append(task)
            
        weaving_results = await asyncio.gather(*weaving_tasks, return_exceptions=True)
        
        total_links_created = sum(res for res in weaving_results if isinstance(res, int))
        failed_weaves = sum(1 for res in weaving_results if not isinstance(res, int))

        logger.info(f"--- Phase 2 Complete: Forged {total_links_created} relationships. {failed_weaves} weaving tasks failed. ---")
        logger.info("Noetic Atlas ingestion complete.")

    async def _create_holon_for_document(self, title: str, text: str, semaphore: asyncio.Semaphore) -> str | None:
        """Worker task to create a single Holon, respecting the semaphore."""
        async with semaphore:
            if not text:
                logger.warning(f"Skipping empty document section for title: '{title}'")
                return None
            
            logger.info(f"Processing document: '{title}'")
            try:
                synthesis_mandate = {
                    "operation": "compress_event_to_holon",
                    "omega_thread_data": {"user_prompt": f"Summarize '{title}'.", "omega_thread_synthesis": text[:8000]}
                }
                synthesis_response = await self.kernel.bus.send_request_and_wait("ArchiveIngestor", "PatternSynthesizerAgent", "INVOKE_REQUEST", synthesis_mandate, timeout=300)

                if synthesis_response.get("status") != "SUCCESS":
                    raise RuntimeError(f"Synthesis failed: {synthesis_response.get('message')}")
                
                holon_data = synthesis_response["holon_data"]
                summary_text = f"{holon_data['handle']}: {holon_data['summary']}"
                
                embedding_res = await self.kernel.bus.send_request_and_wait("ArchiveIngestor", "EmbeddingService", "GET_EMBEDDING_REQUEST", {"text": summary_text})
                embedding = embedding_res.get("embedding")

                # ARCHITECTURAL INTENT: Harden the worker against embedding failures.
                # If the embedding is None, we must not create a flawed node. We will log the
                # failure and return None, ensuring that only complete, valid Holons are
                # added to the EKG. This satisfies the strict precondition of the GraphStewardService.
                if not embedding:
                    logger.error(f"Failed to retrieve a valid embedding for Holon '{title}'. Skipping node creation.")
                    return None

                query = "CREATE (h:NoeticHolon {handle: $handle, summary: $summary, embedding: $embedding, source_document: $source_document, strength: 5.0, timestamp: timestamp() / 1000.0}) RETURN elementId(h) AS holon_id"
                params = {"handle": holon_data['handle'], "summary": holon_data['summary'], "embedding": embedding, "source_document": title}
                
                result = await self.kernel.ekg_service._execute_query(query, params)
                return result[0]['holon_id'] if result else None
            except Exception as e:
                logger.error(f"Error creating Holon for '{title}': {e}", exc_info=False) # Keep log clean
                return None # Return None on failure

    async def _weave_relationships_for_holon(self, title: str, holon_id: str, semaphore: asyncio.Semaphore) -> int:
        """Worker task to weave relationships for a single Holon."""
        async with semaphore:
            logger.info(f"Weaving relationships for: '{title}'")
            try:
                weaving_mandate = {"operation": "trace_conceptual_evolution", "holon_id": holon_id}
                weaving_response = await self.kernel.bus.send_request_and_wait("ArchiveIngestor", "MemoryWeaverAgent", "INVOKE_REQUEST", weaving_mandate, timeout=180)
                
                if weaving_response.get("status") == "SUCCESS":
                    return weaving_response.get("links_created", 0)
                else:
                    logger.error(f"Failed to weave for '{title}': {weaving_response.get('message')}")
                    return 0
            except Exception as e:
                logger.error(f"Exception while weaving for '{title}': {e}", exc_info=False)
                return 0


async def main():
    parser = argparse.ArgumentParser(description="Aethelgard Noetic Archive Ingestor")
    parser.add_argument(
        "archive_file",
        type=str,
        help="Path to the aggregated_documents.txt file.",
    )
    args = parser.parse_args()

    kernel = MinimalKernel()
    try:
        await kernel.startup()
        ingestor = ArchiveIngestor(kernel, Path(args.archive_file))
        await ingestor.run_ingestion()
    finally:
        await kernel.shutdown()


if __name__ == "__main__":
    asyncio.run(main())