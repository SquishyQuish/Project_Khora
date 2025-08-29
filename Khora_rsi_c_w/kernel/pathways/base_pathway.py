# kernel/pathways/base_pathway.py
from abc import ABC, abstractmethod
from typing import Any, Dict

from ..core.noetic_bus import NoeticBus
from ..orchestrator.transactional_context import TransactionalContext

class BasePathway(ABC):
    """
    The abstract base class for all code-native, executable Pathways.
    This is the core of the Conductor Protocol, turning pathways from
    simple data into living, self-contained cognitive processes.
    """
    def __init__(self, name: str, bus: NoeticBus):
        self.name = name
        self.bus = bus

    @abstractmethod
    async def execute(self, initial_context: Dict[str, Any], transaction: TransactionalContext) -> Dict[str, Any]:
        """
        Executes the full logic of the pathway.

        Args:
            initial_context (Dict[str, Any]): The initial data for the pathway,
                                              e.g., user_prompt, temporal_data.
            transaction (TransactionalContext): The active in-memory transaction
                                                for this cognitive event.

        Returns:
            Dict[str, Any]: The final result of the pathway execution, which will
                            be sent back to the original caller.
        """
        raise NotImplementedError("Subclasses must implement the execute method.")