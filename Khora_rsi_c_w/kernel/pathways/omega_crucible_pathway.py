# kernel/pathways/omega_crucible_pathway.py
import asyncio
import json
import logging
import time
import uuid
from typing import Any, Dict, Optional

from .base_pathway import BasePathway
from ..core.noetic_bus import NoeticBus
from ..orchestrator.transactional_context import TransactionalContext
from ..core.omega_thread_model import OmegaThread
from ..core.scribe_models import SubgraphDelta

class OmegaCruciblePathway(BasePathway):
    """
    The code-native, executable implementation of the Omega Crucible cognitive cycle.
    This pathway embodies the full "Gather -> Reason -> Scribe" logic, returning
    the final response and leaving the "Commit" stage to the Conductor.
    """
    def __init__(self, name: str, bus: NoeticBus):
        super().__init__(name, bus)
        self.logger = logging.getLogger(f"Pathway.{self.name}")

    async def _forge_holistic_context(self, user_prompt: str, conversational_context: Optional[str] = None) -> Dict[str, Any]:
        self.logger.info(" -> Forging holistic context with Attentive Mind & HyDE protocol...")
        context_data = {}
        try:
            # --- ARCHITECTURAL INTENT: Topical Scoping (The Precision Chisel) ---
            # This is the first step. We distill the user's prompt into precise keywords.
            topic_extraction_prompt = f"Extract a short, concise list of 2-3 main topic keywords from the following user prompt. Your output MUST be a JSON object with a single key 'keywords' which is a list of strings. Prompt: \"{user_prompt}\""
            topic_res = await self.bus.send_request_and_wait(
                self.name, "ChimeraModelService", "QUERY_MODEL_REQUEST",
                {"prompt": topic_extraction_prompt, "response_type": "json", "model_tier": "flash"}
            )
            topic_keywords = []
            if topic_res.get("status") == "SUCCESS" and isinstance(topic_res.get("content"), dict):
                topic_keywords = topic_res["content"].get("keywords", [])
            
            # --- UPGRADE: HyDE (Hypothetical Document Embedding) Generation ---
            hyde_prompt = f"Generate a detailed, hypothetical answer to the following user query. This answer should be what you'd expect to find in a perfect document responding to the query. Query: \"{user_prompt}\""
            hyde_res = await self.bus.send_request_and_wait(
                self.name, "ChimeraModelService", "QUERY_MODEL_REQUEST",
                {"prompt": hyde_prompt, "response_type": "text", "model_tier": "flash"}
            )
            hyde_answer = hyde_res.get("content", user_prompt) if hyde_res.get("status") == "SUCCESS" else user_prompt
            self.logger.info(f"HyDE generated hypothetical answer for embedding.")

            # --- Step 1: Gather raw data and embeddings in parallel ---
            # We now need FOUR embeddings: original query, HyDE answer, keywords, and historical data.
            original_embedding_task = self.bus.send_request_and_wait(self.name, "EmbeddingService", "GET_EMBEDDING_REQUEST", {"text": user_prompt})
            hyde_embedding_task = self.bus.send_request_and_wait(self.name, "EmbeddingService", "GET_EMBEDDING_REQUEST", {"text": hyde_answer})
            # Combine keywords into a single string for embedding
            keyword_embedding_task = self.bus.send_request_and_wait(self.name, "EmbeddingService", "GET_EMBEDDING_REQUEST", {"text": " ".join(topic_keywords)}) if topic_keywords else asyncio.sleep(0, result=None)
            
            history_query = "MATCH (c:Conversation) RETURN elementId(c) AS id, coalesce(c.user_input, '') AS user, coalesce(c.ai_response, '') AS ai"
            history_task = self.bus.send_request_and_wait(self.name, "EKGInteractionService", "EXECUTE_QUERY", {"query": history_query}, timeout=120)
            
            embedding_res, hyde_embedding_res, keyword_embedding_res, history_res = await asyncio.gather(original_embedding_task, hyde_embedding_task, keyword_embedding_task, history_task, return_exceptions=True)
            
            original_query_embedding = embedding_res.get("embedding") if isinstance(embedding_res, dict) else None
            hyde_query_embedding = hyde_embedding_res.get("embedding") if isinstance(hyde_embedding_res, dict) else None
            keyword_query_embedding = keyword_embedding_res.get("embedding") if isinstance(keyword_embedding_res, dict) else None
            all_conversations = history_res.get("result", []) if isinstance(history_res, dict) else []

            # --- Step 2: Perform RAG (Focused & Divergent) and Triage in parallel ---
            # The focused RAG now uses the keyword embedding if available, falling back to HyDE.
            focused_embedding = keyword_query_embedding or hyde_query_embedding
            focused_rag_task = self.bus.send_request_and_wait(self.name, "MemoryWeaverAgent", "INVOKE_REQUEST", {"operation": "retrieve", "query_embedding": focused_embedding})
            divergent_rag_task = self.bus.send_request_and_wait(self.name, "MemoryWeaverAgent", "INVOKE_REQUEST", {"operation": "retrieve", "query_embedding": original_query_embedding, "top_k": 2})
            triage_mandate = {"user_prompt": user_prompt, "conversation_data": all_conversations}
            triage_task = self.bus.send_request_and_wait(self.name, "ChronosTriageAgent", "INVOKE_REQUEST", triage_mandate, timeout=300)
            
            focused_rag, divergent_rag, triage_response = await asyncio.gather(focused_rag_task, divergent_rag_task, triage_task, return_exceptions=True)
            context_data["rag_context"] = focused_rag if isinstance(focused_rag, dict) else {"error": str(focused_rag)}
            
            # --- UPGRADE: Poiesis Scribe Trigger ---
            if isinstance(focused_rag, dict) and isinstance(divergent_rag, dict):
                focused_ids = {item['id'] for item in focused_rag.get('facts', []) + focused_rag.get('memories', [])}
                divergent_memories = divergent_rag.get('memories', [])
                interference_memory = next((mem for mem in divergent_memories if mem.get('id') not in focused_ids), None)
                
                if interference_memory:
                    self.logger.info(f"Poiesis Scribe captured an interference pattern: '{interference_memory.get('title')}'")
                    musing_mandate = {
                        "internal_action": "WRITE_JOURNAL_ENTRY",
                        "content": f"[Poiesis Musing] While thinking about '{user_prompt[:50]}...', a seemingly unrelated memory surfaced: '{interference_memory.get('title')} - {interference_memory.get('summary')}'. This connection may warrant future reflection."
                    }
                    asyncio.create_task(self.bus.send_message(self.name, "KhoraPersonaAgent", "INVOKE_REQUEST", musing_mandate))

            # Step 3: Weave the long-term context
            ranked_convos = triage_response.get("ranked_conversations", []) if isinstance(triage_response, dict) else []
            weave_response = await self.bus.send_request_and_wait(self.name, "ContextWeaverService", "INVOKE_REQUEST", {"ranked_conversations": ranked_convos}, timeout=180)
            context_data["hyper_context_weave"] = weave_response.get("hyper_context_weave", "") if isinstance(weave_response, dict) else ""
            
            # --- UPGRADE: Assemble the final string with Verbatim Context Engine ---
            final_context_parts = []
            if conversational_context:
                final_context_parts.append("--- ONGOING CONVERSATIONAL CONTEXT (HIGHEST PRIORITY) ---")
                final_context_parts.append(conversational_context)
            
            final_context_parts.append(context_data['hyper_context_weave'])
            final_context_parts.append("\n--- CURRENT RAG CONTEXT ---\n" + json.dumps(context_data['rag_context'], indent=2))
            context_data["holistic_context_str"] = "\n\n".join(filter(None, final_context_parts)) # Filter out empty strings
            
            self.logger.info(" -> Holistic context successfully forged.")
            return context_data
        except Exception as e:
            self.logger.error(f"Failed to forge holistic context: {e}", exc_info=True)
            return {"rag_context": {"error": str(e)}, "hyper_context_weave": "", "holistic_context_str": "Context forging failed due to an internal error."}

    async def execute(self, initial_context: Dict[str, Any], transaction: TransactionalContext) -> Dict[str, Any]:
        user_prompt = initial_context.get("user_prompt")
        temporal_data = initial_context.get("temporal_data")
        # ARCHITECTURAL INTENT: Accept the new stateful context from the Orchestrator.
        conversational_context = initial_context.get("conversational_context")
        
        live_thread_data = {"thread_id": f"OT-{uuid.uuid4()}", "user_prompt": user_prompt, "temporal_data": temporal_data}
        self.logger.info(f"Executing Transactional Omega Pathway: {live_thread_data['thread_id']}")

        # --- Stage 1: GATHER ---
        start_time = time.time()
        # Pass the stateful context into the forging process.
        context_package = await self._forge_holistic_context(user_prompt, conversational_context)
        live_thread_data.update(context_package)
        pdsv_response = await self.bus.send_request_and_wait(self.name, "PDSVManager", "INVOKE_REQUEST", {"operation": "get_state"})
        live_thread_data["pdsv_snapshot_start"] = pdsv_response.get("pdsv_state", {})
        transaction.log_step(self.name, "gather_context", {"user_prompt": user_prompt}, context_package, time.time() - start_time)

        # --- Stage 2: REASON ---
        # This block contains the core reasoning and now logs every step to the Eidetic Trace.
        async def run_and_log_step(agent_name, operation, mandate):
            step_start_time = time.time()
            result = await self.bus.send_request_and_wait(self.name, agent_name, "INVOKE_REQUEST", mandate, timeout=300)
            duration = time.time() - step_start_time
            transaction.log_step(agent_name, operation, mandate, result, duration)
            return result

        # Veritas & Poiesis in parallel
        veritas_mandate = {"statement_to_verify": user_prompt, "holistic_context": live_thread_data["holistic_context_str"]}
        poiesis_mandate = {"goal": user_prompt, "hyper_context_weave": live_thread_data["hyper_context_weave"]}
        alpha_result, beta_result = await asyncio.gather(
            run_and_log_step("VeritasFacultyAgent", "invoke", veritas_mandate),
            run_and_log_step("PoiesisFacultyAgent", "invoke", poiesis_mandate),
            return_exceptions=True
        )
        live_thread_data["alpha_thread_analysis"] = json.dumps(alpha_result.get("verification_result", {}), indent=2) if isinstance(alpha_result, dict) else f"Veritas Error: {alpha_result}"
        live_thread_data["beta_thread_solution"] = json.dumps(beta_result.get("new_pathway", {}), indent=2) if isinstance(beta_result, dict) else f"Poiesis Error: {beta_result}"

        # Nous (Synthesis)
        synthesis_mandate = {"original_prompt": user_prompt, "alpha_thread_analysis": live_thread_data["alpha_thread_analysis"], "beta_thread_solution": live_thread_data["beta_thread_solution"]}
        synthesis_response = await run_and_log_step("NousFacultyAgent", "invoke", synthesis_mandate)
        live_thread_data["omega_thread_synthesis"] = synthesis_response.get("omega_thread_response")

        # Khora Persona (Final Response)
        persona_mandate = {"live_omega_thread": live_thread_data}
        persona_response = await run_and_log_step("KhoraPersonaAgent", "invoke", persona_mandate)
        live_thread_data["final_agent_response"] = persona_response.get("response")
        live_thread_data["metacognitive_reflection"] = persona_response.get("metacognition")

        pdsv_end_response = await self.bus.send_request_and_wait(self.name, "PDSVManager", "INVOKE_REQUEST", {"operation": "get_state"})
        live_thread_data["pdsv_snapshot_end"] = pdsv_end_response.get("pdsv_state", {})
        final_omega_thread = OmegaThread(**live_thread_data)

        # --- Stage 3: SCRIBE ---
        # The Scribe stage now happens within the agents called by the Conductor,
        # and their deltas are merged by the Conductor after each call.
        consolidation_response = await self.bus.send_request_and_wait(self.name, "MemoryConsolidator", "INVOKE_REQUEST", {"omega_thread": final_omega_thread.model_dump()})
        transaction.merge_delta(SubgraphDelta(**consolidation_response['subgraph_delta']))
        temp_convo_id = consolidation_response['temp_conversation_id']
        temp_omega_id = consolidation_response['temp_omega_thread_id']
        
        fact_mandate = {
            "omega_thread": final_omega_thread.model_dump(),
            "temp_conversation_id": temp_convo_id,
            "temp_omega_thread_id": temp_omega_id,
            "transactional_context": transaction
        }
        fact_response = await self.bus.send_request_and_wait(self.name, "FactProcessor", "INVOKE_REQUEST", fact_mandate)
        if fact_response.get("subgraph_delta"):
            transaction.merge_delta(SubgraphDelta(**fact_response['subgraph_delta']))
        
        # Pass the temp_omega_id to the context for the Eidetic Trace commit
        initial_context['temp_omega_thread_id'] = temp_omega_id
        initial_context['temp_conversation_id'] = temp_convo_id

        return {"status": "SUCCESS", "response": final_omega_thread.final_agent_response}