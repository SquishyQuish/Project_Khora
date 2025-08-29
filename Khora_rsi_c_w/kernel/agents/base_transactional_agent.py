# kernel/agents/base_transactional_agent.py
from abc import ABC, abstractmethod
from typing import Any, Dict

from .base_agent import BaseAgent
from ..core.scribe_sdk import Scribe
from ..core.scribe_models import SubgraphDelta

class BaseTransactionalAgent(BaseAgent, ABC):
    """
    An abstract base class for agents that participate in the Living Codex's
    transactional pathways. It enforces the Scribe's Mandate.

    This class provides a strict contract: any agent inheriting from it MUST
    implement the `invoke_transactional` method. The base `invoke` method is
    overridden to handle the boilerplate of creating a Scribe, calling the
    transactional logic, and packaging the final SubgraphDelta into the
    response, ensuring architectural compliance.
    """

    @abstractmethod
    async def invoke_transactional(self, mandate: Dict[str, Any], scribe: Scribe) -> Dict[str, Any]:
        """
        This method must be implemented by subclasses. It contains the agent's
        core, specialized logic within a transactional context.

        Args:
            mandate (Dict[str, Any]): The payload data for the invocation.
            scribe (Scribe): The Scribe instance for this transaction, used to
                             add nodes and relationships to the delta.

        Returns:
            Dict[str, Any]: A dictionary containing the results of the agent's
                            operation. This dictionary will be merged with the
                            final response payload. It should NOT contain the
                            subgraph_delta itself.
        """
        raise NotImplementedError("Subclasses must implement the invoke_transactional method.")

    async def invoke(self, mandate: Dict[str, Any]) -> Dict[str, Any]:
        """
        The final, overridden entry point for all transactional agents.
        This method enforces the Scribe's Mandate. It is not to be overridden
        by subclasses.
        """
        scribe = Scribe()
        try:
            # The core logic is delegated to the abstract transactional method.
            response_payload = await self.invoke_transactional(mandate, scribe)

            if not isinstance(response_payload, dict):
                self.logger.error(f"[{self.name}] CRITICAL: invoke_transactional did not return a dictionary. Returned type: {type(response_payload)}")
                return {
                    "status": "ERROR",
                    "message": "Agent's transactional logic returned an invalid type."
                }

            # Automatically attach the generated delta to the final response.
            response_payload["subgraph_delta"] = scribe.delta.model_dump()
            return response_payload

        except Exception as e:
            self.logger.error(f"[{self.name}] An unhandled exception occurred in invoke_transactional: {e}", exc_info=True)
            return {
                "status": "ERROR",
                "message": f"An exception occurred in the agent's core logic: {e}",
                "subgraph_delta": scribe.delta.model_dump() # Return empty delta on error
            }