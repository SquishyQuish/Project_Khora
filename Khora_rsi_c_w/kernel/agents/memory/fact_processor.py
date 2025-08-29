# khora_rsi_c_working/kernel/agents/memory/fact_processor.py
import asyncio
from typing import Any, Dict, List, Tuple
import numpy as np

from ..base_transactional_agent import BaseTransactionalAgent, Scribe
from ...orchestrator.transactional_context import TransactionalContext

class FactProcessor(BaseTransactionalAgent):
    """
    (Khora V6+ Refactor) A pure transactional agent responsible for the complete
    lifecycle of LearnedFact nodes. It adheres to the Scribe's Mandate.
    """
    CONFLICT_THRESHOLD = 0.95 # High threshold for semantic conflict

    def __init__(self, name: str, bus: Any, gene_id: str):
        super().__init__(name, bus, gene_id)
        self.logger.info(f"[{self.name}] Initialized as the transactional guardian of factual integrity.")

    def _cosine_similarity(self, v1: List[float], v2: List[float]) -> float:
        """Calculates cosine similarity between two vectors."""
        vec1, vec2 = np.array(v1), np.array(v2)
        return np.dot(vec1, vec2) / (np.linalg.norm(vec1) * np.linalg.norm(vec2))

    def _check_internal_conflicts(
        self,
        new_facts_with_embeddings: List[Dict],
        staged_facts: List[Dict]
    ) -> List[Dict]:
        """
        (V6+ REFACTOR) Performs intra-transactional validation against a simple list of
        staged facts, decoupling the agent from the TransactionalContext object.
        """
        final_facts = []
        for new_fact in new_facts_with_embeddings:
            is_conflicting = False
            # Check against other new facts already approved in this loop
            for approved_fact in final_facts:
                similarity = self._cosine_similarity(new_fact["embedding"], approved_fact["embedding"])
                if similarity > self.CONFLICT_THRESHOLD:
                    # Basic negation check for direct contradictions
                    if " not " in new_fact["statement"].lower() != " not " in approved_fact["statement"].lower():
                         self.logger.warning(f"Internal conflict DETECTED and resolved between new facts: '{new_fact['statement']}' vs '{approved_fact['statement']}' (Similarity: {similarity:.2f}). Discarding one.")
                         is_conflicting = True
                         break
            if is_conflicting: continue

            # Check against facts from other agents in this transaction
            for staged_fact in staged_facts:
                similarity = self._cosine_similarity(new_fact["embedding"], staged_fact["embedding"])
                if similarity > self.CONFLICT_THRESHOLD:
                    self.logger.warning(f"Internal conflict DETECTED with staged fact: '{new_fact['statement']}' vs '{staged_fact['statement']}' (Similarity: {similarity:.2f}). Discarding new fact.")
                    is_conflicting = True
                    break
            if is_conflicting: continue
            
            final_facts.append(new_fact)
        
        return final_facts

    async def invoke_transactional(self, mandate: Dict[str, Any], scribe: Scribe) -> Dict[str, Any]:
        """
        Performs two-stage validation (in-memory and persistent) and scribes the
        resulting fact nodes and their relationships into the transaction.
        """
        omega_thread_data = mandate.get("omega_thread", {})
        temp_conversation_id = mandate.get("temp_conversation_id")
        temp_omega_thread_id = mandate.get("temp_omega_thread_id")
        # (V6+ REFACTOR) Receive a simple list, not the whole context object.
        staged_facts_for_validation = mandate.get("staged_facts_for_validation", [])

        if not all([omega_thread_data, temp_conversation_id, temp_omega_thread_id]):
            return {"status": "ERROR", "message": "Missing required OmegaThread data or temporary IDs."}

        text_to_process = f"User Prompt: {omega_thread_data.get('user_prompt')}\nAI Response: {omega_thread_data.get('final_agent_response')}"
        
        # 1. Extract raw facts
        extractor_response = await self.bus.send_request_and_wait(
            self.name, "FactExtractorAgent", "INVOKE_REQUEST", {"text": text_to_process}
        )
        extracted_facts = extractor_response.get("facts", [])
        if not extracted_facts:
            return {"status": "SUCCESS", "message": "No facts to process."}

        # 2. Get embeddings for all new facts
        embedding_response = await self.bus.send_request_and_wait(
            self.name, "EmbeddingService", "GET_BATCH_EMBEDDING_REQUEST", {"texts": extracted_facts}
        )
        fact_embeddings = embedding_response.get("embeddings", {})
        new_facts_with_embeddings = [
            {"statement": f, "embedding": fact_embeddings.get(f)} for f in extracted_facts if fact_embeddings.get(f)
        ]

        # 3. Internal Validation (The In-Memory Oracle)
        self.logger.info(f"Performing internal validation on {len(new_facts_with_embeddings)} new facts...")
        internally_validated_facts = self._check_internal_conflicts(new_facts_with_embeddings, staged_facts_for_validation)
        self.logger.info(f"{len(internally_validated_facts)} facts passed internal validation.")
        if not internally_validated_facts:
            return {"status": "SUCCESS", "message": "No facts remained after internal validation."}

        # 4. External Validation (Against persistent EKG)
        self.logger.info("Performing external validation against persistent EKG...")
        conflict_response = await self.bus.send_request_and_wait(
            self.name, "MemoryWeaverAgent", "INVOKE_REQUEST",
            {"operation": "batch_retrieve_conflicts", "facts_to_check": internally_validated_facts}
        )
        conflicts_map = conflict_response.get("conflicts", {})

        # 5. Scribe the final, validated facts into the transaction
        for fact_data in internally_validated_facts:
            # ARCHITECTURAL INTENT: Add the "Context Breadcrumb" for perfect data lineage.
            source_path = f"Conversation:{temp_conversation_id}/OmegaThread:{temp_omega_thread_id}/FactProcessor"
            fact_properties = {
                "fact_statement": fact_data["statement"], "embedding": fact_data["embedding"],
                "source_urn": source_path,
                "timestamp": omega_thread_data.get("temporal_data", {}).get("timestamp", 0),
                "confidence_score": 0.9, "strength": 1.0, "is_superseded": False
            }
            temp_fact_id = scribe.add_node(labels=["LearnedFact"], properties=fact_properties)
            scribe.add_relationship(temp_fact_id, temp_conversation_id, "LEARNED_IN", {})
            scribe.add_relationship(temp_fact_id, temp_omega_thread_id, "DERIVED_FROM_THREAD", {})

            # Scribe the intent to supersede conflicting facts found in the EKG
            for conflict in conflicts_map.get(fact_data["statement"], []):
                scribe.add_relationship(temp_fact_id, conflict['id'], "SUPERSEDES", {})

        self.logger.info(f"Scribed delta for {len(internally_validated_facts)} fully validated facts and their conflicts.")
        return {"status": "SUCCESS", "facts_processed": len(internally_validated_facts)}