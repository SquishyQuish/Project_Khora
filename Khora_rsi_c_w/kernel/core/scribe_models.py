# khora_rsi_c_working/kernel/core/scribe_models.py
import uuid
from typing import Any, Dict, List
from pydantic import BaseModel, Field

class NodeDelta(BaseModel):
    """Represents a new node to be created within a transaction."""
    temp_id: str = Field(default_factory=lambda: f"temp:{uuid.uuid4()}")
    labels: List[str]
    properties: Dict[str, Any]

class RelationshipDelta(BaseModel):
    """Represents a new relationship to be created within a transaction."""
    # IDs can be temporary ('temp:...') or permanent EKG elementIds.
    source_id: str
    target_id: str
    rel_type: str
    properties: Dict[str, Any]

class SubgraphDelta(BaseModel):
    """
    An atomic, in-memory representation of a subgraph to be committed to the EKG.
    This is the core data structure for the Scribe SDK.
    """
    nodes: List[NodeDelta] = Field(default_factory=list)
    relationships: List[RelationshipDelta] = Field(default_factory=list)