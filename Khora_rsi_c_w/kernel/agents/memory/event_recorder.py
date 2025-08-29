# khora_rsi_working/kernel/agents/memory/event_recorder.py
import json
import time
from typing import Any, Dict, List

from ..base_transactional_agent import BaseTransactionalAgent, Scribe
from ...core.noetic_bus import NoeticBus

class EventRecorder(BaseTransactionalAgent):
    """
    (Living Codex v5 Compliant) The Event Recorder is a specialized memory agent that
    acts as a pure Scribe. It transforms system event data into a SubgraphDelta,
    which it returns to the Orchestrator for transactional commit. It no longer
    writes directly to the EKG.
    """

    def __init__(self, name: str, bus: NoeticBus, gene_id: str):
        super().__init__(name, bus, gene_id)
        self.logger.info(f"[{self.name}] Initialized as a pure Scribe for system events.")

    async def _get_embedding(self, text: str) -> List[float]:
        """Requests an embedding from the centralized EmbeddingService."""
        try:
            response = await self.bus.send_request_and_wait(
                sender=self.name,
                recipient="EmbeddingService",
                message_type="GET_EMBEDDING_REQUEST",
                payload_data={"text": text},
                timeout=15,
            )
            if response and response.get("status") == "SUCCESS":
                return response.get("embedding", [])
        except Exception as e:
            self.logger.error(f"[{self.name}] Failed to get embedding from EmbeddingService: {e}", exc_info=True)
        return [0.0] * 384 # Fallback to a zero vector

    async def _scribe_generic_event_delta(self, event_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Creates and returns a SubgraphDelta for a generic system event.
        """
        self.logger.info(f"[{self.name}] Scribing delta for event triggered by '{event_data.get('trigger_type', 'UNKNOWN')}'...")
        try:
            scribe = Scribe()
            timestamp = event_data.get("timestamp", time.time())
            trigger_type = event_data.get("trigger_type", "UNKNOWN_EVENT")

            node_labels = ["SystemEvent"]
            if trigger_type in ["PDSV_Tick", "PDSV_Update", "OracleAssessment", "External_Signal_Received"]:
                node_labels.append("PDSVStateChange")

            event_id = f"{node_labels[-1]}-{int(timestamp * 1000)}"
            event_summary = event_data.get("event_summary", "No summary provided.")
            embedding = await self._get_embedding(event_summary)

            node_properties = {
                "event_id": event_id,
                "timestamp": timestamp,
                "trigger_type": trigger_type,
                "event_summary": event_summary,
                "properties_json": json.dumps(event_data.get("properties", {})),
                "embedding": embedding,
            }

            temp_event_id = scribe.add_node(labels=node_labels, properties=node_properties)

            # The related_conversation_node_id will be a permanent EKG elementId passed by the Orchestrator
            related_convo_id = event_data.get("related_conversation_node_id")
            if related_convo_id:
                self.logger.info(f"[{self.name}] Scribing relationship from event to conversation {related_convo_id}.")
                scribe.add_relationship(
                    source_id=related_convo_id, # The Conversation node is the source
                    target_id=temp_event_id,    # The new Event node is the target
                    rel_type="CAUSED_EVENT",
                    properties={
                        "description": "This conversation turn led to this system event.",
                        "weight": 1.0,
                        "timestamp": timestamp,
                    }
                )

            return {"status": "SUCCESS", "subgraph_delta": scribe.delta.model_dump()}

        except Exception as e:
            self.logger.error(f"[{self.name}] ERROR creating system event delta: {e}", exc_info=True)
            return {"status": "ERROR", "message": str(e)}

    async def invoke_transactional(self, mandate: Dict[str, Any], scribe: Scribe) -> Dict[str, Any]:
        """
        The transactional entry point for the EventRecorder. It scribes a system event.
        """
        event_data = mandate.get("event_data")
        if not event_data:
            return {"status": "ERROR", "message": "Missing 'event_data' in mandate."}

        self.logger.info(f"[{self.name}] Scribing delta for event triggered by '{event_data.get('trigger_type', 'UNKNOWN')}'...")
        timestamp = event_data.get("timestamp", time.time())
        trigger_type = event_data.get("trigger_type", "UNKNOWN_EVENT")

        node_labels = ["SystemEvent"]
        if trigger_type in ["PDSV_Tick", "PDSV_Update", "OracleAssessment", "External_Signal_Received"]:
            node_labels.append("PDSVStateChange")

        event_id = f"{node_labels[-1]}-{int(timestamp * 1000)}"
        event_summary = event_data.get("event_summary", "No summary provided.")
        embedding = await self._get_embedding(event_summary)

        node_properties = {
            "event_id": event_id, "timestamp": timestamp, "trigger_type": trigger_type,
            "event_summary": event_summary, "properties_json": json.dumps(event_data.get("properties", {})),
            "embedding": embedding,
        }
        temp_event_id = scribe.add_node(labels=node_labels, properties=node_properties)

        related_convo_id = event_data.get("related_conversation_node_id")
        if related_convo_id:
            scribe.add_relationship(
                source_id=related_convo_id, target_id=temp_event_id, rel_type="CAUSED_EVENT",
                properties={"description": "This conversation turn led to this system event.", "weight": 1.0, "timestamp": timestamp}
            )

        return {"status": "SUCCESS"}
