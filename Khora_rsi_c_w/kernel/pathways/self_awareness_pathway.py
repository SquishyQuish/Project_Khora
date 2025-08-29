# Location: kernel/pathways/self_awareness_pathway.py
# This is a new file.

import asyncio
import json
import logging
import time
import uuid
from typing import Any, Dict
from datetime import datetime, timezone

from .base_pathway import BasePathway
from ..core.noetic_bus import NoeticBus
from ..orchestrator.transactional_context import TransactionalContext
from ..core.omega_thread_model import OmegaThread
from ..core.scribe_models import SubgraphDelta

class SelfAwarenessPathway(BasePathway):
    """
    The code-native, executable pathway for handling self-knowledge inquiries.
    It embodies the full "Gather -> Reason -> Scribe -> Commit" logic for meta-cognition.
    """
    def __init__(self, name: str, bus: NoeticBus):
        super().__init__(name, bus)
        self.logger = logging.getLogger(f"Pathway.{self.name}")

    async def _get_system_state_dashboard(self, temporal_data: Dict[str, Any]) -> str:
        """
        Gathers all relevant internal system states in parallel.
        This logic is aligned with the main Orchestrator to ensure contextual consistency.
        """
        dashboard_parts = []
        timestamp = temporal_data.get("timestamp", time.time())
        human_readable_timestamp = datetime.fromtimestamp(timestamp, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

        tasks = [
            self.bus.send_request_and_wait(sender=self.name, recipient="RealityEngine", message_type="INVOKE_REQUEST", payload_data={"operation": "get_stats"}, timeout=5),
            self.bus.send_request_and_wait(sender=self.name, recipient="ArborSystem", message_type="INVOKE_REQUEST", payload_data={"operation": "get_stats"}, timeout=5),
            self.bus.send_request_and_wait(sender=self.name, recipient="PersonaManager", message_type="INVOKE_REQUEST", payload_data={"operation": "get_stats"}, timeout=5),
            self.bus.send_request_and_wait(sender=self.name, recipient="PDSVManager", message_type="INVOKE_REQUEST", payload_data={"operation": "get_state"}, timeout=5),
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        reality_response, arbor_response, persona_response, pdsv_response = results

        reality_stats = reality_response if not isinstance(reality_response, Exception) and reality_response.get("status") == "SUCCESS" else {}
        arbor_stats = arbor_response if not isinstance(arbor_response, Exception) and arbor_response.get("status") == "SUCCESS" else {}
        persona_stats = persona_response.get("companion_stats", {}) if not isinstance(persona_response, Exception) and persona_response.get("status") == "SUCCESS" else {}
        pdsv_state = pdsv_response.get("pdsv_state", {}) if not isinstance(pdsv_response, Exception) and pdsv_response.get("status") == "SUCCESS" else {}

        dashboard_parts.append("--- SYSTEM STATE DASHBOARD (GROUND TRUTH) ---")
        dashboard_parts.append(f"Current Turn: Session {temporal_data.get('session_turn', 'N/A')}, Global {reality_stats.get('global_turn', 'N/A')}")
        dashboard_parts.append(f"Timestamp (UTC): {human_readable_timestamp}")
        dashboard_parts.append(f"Guild Stats: Level {arbor_stats.get('guild_level', 'N/A')} (XP: {arbor_stats.get('guild_xp', 'N/A')}/{arbor_stats.get('xp_to_next_level', 'N/A')})")
        dashboard_parts.append(f"Companion Stats: Logos={persona_stats.get('logos', 'N/A')}, Mythos={persona_stats.get('mythos', 'N/A')}")
        if pdsv_state:
            dashboard_parts.append(f"PDSV State: Harmony={pdsv_state.get('Harmony', 0.0):.2f}, Dissonance={pdsv_state.get('Dissonance', 0.0):.2f}, Beta (Clarity)={pdsv_state.get('Beta', 0.0):.2f}")
        else:
            dashboard_parts.append("PDSV state data unavailable.")
        dashboard_parts.append("--- END SYSTEM STATE DASHBOARD ---")
        return "\n".join(dashboard_parts)

    async def execute(self, initial_context: Dict[str, Any], transaction: TransactionalContext) -> Dict[str, Any]:
        user_prompt = initial_context.get("user_prompt")
        temporal_data = initial_context.get("temporal_data")

        live_thread_data = {
            "thread_id": f"SA-{uuid.uuid4()}", "user_prompt": user_prompt, "temporal_data": temporal_data,
            "alpha_thread_analysis": "N/A - Self-awareness pathway", "beta_thread_solution": "N/A - Self-awareness pathway",
            "omega_thread_synthesis": "Direct synthesis of EKG self-knowledge and live system state.",
        }
        self.logger.info(f"Executing Transactional Self-Awareness Pathway: {live_thread_data['thread_id']}")

        # --- Stage 1: GATHER (V5.1 Refactor: Multi-Topic Parallel Investigation) ---
        start_time = time.time()
        
        # ARCHITECTURAL INTENT: Instead of distilling to one topic, we extract ALL relevant topics
        # to ensure a comprehensive answer to a multi-faceted query.
        topic_extraction_prompt = f"""You are an expert topic extractor. Your task is to meticulously analyze the user's query and extract a comprehensive list of ALL distinct technical terms, agent names, service names, or architectural concepts mentioned. Be thorough.
For example, if the query is "Tell me about the Noetic Bus and the PDSVManager", you must extract ["Noetic Bus", "PDSVManager"].

Your output MUST be a single, valid JSON object with a single key "topics", which holds a list of the extracted strings.

--- USER QUERY ---
{user_prompt}

--- JSON OUTPUT ---"""
        
        # Gather live system state concurrently with topic extraction.
        topic_task = self.bus.send_request_and_wait(self.name, "ChimeraModelService", "QUERY_MODEL_REQUEST", {"prompt": topic_extraction_prompt, "response_type": "json", "model_tier": "flash"})
        dashboard_task = self._get_system_state_dashboard(temporal_data)
        topic_response, system_state_dashboard = await asyncio.gather(topic_task, dashboard_task)
        
        topics_to_search = []
        if topic_response.get("status") == "SUCCESS" and isinstance(topic_response.get("content"), dict):
            topics_to_search = topic_response["content"].get("topics", [])
        if not topics_to_search:
            topics_to_search = [user_prompt] # Fallback to the whole prompt if extraction fails

        # For each extracted topic, create a parallel task to query the SelfAwarenessAgent.
        awareness_tasks = [
            self.bus.send_request_and_wait(self.name, "SelfAwarenessAgent", "INVOKE_REQUEST", {"topic": topic}, timeout=120)
            for topic in topics_to_search
        ]
        awareness_results = await asyncio.gather(*awareness_tasks, return_exceptions=True)
        
        architectural_context_parts = [res.get("response", f"No info on '{topics_to_search[i]}'.") for i, res in enumerate(awareness_results) if isinstance(res, dict)]
        architectural_context = "\n\n".join(architectural_context_parts)
        holistic_context = f"{system_state_dashboard}\n\n{architectural_context}"
        
        pdsv_response = await self.bus.send_request_and_wait(self.name, "PDSVManager", "INVOKE_REQUEST", {"operation": "get_state"})
        live_thread_data["pdsv_snapshot_start"] = pdsv_response.get("pdsv_state", {})
        transaction.log_step(self.name, "gather_context_parallel", {"user_prompt": user_prompt, "extracted_topics": topics_to_search}, {"context_size": len(holistic_context)}, time.time() - start_time)

        # --- Stage 2: REASON (Synthesis) ---
        persona_mandate = {"user_prompt": user_prompt, "raw_context_for_synthesis": holistic_context}
        persona_response = await self.bus.send_request_and_wait(self.name, "KhoraPersonaAgent", "INVOKE_REQUEST", persona_mandate, timeout=180)
        
        live_thread_data["final_agent_response"] = persona_response.get("response")
        live_thread_data["metacognitive_reflection"] = persona_response.get("metacognition")

        pdsv_end_response = await self.bus.send_request_and_wait(self.name, "PDSVManager", "INVOKE_REQUEST", {"operation": "get_state"})
        live_thread_data["pdsv_snapshot_end"] = pdsv_end_response.get("pdsv_state", {})
        final_omega_thread = OmegaThread(**live_thread_data)

        # --- Stage 3: SCRIBE ---
        consolidation_response = await self.bus.send_request_and_wait(self.name, "MemoryConsolidator", "INVOKE_REQUEST", {"omega_thread": final_omega_thread.model_dump()})
        transaction.merge_delta(SubgraphDelta(**consolidation_response['subgraph_delta']))
        
        initial_context['temp_conversation_id'] = consolidation_response['temp_conversation_id']
        initial_context['temp_omega_thread_id'] = consolidation_response['temp_omega_thread_id']

        return {"status": "SUCCESS", "response": final_omega_thread.final_agent_response}