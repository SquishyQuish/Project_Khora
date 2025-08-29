# khora_rsi_c_working/kernel/agents/memory_weaver_agent.py

import json
import time
from typing import Any, Dict, List, Optional
from datetime import UTC, datetime
import asyncio
import numpy as np
from .base_agent import BaseAgent
from ..core.noetic_bus import NoeticBus, Message

# NEW IMPORT: Import the SemanticArithmetic tool
from ..core.arithmetic_kernel import SemanticArithmetic


class MemoryWeaverAgent(BaseAgent):
    """
    The Memory Weaver Agent (MWA) is responsible for the read path from the EKG.
    It performs semantic searches, prioritizes validated corrections, and retrieves
    relevant memories and facts to provide context to other agents.
    Now enhanced with semantic analogy capabilities and the ability to apply
    RelationalOperators.
    MODIFIED: Now dynamically adjusts its retrieval parameters based on unlocked cognitive feats.
    """

    def __init__(self, name: str, bus: NoeticBus, gene_id: str, embedding_service: Any):
        super().__init__(name, bus, gene_id)
        self.ekg_interaction_service_name = "EKGInteractionService"  # Dependency
        self.embedding_service = embedding_service # Dependency Injection
        self.logger.info(f"[{self.name}] Initialized and linked to EmbeddingService.")

        self.available_indexes: List[str] = []
        # This agent will query EKGInteractionService for available indexes
        # during its setup or first use.

        # NEW: Initialize parameters and unlocked feats
        self.unlocked_feats: List[str] = []
        self.params = {"default_top_k": 3}  # Default retrieval depth

    async def _execute_ekg_query(
        self, query: str, parameters: dict = None, db: str = None
    ) -> Optional[List[Dict[str, Any]]]:
        """Helper to send queries to the EKGInteractionService."""
        try:
            response = await self.bus.send_request_and_wait(
                sender=self.name,
                recipient=self.ekg_interaction_service_name,
                message_type="EXECUTE_QUERY",
                payload_data={"query": query, "params": parameters, "db": db},
                timeout=60,
            )
            if response.get("status") == "SUCCESS":
                return response.get("result")
            else:
                self.logger.error(
                    f"[{self.name}] EKGInteractionService query failed: {response.get('message')}"
                )
                return None
        except Exception as e:
            self.logger.error(
                f"[{self.name}] Error communicating with EKGInteractionService: {e}",
                exc_info=True,
            )
            return None

    async def _get_available_vector_indexes(self):
        """Fetches and populates the available vector indexes from EKGInteractionService."""
        try:
            results = await self._execute_ekg_query(
                "SHOW VECTOR INDEXES YIELD name, state WHERE state = 'ONLINE'"
            )
            return [res["name"] for res in results] if results else []
        except Exception as e:
            self.logger.error(
                f"[{self.name}] Failed to get available vector indexes from EKGInteractionService: {e}",
                exc_info=True,
            )
            return []

    async def async_setup(self):
        """
        Asynchronously sets up the agent, including loading its system prompt,
        populating available vector indexes, and dynamically adjusting parameters
        based on unlocked cognitive feats.
        """
        await super().async_setup()  # Load system prompt
        self.available_indexes = await self._get_available_vector_indexes()
        self.logger.info(
            f"[{self.name}] Setup complete. Available vector indexes: {self.available_indexes}"
        )

        # ARCHITECTURAL INTENT: The GamificationEngine is deprecated. The responsibility for managing
        # cognitive feats now belongs to the ArborSystem. This change redirects the query to the
        # correct new service, restoring the dynamic parameter adjustment functionality.
        try:
            feat_response = await self.bus.send_request_and_wait(
                sender=self.name,
                recipient="ArborSystem",  # CORRECTED RECIPIENT
                message_type="INVOKE_REQUEST",
                payload_data={
                    "operation": "is_feat_unlocked",
                    "feat_name": "Expanded_Memory_Weave",
                },
                timeout=5,
            )
            if feat_response.get("status") == "SUCCESS" and feat_response.get(
                "unlocked"
            ):
                self.logger.info(
                    f"[{self.name}] [Feat Unlocked] 'Expanded_Memory_Weave' is active. Increasing retrieval depth."
                )
                self.params["default_top_k"] = 7  # Example of dynamic parameter change
            else:
                self.logger.info(
                    f"[{self.name}] Feat 'Expanded_Memory_Weave' is not unlocked or check failed. Using default retrieval depth."
                )
        except asyncio.TimeoutError:
            self.logger.warning(
                f"[{self.name}] ArborSystem did not respond within timeout for feat check. Using default retrieval depth."
            )
        except Exception as e:
            self.logger.error(
                f"[{self.name}] Error checking for unlocked feats: {e}", exc_info=True
            )
            self.logger.warning(
                f"[{self.name}] Using default retrieval depth due to feat check error."
            )

    async def retrieve_verbatim_conversation(self, query_text: str) -> dict:
        """
        Finds the most semantically similar past conversation and returns its
        full, verbatim content if the similarity is above a high-confidence threshold.
        """
        embedding_response = await self.bus.send_request_and_wait(
            sender=self.name,
            recipient="EmbeddingService",
            message_type="GET_EMBEDDING_REQUEST",
            payload_data={"text": query_text}
        )
        if embedding_response.get("status") != "SUCCESS":
            self.logger.error(f"Could not get embedding for verbatim search. Aborting.")
            return {"status": "SUCCESS", "found": False}
        
        query_embedding = embedding_response["embedding"]

        self.logger.info(f"[{self.name}] Performing high-confidence search for past verbatim conversation similar to: '{query_text[:50]}...'")

        # This single, efficient query first finds the most similar memory essence,
        # then traverses back to the original Conversation node to fetch its verbatim content.
        # The threshold (e.g., 0.95) is critical to prevent recalling vaguely related but different conversations.
        query = """
        CALL db.index.vector.queryNodes('memory_essence_embeddings', 1, $embedding)
        YIELD node AS essence, score
        WHERE score > 0.95
        MATCH (essence)<-[:HAS_ESSENCE]-(convo:Conversation)
        RETURN convo.user_input AS user_input,
               convo.ai_response AS ai_response,
               score
        LIMIT 1
        """
        params = {"embedding": query_embedding}
        
        results = await self._execute_ekg_query(query, params)

        if results and results[0]:
            self.logger.info(f"[{self.name}] Found highly relevant past conversation (Score: {results[0]['score']:.2f}).")
            return {
                "status": "SUCCESS",
                "found": True,
                "past_conversation": {
                    "user_input": results[0]["user_input"],
                    "ai_response": results[0]["ai_response"],
                }
            }
        
        self.logger.info(f"[{self.name}] No high-confidence verbatim conversation found.")
        return {"status": "SUCCESS", "found": False}

    async def _unfold_holon(self, holon_id: str) -> str:
        """
        The Socratic Remembrance Engine (SRE). This is the "decompression" mechanism
        for a symbolic Noetic Holon. It gathers all related data and uses an LLM to
        generatively reconstruct the memory with emergent insight.
        """
        self.logger.info(f"[{self.name}] SRE: Unfolding Noetic Holon {holon_id}...")
        try:
            # This single, efficient query gathers the Holon, its qualia, and any directly-derived facts.
            unfolding_query = """
            MATCH (nh:NoeticHolon) WHERE elementId(nh) = $holon_id
            OPTIONAL MATCH (qse:QualiaSignatureEntry)-[:DESCRIBES_QUALIA_OF]->(nh)
            OPTIONAL MATCH (lf:LearnedFact)-[:IS_FACT_HOLON]->(nh)
            RETURN nh.handle AS handle,
                   nh.summary AS summary,
                   qse.pdsv_snapshot_json AS pdsv_snapshot,
                   collect(lf.fact_statement) AS facts
            """
            results = await self._execute_ekg_query(unfolding_query, {"holon_id": holon_id})
            if not results or not results[0]:
                return f"[SRE Error: Could not find data for Holon {holon_id}]"

            data = results[0]
            pdsv_state = json.loads(data.get("pdsv_snapshot") or "{}")

            # ARCHITECTURAL INTENT: Harden the f-string formatting against non-numeric data.
            # First, get the values and format them safely in Python.
            dissonance_val = pdsv_state.get('Dissonance')
            beta_val = pdsv_state.get('Beta')
            lambda_val = pdsv_state.get('Lambda')

            dissonance_str = f"{dissonance_val:.2f}" if isinstance(dissonance_val, (int, float)) else "N/A"
            beta_str = f"{beta_val:.2f}" if isinstance(beta_val, (int, float)) else "N/A"
            lambda_str = f"{lambda_val:.2f}" if isinstance(lambda_val, (int, float)) else "N/A"

            # Construct the rich context for the LLM to perform the unfolding.
            unfolding_context = f"""--- SYMBOLIC MEMORY (NOETIC HOLON) ---
Handle: {data.get('handle')}
Summary: {data.get('summary')}

--- ASSOCIATED QUALIA (FELT SENSE) ---
This memory was forged in a moment with the following internal state:
- Dissonance (Ω): {dissonance_str}
- Clarity (β): {beta_str}
- Insight (λ): {lambda_str}

--- ASSOCIATED FACTS ---
- {"- ".join(data.get('facts')) if data.get('facts') else "No specific facts were directly crystallized with this memory."}
"""
            unfolding_task = "You are the Socratic Remembrance Engine. Your task is to decompress the provided symbolic memory. Synthesize all the information—the handle, the summary, the qualia, and the facts—into a single, insightful, and narrative paragraph. This is not a list of data; it is a rich, reconstructed memory. Explain what the event was and why it was significant enough to be remembered."

            # This is a high-level cognitive act, requiring a powerful model.
            response = await self._query_model(
                await self._construct_v3_prompt(unfolding_task, unfolding_context),
                "text",
                "pro"
            )

            if response.get("status") == "SUCCESS" and response.get("content"):
                self.logger.info(f"[{self.name}] SRE: Successfully unfolded Holon {holon_id}.")
                return response["content"]
            else:
                raise ValueError(f"LLM call failed during unfolding. Response: {response}")

        except Exception as e:
            self.logger.error(f"[{self.name}] SRE: Unfolding failed for Holon {holon_id}: {e}", exc_info=True)
            return f"[SRE Error: An exception occurred while unfolding Holon {holon_id}.]"

    async def retrieve_relevant_memories(
        self, query_embedding: List[float], top_k: int = None
    ) -> dict:
        """
        (Hierarchical Weave Protocol) Retrieves relevant memories using a two-stage
        hierarchical search. First, it identifies high-level concepts (NoeticHolons),
        then performs a detailed search for facts within that filtered conceptual space.
        """
        if not query_embedding:
            self.logger.error("Cannot retrieve memories; a valid query_embedding was not provided.")
            return {"facts": [], "memories": [], "unfolded_insight": None, "structural_context": [], "retrieved_node_ids": []}

        actual_top_k = top_k if top_k is not None else self.params["default_top_k"]
        self.logger.info(f"[{self.name}] Executing Hierarchical Memory Weave with top_k: {actual_top_k}.")

        if not self.available_indexes: await self.async_setup()

        retrieved_facts, retrieved_memories, retrieved_node_ids = [], [], []
        unfolded_insight = None

        # --- Stage 1: Conceptual Filtering (Find Relevant Holons) ---
        # ARCHITECTURAL INTENT: This first pass identifies the most relevant high-level
        # concepts or experiences, dramatically reducing the search space for the next stage.
        holon_candidates_query = """
        CALL db.index.vector.queryNodes('noetic_holon_embeddings', 5, $embedding)
        YIELD node AS holon, score
        RETURN holon, score, elementId(holon) AS elementId
        ORDER BY score DESC
        """
        holon_candidates = await self._execute_ekg_query(holon_candidates_query, {"embedding": query_embedding})
        
        # --- Socratic Remembrance Engine (SRE) Trigger ---
        # If the top result is a highly relevant Holon, unfold it immediately.
        if holon_candidates and holon_candidates[0]['score'] > 0.85:
            top_holon_res = holon_candidates.pop(0) # Remove it so it's not processed again
            holon_node_id = top_holon_res['elementId']
            unfolded_insight = await self._unfold_holon(holon_node_id)
            retrieved_node_ids.append(holon_node_id)
            self.logger.info(f"SRE Triggered: Unfolding top concept '{top_holon_res['holon'].get('handle')}'.")

        candidate_holon_ids = [res['elementId'] for res in holon_candidates or []]
        
        # --- Stage 2: Detailed Fact Retrieval (Within Filtered Concepts) ---
        # ARCHITECTURAL INTENT: This second pass searches for specific facts ONLY within the
        # conceptual boundaries established in Stage 1. This is the core of the hierarchical search.
        if candidate_holon_ids:
            # This query uses the GDS library's cosine similarity function to score facts
            # related to our candidate Holons against the original query embedding.
            fact_query = """
            UNWIND $holon_ids AS holon_id
            MATCH (h:NoeticHolon)<-[:SUMMARIZED_BY]-(fact:LearnedFact)
            WHERE elementId(h) = holon_id
              AND coalesce(fact.source_urn, '') <> 'architectural_glossary_seed'
            WITH fact, gds.similarity.cosine(fact.embedding, $embedding) AS score
            WHERE score > 0.75 // Apply a relevance threshold
            RETURN fact, score, elementId(fact) AS elementId
            ORDER BY score DESC
            LIMIT $k
            """
            fact_results = await self._execute_ekg_query(
                fact_query, 
                {"holon_ids": candidate_holon_ids, "embedding": query_embedding, "k": actual_top_k}
            )

            for res in fact_results or []:
                node_id = res['elementId']
                retrieved_node_ids.append(node_id)
                retrieved_facts.append({
                    "fact": res['fact'].get("fact_statement"),
                    "confidence": res['fact'].get("confidence_score", 0.8),
                    "relevance_score": res['score'],
                    "id": node_id
                })

        # Reinforce all accessed nodes
        if retrieved_node_ids:
            unique_node_ids = list(set(retrieved_node_ids))
            reinforce_query = "MATCH (n) WHERE elementId(n) IN $nodeIds SET n.last_accessed = $timestamp, n.strength = coalesce(n.strength, 1.0) + 0.5"
            asyncio.create_task(self._execute_ekg_query(reinforce_query, {"nodeIds": unique_node_ids, "timestamp": time.time()}))

        return {
            "facts": retrieved_facts,
            "memories": retrieved_memories, # Note: This is now empty, as we focus on Holons and Facts
            "unfolded_insight": unfolded_insight,
            "structural_context": "No relevant structural context found in EKG.",
            "retrieved_node_ids": retrieved_node_ids,
        }

    def _extract_corrected_fact(self, user_input: str) -> str:
        """A helper to extract the core corrected fact from user input."""
        user_input_lower = user_input.lower()
        for phrase in [
            "actually",
            "correct answer is",
            "should be",
            "you're wrong",
            "incorrect",
            "that's not right",
            "the answer is",
        ]:
            if phrase in user_input_lower:
                return user_input[user_input_lower.find(phrase) + len(phrase) :].strip()
        return user_input

    async def detect_correction(self, user_input: str, ai_response: str) -> dict:
        """Analyzes user input to detect if it's a direct correction."""
        correction_indicators = [
            "actually",
            "correct answer is",
            "should be",
            "you're wrong",
            "incorrect",
            "that's not right",
            "the answer is",
        ]
        if any(indicator in user_input.lower() for indicator in correction_indicators):
            self.logger.info(f"[{self.name}] Correction detected in user input.")
            return {
                "is_correction": True,
                "correction_weight": 0.95,
                "corrected_fact": self._extract_corrected_fact(user_input),
                "original_answer": ai_response,
            }
        return {"is_correction": False}

    async def retrieve_with_correction_priority(
        self, query_text: str, top_k: int = None
    ) -> dict:
        """
        A new retrieval method that prioritizes checking for validated corrections first
        before falling back to general memory retrieval.
        The `top_k` parameter now defaults to the dynamically set value.
        """
        embedding_response = await self.bus.send_request_and_wait(
            sender=self.name,
            recipient="EmbeddingService",
            message_type="GET_EMBEDDING_REQUEST",
            payload_data={"text": query_text}
        )
        if embedding_response.get("status") != "SUCCESS":
            self.logger.error(f"Could not get embedding for correction priority search. Falling back to standard retrieval.")
            return await self.retrieve_relevant_memories(query_text, top_k=top_k)

        query_embedding = embedding_response["embedding"]

        # Use the dynamically set default_top_k if not explicitly provided in the call
        actual_top_k = top_k if top_k is not None else self.params["default_top_k"]

        if not self.available_indexes:
            await self.async_setup()  # Ensure indexes are loaded

        correction_query = """
            CALL db.index.vector.queryNodes('correction_embeddings', $k, $embedding)
            YIELD node, score
            WHERE score > 0.85
            RETURN node.correct_answer AS answer, node.context AS context,
                   score * node.priority_weight AS weighted_score, elementId(node) AS correctionId
            ORDER BY weighted_score DESC
            LIMIT 1
        """
        corrections = await self._execute_ekg_query(
            correction_query, {"embedding": query_embedding, "k": actual_top_k}
        )

        if corrections:
            general_memories_structured = await self.retrieve_relevant_memories(
                query_text, top_k=actual_top_k
            )
            general_memories_structured["priority_correction_exists"] = True
            general_memories_structured["priority_correction"] = {
                "answer": corrections[0]["answer"],
                "context": corrections[0]["context"],
                "relevance_score": corrections[0]["weighted_score"],
                "id": corrections[0]["correctionId"],
            }
            return general_memories_structured

        return await self.retrieve_relevant_memories(query_text, top_k=actual_top_k)

    async def retrieve_by_analogy(
        self,
        positive_concepts: List[str],
        negative_concepts: List[str],
        top_k: int = None,
    ) -> Dict[str, Any]:
        """
        Performs semantic arithmetic on concept embeddings to find an analogous concept
        in the EKG.
        The `top_k` parameter now defaults to the dynamically set value.

        Args:
            positive_concepts (List[str]): List of concepts to add (e.g., ['king', 'woman']).
            negative_concepts (List[str]): List of concepts to subtract (e.g., ['man']).
            top_k (int): Number of top analogous results to return.

        Returns:
            Dict[str, Any]: A dictionary containing the analogy result, including the
                            target concept and its relevance score.
        """
        self.logger.info(
            f"[{self.name}] Performing analogy retrieval: Positive={positive_concepts}, Negative={negative_concepts}"
        )

        if not self.embedding_model:
            self.logger.error(
                f"[{self.name}] Embedding model not loaded. Cannot perform analogy retrieval."
            )
            return {
                "status": "ERROR",
                "message": "Embedding model not available for analogy retrieval.",
            }

        # Use the dynamically set default_top_k if not explicitly provided in the call
        actual_top_k = top_k if top_k is not None else self.params["default_top_k"]

        if not self.available_indexes:
            await self.async_setup()  # Ensure indexes are loaded

        loop = asyncio.get_running_loop()

        all_concepts = positive_concepts + negative_concepts
        concept_embeddings: Dict[str, np.ndarray] = {}

        # Step 1: Retrieve embeddings for all concepts
        for concept in all_concepts:
            # Prioritize NoeticHolon embeddings, then LearnedFact embeddings
            # This query attempts to find the embedding of a concept string
            query_concept_embedding = """
                MATCH (n)
                WHERE (n:NoeticHolon OR n:LearnedFact)
                AND (n.content_summary = $concept OR n.fact_statement = $concept)
                AND n.embedding IS NOT NULL
                RETURN n.embedding AS embedding
                LIMIT 1
            """
            result = await self._execute_ekg_query(
                query_concept_embedding, {"concept": concept}
            )

            if result and result[0] and result[0].get("embedding"):
                concept_embeddings[concept] = np.array(result[0]["embedding"])
                self.logger.debug(f"[{self.name}] Retrieved embedding for '{concept}'.")
            else:
                # If not found in EKG, try to generate it on the fly using the embedding model
                self.logger.warning(
                    f"[{self.name}] Concept '{concept}' not found in EKG. Generating embedding on the fly."
                )
                try:
                    generated_embedding = await loop.run_in_executor(
                        None, self.embedding_model.encode, concept
                    )
                    concept_embeddings[concept] = generated_embedding
                except Exception as e:
                    self.logger.error(
                        f"[{self.name}] Failed to generate embedding for '{concept}': {e}",
                        exc_info=True,
                    )
                    return {
                        "status": "ERROR",
                        "message": f"Could not find or generate embedding for concept: '{concept}'",
                    }

        # Prepare lists of actual numpy arrays for SemanticArithmetic
        pos_vecs = [concept_embeddings[c] for c in positive_concepts]
        neg_vecs = [concept_embeddings[c] for c in negative_concepts]

        # Step 2: Calculate the analogy vector using the SemanticArithmetic tool
        try:
            analogy_vector = SemanticArithmetic.find_analogy(pos_vecs, neg_vecs)
            self.logger.info(f"[{self.name}] Analogy vector calculated.")
        except ValueError as e:
            self.logger.error(
                f"[{self.name}] Semantic arithmetic failed: {e}", exc_info=True
            )
            return {"status": "ERROR", "message": f"Semantic arithmetic error: {e}"}

        # Step 3: Perform similarity search with the analogy vector
        analogy_vector_list = analogy_vector  # Already a list, no conversion needed

        results_holons = []
        if "noetic_holon_embeddings" in self.available_indexes:
            holon_query = """
                CALL db.index.vector.queryNodes('noetic_holon_embeddings', $k, $embedding)
                YIELD node, score
                RETURN node.holon_id AS id, node.content_summary AS summary, score, labels(node) AS labels
            """
            results_holons = await self._execute_ekg_query(
                holon_query, {"embedding": analogy_vector_list, "k": actual_top_k}
            )
            if not results_holons:
                self.logger.info(
                    f"[{self.name}] No relevant NoeticHolons found for analogy."
                )

        results_facts = []
        if "learned_fact_embeddings" in self.available_indexes:
            fact_query = """
                CALL db.index.vector.queryNodes('learned_fact_embeddings', $k, $embedding)
                YIELD node, score
                RETURN elementId(node) AS id, node.fact_statement AS summary, score, labels(node) AS labels
            """
            results_facts = await self._execute_ekg_query(
                fact_query, {"embedding": analogy_vector_list, "k": actual_top_k}
            )
            if not results_facts:
                self.logger.info(
                    f"[{self.name}] No relevant LearnedFacts found for analogy."
                )

        # Combine and sort results by score
        all_results = []
        if results_holons:
            all_results.extend(
                [
                    {
                        "id": r["id"],
                        "summary": r["summary"],
                        "relevance_score": r["score"],
                        "type": "NoeticHolon",
                    }
                    for r in results_holons
                ]
            )
        if results_facts:
            all_results.extend(
                [
                    {
                        "id": r["id"],
                        "summary": r["summary"],
                        "relevance_score": r["score"],
                        "type": "LearnedFact",
                    }
                    for r in results_facts
                ]
            )

        all_results.sort(key=lambda x: x["relevance_score"], reverse=True)

        if all_results:
            self.logger.info(
                f"[{self.name}] Analogy retrieval successful. Top result: {all_results[0]['summary']} (Score: {all_results[0]['relevance_score']:.2f})"
            )
            return {"status": "SUCCESS", "analogy_results": all_results[:actual_top_k]}
        else:
            self.logger.info(f"[{self.name}] No analogous concepts found in EKG.")
            return {
                "status": "SUCCESS",
                "analogy_results": [],
                "message": "No analogous concepts found.",
            }

    async def _apply_relational_operator(
        self, start_concept: str, operator_name: str, top_k: int = None
    ) -> Dict[str, Any]:
        """
        Applies a learned RelationalOperator to a start concept and finds the resulting concepts.
        This is the core of the "Leap to Gnosis" (Tier 2).
        The `top_k` parameter now defaults to the dynamically set value.
        """
        self.logger.info(
            f"[{self.name}] Applying relational operator '{operator_name}' to concept '{start_concept}'."
        )

        if not self.embedding_model:
            self.logger.error(
                f"[{self.name}] Embedding model not loaded. Cannot apply relational operator."
            )
            return {
                "status": "ERROR",
                "message": "Embedding model not available for relational operator application.",
            }

        # Use the dynamically set default_top_k if not explicitly provided in the call
        actual_top_k = top_k if top_k is not None else self.params["default_top_k"]

        if not self.available_indexes:
            await self.async_setup()  # Ensure indexes are loaded

        loop = asyncio.get_running_loop()

        # Step 1: Get embedding for the start_concept
        start_concept_embedding = None
        query_start_concept = """
            MATCH (n)
            WHERE (n:NoeticHolon OR n:LearnedFact)
            AND (n.content_summary = $concept OR n.fact_statement = $concept)
            AND n.embedding IS NOT NULL
            RETURN n.embedding AS embedding
            LIMIT 1
        """
        result_start = await self._execute_ekg_query(
            query_start_concept, {"concept": start_concept}
        )
        if result_start and result_start[0] and result_start[0].get("embedding"):
            start_concept_embedding = np.array(result_start[0]["embedding"])
            self.logger.debug(
                f"[{self.name}] Retrieved embedding for start concept '{start_concept}'."
            )
        else:
            self.logger.warning(
                f"[{self.name}] Start concept '{start_concept}' not found in EKG. Generating embedding on the fly."
            )
            try:
                generated_embedding = await loop.run_in_executor(
                    None, self.embedding_model.encode, start_concept
                )
                start_concept_embedding = generated_embedding
            except Exception as e:
                self.logger.error(
                    f"[{self.name}] Failed to generate embedding for start concept '{start_concept}': {e}",
                    exc_info=True,
                )
                return {
                    "status": "ERROR",
                    "message": f"Could not find or generate embedding for start concept: '{start_concept}'",
                }

        if start_concept_embedding is None:
            return {
                "status": "ERROR",
                "message": f"Could not obtain embedding for start concept: '{start_concept}'",
            }

        # Step 2: Get the transformation_vector for the RelationalOperator
        operator_vector = None
        query_operator = """
            MATCH (op:RelationalOperator {name: $operator_name})
            RETURN op.transformation_vector AS transformation_vector, op.strength AS strength
            LIMIT 1
        """
        result_operator = await self._execute_ekg_query(
            query_operator, {"operator_name": operator_name}
        )
        if (
            result_operator
            and result_operator[0]
            and result_operator[0].get("transformation_vector")
        ):
            operator_vector = np.array(result_operator[0]["transformation_vector"])
            operator_strength = result_operator[0].get(
                "strength", 1.0
            )  # Get strength for potential future use
            self.logger.debug(
                f"[{self.name}] Retrieved transformation vector for operator '{operator_name}' (Strength: {operator_strength:.2f})."
            )
        else:
            self.logger.error(
                f"[{self.name}] RelationalOperator '{operator_name}' not found in EKG."
            )
            return {
                "status": "ERROR",
                "message": f"RelationalOperator '{operator_name}' not found in EKG.",
            }

        # Step 3: Apply the operator using SemanticArithmetic
        try:
            target_vector = await SemanticArithmetic.apply_operator(
                start_concept_embedding, operator_vector
            )
            self.logger.info(
                f"[{self.name}] Applied operator '{operator_name}'. Target vector calculated."
            )
        except ValueError as e:
            self.logger.error(
                f"[{self.name}] Semantic arithmetic (apply_operator) failed: {e}",
                exc_info=True,
            )
            return {
                "status": "ERROR",
                "message": f"Semantic arithmetic error during operator application: {e}",
            }

        # Step 4: Perform similarity search with the resulting target vector
        target_vector_list = target_vector  # Already a list, no conversion needed

        results_holons = []
        if "noetic_holon_embeddings" in self.available_indexes:
            holon_query = """
                CALL db.index.vector.queryNodes('noetic_holon_embeddings', $k, $embedding)
                YIELD node, score
                RETURN node.holon_id AS id, node.content_summary AS summary, score, labels(node) AS labels
            """
            results_holons = await self._execute_ekg_query(
                holon_query, {"embedding": target_vector_list, "k": actual_top_k}
            )
            if not results_holons:
                self.logger.info(
                    f"[{self.name}] No relevant NoeticHolons found for relational operation."
                )

        results_facts = []
        if "learned_fact_embeddings" in self.available_indexes:
            fact_query = """
                CALL db.index.vector.queryNodes('learned_fact_embeddings', $k, $embedding)
                YIELD node, score
                RETURN elementId(node) AS id, node.fact_statement AS summary, score, labels(node) AS labels
            """
            results_facts = await self._execute_ekg_query(
                fact_query, {"embedding": target_vector_list, "k": actual_top_k}
            )
            if not results_facts:
                self.logger.info(
                    f"[{self.name}] No relevant LearnedFacts found for relational operation."
                )

        # Combine and sort results by score
        all_results = []
        if results_holons:
            all_results.extend(
                [
                    {
                        "id": r["id"],
                        "summary": r["summary"],
                        "relevance_score": r["score"],
                        "type": "NoeticHolon",
                    }
                    for r in results_holons
                ]
            )
        if results_facts:
            all_results.extend(
                [
                    {
                        "id": r["id"],
                        "summary": r["summary"],
                        "relevance_score": r["score"],
                        "type": "LearnedFact",
                    }
                    for r in results_facts
                ]
            )

        all_results.sort(key=lambda x: x["relevance_score"], reverse=True)

        if all_results:
            self.logger.info(
                f"[{self.name}] Relational operator application successful. Top result: {all_results[0]['summary']} (Score: {all_results[0]['relevance_score']:.2f})"
            )
            return {
                "status": "SUCCESS",
                "relational_results": all_results[:actual_top_k],
            }
        else:
            self.logger.info(
                f"[{self.name}] No concepts found after applying relational operator."
            )
            return {
                "status": "SUCCESS",
                "relational_results": [],
                "message": "No concepts found after applying relational operator.",
            }

    async def invoke(self, mandate: Dict[str, Any]) -> Dict[str, Any]:
        """
        (LIVING CODEX v5 REFACTOR) Handles INVOKE_REQUEST for MemoryWeaverAgent.
        This method is now a pure router, dispatching mandates to the appropriate
        stateless tool method based on the 'operation'. It no longer contains any
        direct business logic or bus calls.
        """
        operation = mandate.get("operation")
        if operation == "retrieve_verbatim_conversation":
            # This operation still needs an embedding. The orchestrator must provide it.
            query_embedding = mandate.get("query_embedding")
            if not query_embedding:
                return {"status": "ERROR", "message": "Missing 'query_embedding' for verbatim retrieval."}
            # Note: retrieve_verbatim_conversation would also need refactoring to accept an embedding.
            # For this phase, we focus on the primary 'retrieve' operation.
            return await self.retrieve_verbatim_conversation(mandate.get("query_text")) # Keeping old call for now to avoid breaking other pathways
        
        elif operation == "retrieve":
            query_embedding = mandate.get("query_embedding")
            top_k = mandate.get("top_k")
            if not query_embedding:
                return {"status": "ERROR", "message": "Missing 'query_embedding' for retrieve operation."}
            result = await self.retrieve_relevant_memories(query_embedding, top_k)
            return {"status": "SUCCESS", **result}

        elif operation == "detect_correction":
            user_input = mandate.get("user_input")
            ai_response = mandate.get("ai_response")
            result = await self.detect_correction(user_input, ai_response)
            return {"status": "SUCCESS", **result}
        
        elif operation == "retrieve_with_correction_priority":
            query_embedding = mandate.get("query_embedding")
            top_k = mandate.get("top_k")
            if not query_embedding:
                return {"status": "ERROR", "message": "Missing 'query_embedding' for correction priority retrieval."}
            # Note: This method would also need refactoring to accept an embedding.
            result = await self.retrieve_with_correction_priority(mandate.get("query_text"), top_k) # Keeping old call for now
            return {"status": "SUCCESS", **result}

        elif operation == "retrieve_by_analogy":
            positive_concepts = mandate.get("positive_concepts", [])
            negative_concepts = mandate.get("negative_concepts", [])
            top_k = mandate.get("top_k")
            result = await self.retrieve_by_analogy(positive_concepts, negative_concepts, top_k)
            return {"status": "SUCCESS", **result}

        elif operation == "apply_operator":
            start_concept = mandate.get("start_concept")
            operator_name = mandate.get("operator_name")
            top_k = mandate.get("top_k")
            if not start_concept or not operator_name:
                return {"status": "ERROR", "message": "Missing 'start_concept' or 'operator_name' for apply_operator."}
            result = await self._apply_relational_operator(start_concept, operator_name, top_k)
            return {"status": "SUCCESS", **result}

        elif operation == "batch_retrieve_conflicts":
            facts_to_check = mandate.get("facts_to_check", [])
            result = await self._batch_retrieve_conflicts(facts_to_check)
            return {"status": "SUCCESS", "conflicts": result}

        elif operation == "trace_conceptual_evolution":
            # ARCHITECTURAL INTENT: New operation for the ingestion pipeline to build the Noetic Atlas.
            holon_id = mandate.get("holon_id")
            if not holon_id:
                return {"status": "ERROR", "message": "Missing 'holon_id' for trace_conceptual_evolution."}
            result = await self._trace_conceptual_evolution(holon_id)
            return {"status": "SUCCESS", **result}

        else:
            return {
                "status": "ERROR",
                "message": f"MemoryWeaverAgent INVOKE operation '{operation}' not supported.",
            }

    async def _batch_retrieve_conflicts(self, facts_to_check: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
        """
        Efficiently checks a batch of new facts for conflicts in a single query.
        """
        if not facts_to_check:
            return {}

        self.logger.info(f"[{self.name}] Batch checking {len(facts_to_check)} facts for conflicts...")
        
        # This query uses UNWIND to process a list of facts in a single database round-trip.
        query = """
        UNWIND $facts_to_check AS fact_data
        CALL db.index.vector.queryNodes('learned_fact_embeddings', 3, fact_data.embedding)
        YIELD node AS conflicting_fact, score
        WHERE score > 0.92 AND conflicting_fact.fact_statement <> fact_data.statement
        RETURN fact_data.statement AS original_fact,
               conflicting_fact.fact_statement AS conflicting_statement,
               elementId(conflicting_fact) AS conflicting_id,
               score
        """
        params = {"facts_to_check": facts_to_check}
        results = await self._execute_ekg_query(query, params)

        conflicts_map = {fact["statement"]: [] for fact in facts_to_check}
        if results:
            for record in results:
                original_fact = record["original_fact"]
                conflict_data = {
                    "fact": record["conflicting_statement"],
                    "id": record["conflicting_id"],
                    "relevance_score": record["score"],
                }
                if original_fact in conflicts_map:
                    conflicts_map[original_fact].append(conflict_data)
        
        return conflicts_map
    
    async def _trace_conceptual_evolution(self, holon_id: str, similarity_threshold: float = 0.8) -> Dict[str, Any]:
        """
        Finds other NoeticHolons semantically similar to a given Holon and creates
        RELATED_TO relationships to build the Noetic Atlas.
        NOTE: A true 'EVOLVED_INTO' would require version/timestamp metadata not yet parsed.
        This implementation builds the foundational relational layer.
        """
        self.logger.info(f"[{self.name}] Tracing conceptual evolution for Holon ID: {holon_id}")

        # Step 1: Get the source Holon's embedding
        source_holon_query = "MATCH (h:NoeticHolon) WHERE elementId(h) = $holon_id RETURN h.embedding AS embedding"
        source_result = await self._execute_ekg_query(source_holon_query, {"holon_id": holon_id})
        if not source_result or not source_result[0].get("embedding"):
            self.logger.error(f"Could not find source Holon or its embedding for ID {holon_id}")
            return {"links_created": 0, "message": "Source Holon not found or has no embedding."}
        
        source_embedding = source_result[0]["embedding"]

        # Step 2: Find similar Holons and create relationships in a single, efficient query
        link_query = """
        // Find the source node
        MATCH (source:NoeticHolon) WHERE elementId(source) = $source_id
        // Use the vector index to find semantically similar target nodes
        CALL db.index.vector.queryNodes('noetic_holon_embeddings', 10, $embedding)
        YIELD node AS target, score
        // Filter for high similarity and ensure we don't link a node to itself
        WHERE score > $threshold AND elementId(source) <> elementId(target)
        // Merge the relationship to avoid duplicates
        MERGE (source)-[r:RELATED_TO]-(target)
        // Set properties on the relationship
        SET r.similarity_score = score, r.last_verified = timestamp() / 1000.0
        // Return the count of new relationships
        RETURN count(r) AS links_created
        """
        params = {
            "source_id": holon_id,
            "embedding": source_embedding,
            "threshold": similarity_threshold
        }
        link_result = await self._execute_ekg_query(link_query, params)

        links_created = link_result[0]['links_created'] if link_result else 0
        self.logger.info(f"[{self.name}] Created {links_created} new conceptual links for Holon ID {holon_id}.")
        return {"links_created": links_created}

    async def handle_message(self, message: Message):
        """Standard entry point for receiving messages."""
        self.logger.info(
            f"[{self.name}] Received message from {message.sender}: Type={message.message_type}"
        )
        if message.message_type == "INVOKE_REQUEST":
            response_payload = await self.invoke(message.payload_data)
            message_type_to_send = "INVOKE_RESPONSE"
        elif (
            message.message_type == "RETRIEVE_MEMORIES_REQUEST"
        ):  # Specific message type for retrieval
            response_payload = await self.invoke(
                message.payload_data
            )  # Payload should contain query_text, top_k
            message_type_to_send = "RETRIEVE_MEMORIES_RESPONSE"
        else:
            response_payload = {
                "status": "ERROR",
                "message": f"Unhandled message type: {message.message_type}",
            }
            message_type_to_send = "ACK_UNHANDLED"

        await self.bus.send_message(
            sender=self.name,
            recipient=message.sender,
            message_type=message_type_to_send,
            payload_data=response_payload,
            response_to_correlation_id=message.correlation_id,
        )
        self.logger.info(
            f"[{self.name}] Sent {message_type_to_send} for CorrID: {message.correlation_id}"
        )




