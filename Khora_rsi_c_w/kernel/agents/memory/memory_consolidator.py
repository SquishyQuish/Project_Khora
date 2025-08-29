# khora_rsi_c_working/kernel/agents/memory/memory_consolidator.py
import json
import time
from datetime import datetime
import hashlib
from typing import Any, Dict, Optional

from ..base_agent import BaseAgent
from ...core.noetic_bus import NoeticBus
from ...core.omega_thread_model import OmegaThread # NEW IMPORT
import asyncio # NEW IMPORT
from ...core.scribe_sdk import Scribe
from ...core.scribe_models import SubgraphDelta

# khora_rsi_c_working/kernel/agents/memory/memory_consolidator.py
import json
import time
from typing import Any, Dict

from ..base_transactional_agent import BaseTransactionalAgent, Scribe
from ...core.noetic_bus import NoeticBus
from ...core.omega_thread_model import OmegaThread

class MemoryConsolidator(BaseTransactionalAgent):
    """
    (Khora V6+ Refactor) A pure transactional agent that scribes the core
    cognitive event (Conversation and OmegaThread) into the active transaction.
    It adheres to the Scribe's Mandate.
    """

    def __init__(self, name: str, bus: NoeticBus, gene_id: str):
        super().__init__(name, bus, gene_id)
        self.logger.info(f"[{self.name}] Initialized as a pure transactional Scribe.")

    async def invoke_transactional(self, mandate: Dict[str, Any], scribe: Scribe) -> Dict[str, Any]:
        """
        Creates the SubgraphDelta for the core Conversation and OmegaThread nodes
        from a completed in-memory OmegaThread object.
        """
        omega_thread_data = mandate.get("omega_thread")
        if not omega_thread_data:
            return {"status": "ERROR", "message": "Mandate missing 'omega_thread' data."}
        
        omega_thread = OmegaThread(**omega_thread_data)
        self.logger.info(f"[{self.name}] Scribing delta for OmegaThread: {omega_thread.thread_id}")

        # --- Scribe the Conversation Node ---
        convo_props = {
            "user_input": omega_thread.user_prompt,
            "ai_response": omega_thread.final_agent_response,
            "timestamp": omega_thread.temporal_data.get("timestamp", time.time()),
            "global_turn": omega_thread.temporal_data.get("global_turn", -1),
            "session_turn": omega_thread.temporal_data.get("session_turn", -1),
        }
        temp_convo_id = scribe.add_node(labels=["Conversation"], properties=convo_props)

        # --- Scribe the OmegaThread Node ---
        omega_props = {
            "thread_id": omega_thread.thread_id,
            "pdsv_snapshot_start_json": json.dumps(omega_thread.pdsv_snapshot_start),
            "pdsv_snapshot_end_json": json.dumps(omega_thread.pdsv_snapshot_end),
            "alpha_thread_analysis": omega_thread.alpha_thread_analysis,
            "beta_thread_solution": omega_thread.beta_thread_solution,
            "omega_thread_synthesis": omega_thread.omega_thread_synthesis,
            "metacognitive_reflection": omega_thread.metacognitive_reflection,
        }
        temp_omega_id = scribe.add_node(labels=["OmegaThread"], properties=omega_props)

        # --- Scribe the Relationship ---
        scribe.add_relationship(temp_convo_id, temp_omega_id, "HAS_COGNITIVE_TRACE", {})

        self.logger.info(f"Successfully scribed delta for core cognitive event {omega_thread.thread_id}.")
        
        # Return the temporary IDs so the Orchestrator can pass them to subsequent steps
        return {
            "status": "SUCCESS",
            "message": "Core cognitive event delta created.",
            "temp_conversation_id": temp_convo_id,
            "temp_omega_thread_id": temp_omega_id
        }
