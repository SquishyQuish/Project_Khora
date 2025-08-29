# khora_rsi_c_working/kernel/agents/internal_auditor_agent.py
from typing import Any, Dict, Optional, List

from .base_agent import BaseAgent
from ..core.noetic_bus import NoeticBus
import json

import time
from ..core.scribe_models import SubgraphDelta
from .base_transactional_agent import BaseTransactionalAgent, Scribe

class InternalAuditorAgent(BaseTransactionalAgent):
    """
    The Internal Auditor Agent, Khora's emergent self-evaluator.
    Its purpose is to observe the consequences of Khora's actions as recorded in the EKG
    and programmatically derive her performance scores (coherence, benevolence, truth).
    It is objective, data-driven, and provides the foundational feedback for Khora's
    self-improvement loops.
    """

    def __init__(self, name: str, bus: NoeticBus, gene_id: str):
        super().__init__(name, bus, gene_id)
        self.ekg_interaction_service_name = "EKGInteractionService"
        # MODIFIED: Changed recipient from GamificationEngine to RealityEngine
        self.reality_engine_name = "RealityEngine"
        self.logger.info(f"[{self.name}] Initialized.")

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

    async def invoke_transactional(self, mandate: Dict[str, Any], scribe: Scribe) -> Dict[str, Any]:
        """
        (V6+ REFACTOR) The unified transactional entry point for all audit operations.
        It performs its analysis and scribes an AuditRecord node into the transaction.
        """
        operation = mandate.get("operation", "audit_conversation_turn") # Default operation

        if operation == "audit_conversation_turn":
            conversation_node_id = mandate.get("conversation_node_id")
            if not conversation_node_id:
                return {"status": "ERROR", "message": "Missing 'conversation_node_id' for audit operation."}
            return await self._audit_conversation_turn(conversation_node_id, scribe)
        
        elif operation == "evaluate_conceptual_coherence":
            return await self._evaluate_conceptual_coherence(mandate, scribe)

        else:
            return {"status": "ERROR", "message": f"Unsupported operation: {operation}"}

    async def _audit_conversation_turn(self, conversation_node_id: str, scribe: Scribe) -> Dict[str, Any]:
        """
        Observes a conversation's outcomes and scribes an AuditRecord.
        The read query is acceptable; the write action is now a scribed delta.
        """
        self.logger.info(f"[{self.name}] Auditing outcomes for Conversation node: {conversation_node_id}")

        coherence_score, truth_score, benevolence_score = 0.5, 0.5, 0.0
        critique_messages = []

        unified_audit_query = """
            MATCH (c:Conversation) WHERE elementId(c) = $convoId
            OPTIONAL MATCH (c)<-[:LEARNED_IN]-(fact:LearnedFact)
            OPTIONAL MATCH (c)-[:HAS_COGNITIVE_TRACE]->(ot:OmegaThread)
            RETURN
                collect(DISTINCT fact { .fact_statement }) AS learned_facts,
                ot.pdsv_snapshot_end_json AS pdsv_properties
        """
        results = await self._execute_ekg_query(unified_audit_query, {"convoId": conversation_node_id})

        if not results or not results[0]:
            self.logger.warning(f"No outcomes found for conversation {conversation_node_id}. Using neutral scores.")
        else:
            outcomes = results[0]
            learned_facts = outcomes.get("learned_facts", [])
            pdsv_properties_json = outcomes.get("pdsv_properties")

            if learned_facts:
                truth_score += len(learned_facts) * 0.1
                critique_messages.append(f"Learned {len(learned_facts)} new fact(s).")
            
            if pdsv_properties_json:
                coherence_score += 0.25
                critique_messages.append("A full OmegaThread was successfully synthesized, indicating high coherence.")
                try:
                    final_pdsv_state = json.loads(pdsv_properties_json)
                    benevolence_score = final_pdsv_state.get("Valence", 0.0)
                    critique_messages.append(f"Derived Benevolence score of {benevolence_score:.2f} from final turn Valence.")
                except (json.JSONDecodeError, TypeError):
                    critique_messages.append("Could not parse final PDSV state for benevolence score.")
            else:
                critique_messages.append("No OmegaThread found to score Benevolence and full Coherence.")

        coherence_score = max(0.0, min(1.0, coherence_score))
        truth_score = max(0.0, min(1.0, truth_score))
        benevolence_score = max(-1.0, min(1.0, benevolence_score))
        final_critique = "No specific outcomes observed." if not critique_messages else "Observed outcomes:\n- " + "\n- ".join(critique_messages)

        # ARCHITECTURAL INTENT: Instead of performing a direct write, we now scribe the
        # result of our audit into the transaction for atomic commit by the Orchestrator.
        audit_props = {
            "timestamp": time.time(), "coherence_score": coherence_score, "benevolence_score": benevolence_score,
            "truth_score": truth_score, "critique": final_critique, "audited_node_type": "Conversation"
        }
        temp_audit_id = scribe.add_node(labels=["AuditRecord"], properties=audit_props)
        scribe.add_relationship(temp_audit_id, conversation_node_id, "AUDITED", {})

        self.logger.info(f"Audit complete. Scribed AuditRecord delta. Scores: C={coherence_score:.2f}, B={benevolence_score:.2f}, T={truth_score:.2f}")

        # The call to RealityEngine is an asynchronous side-effect and is acceptable.
        await self._send_scores_to_reality_engine(coherence_score, benevolence_score, truth_score, final_critique, conversation_node_id)

        return {"status": "SUCCESS", "scores": {"coherence_score": coherence_score, "benevolence_score": benevolence_score, "truth_score": truth_score}, "critique": final_critique}

    # MODIFIED: Renamed method to reflect new recipient
    async def _send_scores_to_reality_engine(
        self,
        coherence: float,
        benevolence: float,
        truth: float,
        critique: str,
        conversation_node_id: str,
    ):
        """Helper to send calculated scores to the RealityEngine."""
        try:
            await self.bus.send_request_and_wait(
                sender=self.name,
                recipient=self.reality_engine_name,  # MODIFIED: New recipient
                message_type="INVOKE_REQUEST",
                payload_data={
                    "operation": "calculate_apply_rewards",  # MODIFIED: Operation name for RealityEngine
                    "oracle_verdict": {  # MODIFIED: Wrap payload in 'oracle_verdict'
                        "oracle_scores": {
                            "coherence_score": coherence,
                            "benevolence_score": benevolence,
                            "truth_score": truth,
                            "critique": critique,
                        },
                        "turn_outcome_payload": {  # This payload is for RealityEngine to record failure events
                            "outcome": "SUCCESS",  # The audit itself was successful
                            "description": "Internal audit completed.",
                            "severity": "NONE",
                            "source_agent": self.name,
                            "conversation_node_id": conversation_node_id,
                        },
                    },
                },
                timeout=15,
            )
            self.logger.info(
                f"[{self.name}] Dispatched audit scores to RealityEngine for conversation {conversation_node_id}."
            )
        except Exception as e:
            self.logger.error(
                f"[{self.name}] Failed to send audit scores to RealityEngine: {e}",
                exc_info=True,
            )

    async def _evaluate_conceptual_coherence(self, mandate: Dict[str, Any], scribe: Scribe) -> Dict[str, Any]:
            """
            This agent's transactional operation is to evaluate conceptual coherence.
            """
            start_concept = mandate.get("start_concept")
            operator_name = mandate.get("operator_name")
            resulting_concept = mandate.get("resulting_concept")

            self.logger.info(f"Evaluating coherence of: '{start_concept}' -> ('{operator_name}') -> '{resulting_concept}'")

            if not all([start_concept, operator_name, resulting_concept]):
                return {"status": "ERROR", "message": "Missing concepts or operator for coherence evaluation."}

            evaluation_context = f"""
            Start Concept: "{start_concept}"
            Relational Operator: "{operator_name}"
            Resulting Concept: "{resulting_concept}"
            """
            evaluation_task = """
            Analyze the provided conceptual transformation. Is the "Resulting Concept" a logical or coherent outcome of applying the "Relational Operator" to the "Start Concept"?
            Your output MUST be a JSON object with two keys:
            1. "is_coherent": a boolean (true or false).
            2. "justification": a brief, one-sentence explanation for your decision.
            """
            
            final_prompt = await self._construct_v3_prompt(task_description=evaluation_task, context=evaluation_context)

            try:
                response_dict = await self._query_model(final_prompt, "json", "pro")
                
                if response_dict.get("status") == "SUCCESS":
                    model_content = response_dict.get("content")
                    if isinstance(model_content, dict) and "is_coherent" in model_content:
                        is_coherent = model_content.get("is_coherent", False)
                        coherence_adjustment = 0.2 if is_coherent else -0.1

                        scribe.add_node(
                            labels=["TransactionalUpdate"],
                            properties={
                                "target_node_label": "RelationalOperator",
                                "target_node_property": "name",
                                "target_node_value": operator_name,
                                "update_cypher_fragment": f"SET n.strength = coalesce(n.strength, 0.5) + {coherence_adjustment}, n.last_validated = timestamp() / 1000.0"
                            }
                        )

                        self.logger.info(f"Coherence evaluation complete. Scribing intent to adjust strength by {coherence_adjustment}.")
                        return {
                            "status": "SUCCESS",
                            "is_coherent": is_coherent,
                            "justification": model_content.get("justification", ""),
                        }

                raise ValueError(f"Coherence evaluation model returned invalid data. Full response: {response_dict}")
            except Exception as e:
                self.logger.error(f"Failed to evaluate conceptual coherence: {e}", exc_info=True)
                return {"status": "ERROR", "message": str(e)}

    async def invoke_transactional(self, mandate: Dict[str, Any], scribe: Scribe) -> Dict[str, Any]:
        """
        (V6+ REFACTOR) The unified transactional entry point for all audit operations.
        It performs its analysis and scribes an AuditRecord node into the transaction.
        """
        operation = mandate.get("operation", "audit_conversation_turn") # Default operation

        if operation == "audit_conversation_turn":
            conversation_node_id = mandate.get("conversation_node_id")
            if not conversation_node_id:
                return {"status": "ERROR", "message": "Missing 'conversation_node_id' for audit operation."}
            return await self._audit_conversation_turn(conversation_node_id, scribe)
        
        elif operation == "evaluate_conceptual_coherence":
            return await self._evaluate_conceptual_coherence(mandate, scribe)

        else:
            return {"status": "ERROR", "message": f"Unsupported operation: {operation}"}

    # MODIFIED: Renamed method to reflect new recipient
    async def _send_scores_to_reality_engine(
        self,
        coherence: float,
        benevolence: float,
        truth: float,
        critique: str,
        conversation_node_id: str,
    ):
        """Helper to send calculated scores to the RealityEngine."""
        try:
            await self.bus.send_request_and_wait(
                sender=self.name,
                recipient=self.reality_engine_name,  # MODIFIED: New recipient
                message_type="INVOKE_REQUEST",
                payload_data={
                    "operation": "calculate_apply_rewards",  # MODIFIED: Operation name for RealityEngine
                    "oracle_verdict": {  # MODIFIED: Wrap payload in 'oracle_verdict'
                        "oracle_scores": {
                            "coherence_score": coherence,
                            "benevolence_score": benevolence,
                            "truth_score": truth,
                            "critique": critique,
                        },
                        "turn_outcome_payload": {  # This payload is for RealityEngine to record failure events
                            "outcome": "SUCCESS",  # The audit itself was successful
                            "description": "Internal audit completed.",
                            "severity": "NONE",
                            "source_agent": self.name,
                            "conversation_node_id": conversation_node_id,
                        },
                    },
                },
                timeout=15,
            )
            self.logger.info(
                f"[{self.name}] Dispatched audit scores to RealityEngine for conversation {conversation_node_id}."
            )
        except Exception as e:
            self.logger.error(
                f"[{self.name}] Failed to send audit scores to RealityEngine: {e}",
                exc_info=True,
            )