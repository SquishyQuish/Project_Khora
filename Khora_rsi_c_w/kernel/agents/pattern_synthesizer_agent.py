# refractor/kernel/agents/pattern_synthesizer_agent.py
from typing import Any, Dict, List, Optional
from .base_agent import BaseAgent
import numpy as np
from sentence_transformers import SentenceTransformer
import json

from ..core.scribe_sdk import Scribe


class PatternSynthesizerAgent(BaseAgent):
    """
    A specialized agent for abstracting higher-order principles or patterns
    from clusters of related facts. It uses a generative model to synthesize
    a concise title and summary for the emergent pattern.
    MODIFIED: Now includes functionality for relational mining to discover new RelationalOperators.
    """

    def __init__(self, name: str, bus: Any, gene_id: str):
        super().__init__(name, bus, gene_id)
        self.ekg_interaction_service_name = "EKGInteractionService"
        self.logger.info(f"[{self.name}] Initialized.")

        self.embedding_model: Optional[SentenceTransformer] = None
        try:
            self.embedding_model = SentenceTransformer("all-MiniLM-L6-v2")
            self.logger.info(
                f"[{self.name}] SentenceTransformer 'all-MiniLM-L6-v2' loaded."
            )
        except Exception as e:
            self.logger.error(
                f"[{self.name}] Failed to load SentenceTransformer model: {e}. Embedding functionality will be limited.",
                exc_info=True,
            )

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

    async def _mine_relational_operator(
        self,
        relationship_type: str,
        from_node_label: str,
        to_node_label: str,
        min_pairs: int = 5,
    ) -> Dict[str, Any]:
        """
        Mines the EKG for instances of a specific relationship type between nodes,
        calculates the average transformation vector, and proposes a new RelationalOperator.
        """
        self.logger.info(
            f"[{self.name}] Initiating relational mining for {from_node_label}-[:{relationship_type}]->{to_node_label}."
        )

        if not self.embedding_model:
            self.logger.error(
                f"[{self.name}] Embedding model not loaded. Cannot perform relational mining."
            )
            return {
                "status": "ERROR",
                "message": "Embedding model not available for relational mining.",
            }

        query_pairs = f"""
            MATCH (from_node:{from_node_label})-[r:{relationship_type}]->(to_node:{to_node_label})
            WHERE from_node.embedding IS NOT NULL AND to_node.embedding IS NOT NULL
            RETURN from_node.embedding AS from_embedding, to_node.embedding AS to_embedding,
                   coalesce(from_node.content_summary, from_node.fact_statement) AS from_text,
                   coalesce(to_node.content_summary, to_node.fact_statement) AS to_text
            LIMIT 100
        """

        pairs_data = await self._execute_ekg_query(query_pairs)

        if not pairs_data or len(pairs_data) < min_pairs:
            self.logger.warning(
                f"[{self.name}] Not enough pairs ({len(pairs_data)} found, {min_pairs} required) for relational mining of {relationship_type}."
            )
            return {
                "status": "ERROR",
                "message": f"Not enough data to mine relational operator for {relationship_type}.",
            }

        transformation_vectors = []
        summaries_for_llm = []

        for record in pairs_data:
            from_emb = np.array(record["from_embedding"])
            to_emb = np.array(record["to_embedding"])

            if from_emb.shape != to_emb.shape:
                self.logger.warning(
                    f"[{self.name}] Skipping pair due to embedding shape mismatch."
                )
                continue

            transformation_vectors.append(to_emb - from_emb)

            from_text = record.get("from_text") or f"Node {from_node_label}"
            to_text = record.get("to_text") or f"Node {to_node_label}"
            summaries_for_llm.append(f"From: '{from_text}' -> To: '{to_text}'")

        if not transformation_vectors:
            self.logger.warning(
                f"[{self.name}] No valid transformation vectors could be calculated."
            )
            return {
                "status": "ERROR",
                "message": "No valid transformation vectors could be calculated.",
            }

        average_transformation_vector = np.mean(transformation_vectors, axis=0)

        llm_context = "\n".join(summaries_for_llm[:10])
        llm_task_description = (
            f"Based on the following examples of transformations from '{from_node_label}' to '{to_node_label}' via a '{relationship_type}' relationship, "
            f"propose a concise, descriptive name (e.g., 'problem_to_solution') and a brief summary for this abstract relational concept. "
            f"Output a JSON object with keys 'name' and 'description'."
        )

        final_prompt = await self._construct_v3_prompt(
            task_description=llm_task_description, context=llm_context
        )

        self.logger.info(
            f"[{self.name}] Invoking LLM for relational operator naming..."
        )
        try:
            model_tier = self.system_prompt.execution_parameters.tier_selection
            response_type = self.system_prompt.execution_parameters.response_type

            response_dict = await self._query_model(
                prompt=final_prompt, response_type=response_type, model_name=model_tier
            )

            llm_content = response_dict.get("content") if response_dict.get("status") == "SUCCESS" else None

            if (
                not isinstance(llm_content, dict)
                or "name" not in llm_content
                or "description" not in llm_content
            ):
                self.logger.warning(
                    f"[{self.name}] LLM failed to generate valid name/description. Response: {response_dict}. Using fallback."
                )
                operator_name = (
                    f"{from_node_label}_to_{to_node_label}_via_{relationship_type}"
                )
                operator_description = f"Generic transformation from {from_node_label} to {to_node_label} via {relationship_type} relationship."
            else:
                operator_name = llm_content["name"]
                operator_description = llm_content["description"]

            self.logger.info(
                f"[{self.name}] Proposed RelationalOperator: '{operator_name}' - '{operator_description}'"
            )

            return {
                "status": "SUCCESS",
                "operator_data": {
                    "name": operator_name,
                    "description": operator_description,
                    "transformation_vector": average_transformation_vector.tolist(),
                    "strength": 0.5,
                },
            }

        except Exception as e:
            self.logger.error(
                f"[{self.name}] LLM generation for relational operator failed: {e}",
                exc_info=True,
            )
            return {
                "status": "ERROR",
                "message": f"Failed to generate relational operator name/description: {e}",
            }
        
    async def _scribe_relational_operator(self, operator_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Takes proposed operator data and creates a SubgraphDelta for it.
        This is the Scribe-compliant counterpart to the mining operation.
        """
        self.logger.info(f"[{self.name}] Scribing delta for new RelationalOperator: '{operator_data.get('name')}'")
        try:
            scribe = Scribe()
            
            # We state the intent to create a node. The commit logic in the Orchestrator
            # is responsible for handling idempotency (e.g., using MERGE).
            scribe.add_node(
                labels=["RelationalOperator"],
                properties=operator_data
            )

            return {"status": "SUCCESS", "subgraph_delta": scribe.delta.model_dump()}
        except Exception as e:
            self.logger.error(f"[{self.name}] Failed to scribe RelationalOperator delta: {e}", exc_info=True)
            return {"status": "ERROR", "message": str(e)}

    async def invoke(self, mandate: Dict[str, Any]) -> Dict[str, Any]:
        self.logger.info(f"[{self.name}] INVOKE PAYLOAD RECEIVED: {mandate}")

        if not self.system_prompt:
            return {
                "status": "ERROR",
                "message": f"{self.name} has not been properly initialized with a SystemPrompt.",
            }

        operation = mandate.get("operation")

        if operation == "synthesize_pattern":
            facts_to_analyze = mandate.get(
                "facts", "No facts provided for pattern synthesis."
            )
            task_description = (
                "Analyze the provided facts and provide your analysis as a JSON object "
                "with keys 'title' and 'summary'. "
                "Ensure all required fields are present and correctly formatted. "
                "Do NOT include any conversational text or markdown fences outside the JSON."
            )
            final_prompt = await self._construct_v3_prompt(
                task_description=task_description, context=facts_to_analyze
            )
            self.logger.info(f"[{self.name}] Invoking LLM for pattern synthesis...")
            try:
                model_tier = self.system_prompt.execution_parameters.tier_selection
                response_type = self.system_prompt.execution_parameters.response_type
                response_dict = await self._query_model(
                    final_prompt, response_type=response_type, model_name=model_tier
                )
                if response_dict.get("status") != "SUCCESS":
                    raise ValueError(f"Model service failed for pattern synthesis. Details: {response_dict.get('message')}")
                synthesized_data = response_dict.get("content")
                required_keys = ["title", "summary"]
                if not isinstance(synthesized_data, dict) or not all(key in synthesized_data for key in required_keys):
                    missing_keys = [key for key in required_keys if not isinstance(synthesized_data, dict) or key not in synthesized_data]
                    raise ValueError(f"LLM response content missing required keys: {missing_keys}. Full content: {synthesized_data}")
                self.logger.info(f"[{self.name}] Successfully synthesized pattern.")
                return {"status": "SUCCESS", "response": synthesized_data}
            except Exception as e:
                error_msg = f"[{self.name}] LLM generation or processing failed: {e}"
                self.logger.error(error_msg, exc_info=True)
                return {"status": "ERROR", "message": error_msg}

        elif operation == "mine_relational_operator":
            relationship_type = mandate.get("relationship_type")
            from_node_label = mandate.get("from_node_label")
            to_node_label = mandate.get("to_node_label")
            min_pairs = mandate.get("min_pairs", 5)
            if not all([relationship_type, from_node_label, to_node_label]):
                return {"status": "ERROR", "message": "Missing 'relationship_type', 'from_node_label', or 'to_node_label' for relational mining."}
            return await self._mine_relational_operator(relationship_type, from_node_label, to_node_label, min_pairs)

        elif operation == "scribe_relational_operator":
            operator_data = mandate.get("operator_data")
            if not operator_data:
                return {"status": "ERROR", "message": "Missing 'operator_data' for scribing."}
            return await self._scribe_relational_operator(operator_data)

        elif operation == "compress_event_to_holon":
            omega_thread_data = mandate.get("omega_thread_data")
            if not omega_thread_data:
                return {"status": "ERROR", "message": "Missing 'omega_thread_data' for compression."}
            task_description = "Forge the Handle and Summary for a new Noetic Holon."
            context = json.dumps(omega_thread_data, indent=2)
            final_prompt = await self._construct_v3_prompt(task_description, context)
            try:
                model_tier = self.system_prompt.execution_parameters.tier_selection
                response_type = self.system_prompt.execution_parameters.response_type
                response_dict = await self._query_model(final_prompt, response_type, model_tier)
                if response_dict.get("status") == "SUCCESS":
                    holon_data = response_dict.get("content")
                    if isinstance(holon_data, dict) and "handle" in holon_data and "summary" in holon_data:
                        self.logger.info(f"Successfully forged Noetic Holon symbol: {holon_data['handle']}")
                        return {"status": "SUCCESS", "holon_data": holon_data}
                raise ValueError(f"Model returned invalid data for Holon forging. Response: {response_dict}")
            except Exception as e:
                self.logger.error(f"Failed to forge Noetic Holon: {e}", exc_info=True)
                return {"status": "ERROR", "message": str(e)}

        else:
            return {"status": "ERROR", "message": f"PatternSynthesizerAgent INVOKE operation '{operation}' not supported."}