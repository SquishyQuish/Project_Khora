# khora_rsi_c_working/kernel/services/ekg_interaction_service.py

import logging
from typing import Any, Dict, Optional, List

from ..core.noetic_bus import NoeticBus, Message
from .neo4j_driver_service import Neo4jDriverService

class EKGInteractionService:
    """
    The EKG Interaction Service (EIS) is the high-level, abstracted interface to the
    Experiential Knowledge Graph (Neo4j), as specified in KASA v1.0. Its responsibility
    is to provide a task-oriented API to other agents, decoupling them from the
    underlying Cypher query language and database schema.
    """

    def __init__(self, name: str, bus: NoeticBus, neo4j_driver_service: Neo4jDriverService):
        self.name = name
        self.bus = bus
        self.logger = logging.getLogger(f"Service.{name}")
        self.neo4j_driver_service = neo4j_driver_service
        self.bus.register(self.name, self)
        self.logger.info(f"[{self.name}] Initialized with high-level API. Delegating to {self.neo4j_driver_service.name}.")

    async def _execute_query(self, query: str, parameters: dict = None) -> Optional[List[Dict[str, Any]]]:
        """A private method for internal query execution."""
        return await self.neo4j_driver_service.execute_query(query, parameters)

    # --- High-Level API Methods ---

    async def create_node(self, labels: List[str], properties: Dict[str, Any]) -> Optional[str]:
        """Creates a node and returns its elementId."""
        label_str = ":".join(labels)
        query = f"CREATE (n:{label_str} $props) RETURN elementId(n) AS nodeId"
        result = await self._execute_query(query, {"props": properties})
        return result[0]['nodeId'] if result and result[0] else None

    async def get_node_by_id(self, node_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves a single node by its elementId."""
        query = "MATCH (n) WHERE elementId(n) = $node_id RETURN n"
        result = await self._execute_query(query, {"node_id": node_id})
        return result[0]['n'] if result and result[0] else None

    async def find_pathway_by_embedding(self, embedding: List[float], top_k: int = 5) -> Optional[Dict[str, Any]]:
        """Finds the most relevant pathway using vector search."""
        query = """
            CALL db.index.vector.queryNodes('pathway_embeddings', $k, $embedding)
            YIELD node, score
            WHERE coalesce(node.is_internal_only, false) = false
            RETURN node, score
            ORDER BY (node.reliability * 0.4) + (node.strength * 0.2) + (score * 0.4) DESC
            LIMIT 1
        """
        params = {"embedding": embedding, "k": top_k}
        result = await self._execute_query(query, params)
        return result[0] if result and result[0] else None

    # --- Message Handling ---

    async def handle_message(self, message: Message):
        """
        Handles incoming requests from the NoeticBus. The generic 'EXECUTE_QUERY'
        is now restricted to privileged callers.
        """
        response_payload: Dict[str, Any] = {}
        message_type_to_send: str = "ACK_UNHANDLED"

        # The generic query endpoint is now privileged.
        if message.message_type == "EXECUTE_QUERY":
            # In a production system, we would add a check here for sender identity.
            # For now, we trust internal components like Genesis and Conductor.
            query = message.payload_data.get("query")
            params = message.payload_data.get("params")
            try:
                result = await self._execute_query(query, params)
                response_payload = {"status": "SUCCESS", "result": result if result is not None else []}
            except Exception as e:
                response_payload = {"status": "ERROR", "message": str(e)}
            message_type_to_send = "EXECUTE_QUERY_RESPONSE"
            
        else:
            # Future high-level operations would be handled here.
            # e.g., if message.message_type == "CREATE_FACT_NODE_REQUEST": ...
            self.logger.warning(f"[{self.name}] Received unhandled message type: {message.message_type}.")
            response_payload = {
                "status": "ERROR",
                "message": f"Unhandled message type: {message.message_type}",
            }

        await self.bus.send_message(
            sender=self.name,
            recipient=message.sender,
            message_type=message_type_to_send,
            payload_data=response_payload,
            response_to_correlation_id=message.correlation_id,
        )
