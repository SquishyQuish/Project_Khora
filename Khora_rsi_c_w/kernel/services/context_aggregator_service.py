# khora_rsi_working/kernel/services/context_aggregator_service.py
from typing import Any, Dict, List

from ..agents.base_agent import BaseAgent
from ..core.noetic_bus import NoeticBus
from ..core.message_models import Message


class ContextAggregatorService(BaseAgent):
    """
    The Context Aggregator Service is the second stage in the V3 conversational pipeline.
    It receives a 'plan_of_actions' from the TriageAgent and executes all
    data-gathering actions by calling the appropriate specialist agents (e.g.,
    DocumentIntelligenceAgent, ExecutionAgent). It then aggregates all results
    into a single, comprehensive context packet for the SynthesisAgent.
    """

    def __init__(self, name: str, bus: NoeticBus, gene_id: str):
        # This service is operational and doesn't need a complex persona,
        # but it inherits from BaseAgent to use the bus and have a consistent structure.
        super().__init__(name, bus, gene_id=gene_id)
        self.logger.info(f"[{self.name}] Initialized.")

    async def invoke(self, mandate: Dict[str, Any]) -> Dict[str, Any]:
        """
        Takes a plan_of_actions and returns a single string of aggregated context.
        """
        self.logger.info(
            f"[{self.name}] INVOKE received to aggregate context from plan."
        )
        plan_of_actions = mandate.get("plan_of_actions")

        if not isinstance(plan_of_actions, list):
            return {
                "status": "ERROR",
                "message": "Mandate missing or contains invalid 'plan_of_actions'.",
            }

        context_fragments: List[str] = []

        for action_item in plan_of_actions:
            action_type = action_item.get("action")
            action_content = action_item.get("content", "").strip()

            # This service only handles data-gathering actions.
            # State-changing actions (ADD_GOAL, etc.) and ANSWER_DIRECTLY are handled
            # by the SessionManagerAgent after this stage.
            if action_type == "SEARCH_WEB":
                self.logger.info(
                    f"[{self.name}] Executing web search for: '{action_content}'"
                )
                search_response = await self.bus.send_request_and_wait(
                    sender=self.name,
                    recipient="DocumentIntelligenceAgent",
                    message_type="INVOKE_REQUEST",
                    payload_data={"operation": "web_search", "query": action_content},
                    timeout=60,
                )
                if search_response and search_response.get("status") == "SUCCESS":
                    results = search_response.get("results", [])
                    formatted_results = []
                    for res in results:
                        content_snippet = (
                            res.get("content", "")[:1500] + "..."
                            if len(res.get("content", "")) > 1500
                            else res.get("content", "")
                        )
                        formatted_results.append(
                            f"Source: {res.get('title')}\nURL: {res.get('url')}\nContent: {content_snippet}"
                        )
                    context_fragments.append(
                        "--- REAL-TIME WEB SEARCH RESULTS ---\n"
                        + "\n\n".join(formatted_results)
                    )
                else:
                    context_fragments.append(
                        f"--- WEB SEARCH FAILED ---\nAttempted to search for '{action_content}' but failed: {search_response.get('message', 'Unknown error')}."
                    )

            elif action_type == "READ_FILE":
                self.logger.info(
                    f"[{self.name}] Executing file read for: '{action_content}'"
                )
                # ARCHITECTURAL INTENT: The ExecutionAgent uses a specific, secure message
                # protocol, not a generic 'invoke'. This change ensures we use the correct
                # message type ('READ_FILE_REQUEST') for this operation.
                read_response = await self.bus.send_request_and_wait(
                    sender=self.name,
                    recipient="ExecutionAgent",
                    message_type="READ_FILE_REQUEST",
                    payload_data={"file_path": action_content},
                    timeout=30,
                )
                if read_response and read_response.get("status") == "SUCCESS":
                    content = read_response.get("content", "")
                    truncated_content = (
                        content[:8000] + "\n... (file content truncated)"
                        if len(content) > 8000
                        else content
                    )
                    context_fragments.append(
                        f"--- FILE CONTENT ({action_content}) ---\n{truncated_content}"
                    )
                else:
                    error_message = read_response.get("message", "Unknown error")
                    error_type = read_response.get("error_type", "UNKNOWN")
                    context_fragments.append(
                        f"--- FILE READ FAILED ({action_content}) ---\nAttempt failed. Error: {error_message} (Type: {error_type})."
                    )

            elif action_type == "SOLVE_ANALOGY":
                # This is a conceptual placeholder for a more advanced analogy solver.
                # For now, we'll just log the attempt.
                self.logger.info(
                    f"[{self.name}] Executing analogy search for: '{action_content}'"
                )
                context_fragments.append(
                    f"--- ANALOGY CONTEXT ---\nAn analogy was requested for '{action_content}'. The SynthesisAgent should interpret this concept."
                )

        aggregated_context = (
            "\n\n".join(context_fragments)
            if context_fragments
            else "No data-gathering actions were performed based on the triage plan."
        )
        self.logger.info(
            f"[{self.name}] Context aggregation complete. Total context size: {len(aggregated_context)} bytes."
        )

        return {"status": "SUCCESS", "aggregated_context": aggregated_context}
