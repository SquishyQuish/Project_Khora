# khora_rsi_c_working/kernel/core/scribe_sdk.py
from .scribe_models import NodeDelta, RelationshipDelta, SubgraphDelta
from typing import Any, Dict, List

class Scribe:
    """A helper class to facilitate the creation of a SubgraphDelta."""
    def __init__(self):
        self.delta = SubgraphDelta()

    def add_node(self, labels: List[str], properties: Dict[str, Any]) -> str:
        """
        Adds a new node to the delta and returns its temporary ID.
        
        Returns:
            str: The temporary in-memory ID for the new node.
        """
        node_delta = NodeDelta(labels=labels, properties=properties)
        self.delta.nodes.append(node_delta)
        return node_delta.temp_id

    def add_relationship(self, source_id: str, target_id: str, rel_type: str, properties: Dict[str, Any]):
        """Adds a new relationship to the delta."""
        rel_delta = RelationshipDelta(
            source_id=source_id,
            target_id=target_id,
            rel_type=rel_type,
            properties=properties
        )
        self.delta.relationships.append(rel_delta)