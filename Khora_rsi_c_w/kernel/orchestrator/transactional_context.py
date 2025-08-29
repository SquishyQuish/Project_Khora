# kernel/orchestrator/transactional_context.py
from typing import Dict, List, Any
from ..core.scribe_models import SubgraphDelta, NodeDelta
import time

class TransactionalContext:
    """
    (Khora V6+ Refactor) Manages the in-memory state of a single, atomic cognitive
    transaction. It aggregates SubgraphDeltas and now maintains a full
    "Eidetic Trace" of the execution for perfect observability.
    """
    def __init__(self):
        self.master_delta = SubgraphDelta()
        self.temp_id_map: Dict[str, NodeDelta] = {}
        self.execution_log: List[Dict[str, Any]] = []
        self.start_time = time.time()

    def log_step(self, agent_name: str, operation: str, mandate: Dict, result: Dict, duration: float):
        """
        Logs a single, complete step of the cognitive process to the Eidetic Trace.
        This captures the "flight data" of the thought process.
        """
        # We avoid logging the transactional_context itself to prevent circular references
        clean_mandate = {k: v for k, v in mandate.items() if k != 'transactional_context'}
        
        self.execution_log.append({
            "timestamp": time.time(),
            "agent_name": agent_name,
            "operation": operation,
            "mandate": clean_mandate,
            "result": result,
            "duration_seconds": duration,
        })
        self.execution_log: List[Dict[str, Any]] = []
        self.start_time = time.time()

    def log_step(self, agent_name: str, operation: str, mandate: Dict, result: Dict, duration: float):
        """
        Logs a single, complete step of the cognitive process to the Eidetic Trace.
        This captures the "flight data" of the thought process.
        """
        # We avoid logging the transactional_context itself to prevent circular references
        clean_mandate = {k: v for k, v in mandate.items() if k != 'transactional_context'}
        
        self.execution_log.append({
            "timestamp": time.time(),
            "agent_name": agent_name,
            "operation": operation,
            "mandate": clean_mandate,
            "result": result,
            "duration_seconds": duration,
        })

    def merge_delta(self, delta: SubgraphDelta):
        """
        Merges a new SubgraphDelta from an agent into the master delta
        for this transaction.
        """
        for node in delta.nodes:
            self.master_delta.nodes.append(node)
            self.temp_id_map[node.temp_id] = node
        
        self.master_delta.relationships.extend(delta.relationships)

    def query_in_memory_nodes(self, label: str) -> List[NodeDelta]:
        """
        Retrieves all nodes with a specific label from the current
        in-memory transaction delta. This is the "In-Memory Oracle".
        """
        return [
            node for node in self.master_delta.nodes
            if label in node.labels
        ]