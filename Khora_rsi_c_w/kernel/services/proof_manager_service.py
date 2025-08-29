# khora_rsi_c_working_current/kernel/services/proof_manager_service.py

import logging
from typing import Any, Dict
import json
import time  # Added for timestamp in _store_vos_token_dag

from ..core.noetic_bus import NoeticBus, Message
from ..core.vos_models import VOS_Token  # Import VOS models


class ProofManagerService:
    """
    The Proof Manager Service is responsible for persisting Verifiable Operation Segment (VOS)
    Tokens and VOS Token DAGs into the Experiential Knowledge Graph (EKG) via the EKGInteractionService.
    It acts as the central custodian for Khora's auditable computational history.
    """

    def __init__(self, name: str, bus: NoeticBus):
        self.name = name
        self.bus = bus
        self.logger = logging.getLogger(f"Service.{name}")
        self.logger.setLevel(logging.INFO)
        self.logger.info(f"[{self.name}] Initialized.")
        self.bus.register(self.name, self)

    async def _store_vos_token(self, vos_token_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Stores a single VOS Token in the EKG via the EKGInteractionService.
        """
        self.logger.info(
            f"[{self.name}] Request to store VOS Token: {vos_token_data.get('token_id')}"
        )
        try:
            # Convert VOS_Token Pydantic object to dict if it came as one
            if isinstance(vos_token_data, VOS_Token):
                token_props = vos_token_data.model_dump()
            else:
                token_props = vos_token_data.copy()

            # Ensure metadata is a JSON string for Neo4j
            if "metadata" in token_props and isinstance(token_props["metadata"], dict):
                token_props["metadata_json"] = json.dumps(token_props["metadata"])
                del token_props["metadata"]

            query = """
                CREATE (vt:VOS_Token)
                SET vt = $props
                RETURN vt.token_id AS stored_token_id
            """

            # Prepare properties for the query, ensuring all expected keys exist
            params = {
                "props": {
                    "token_id": token_props.get("token_id"),
                    "operation_id": token_props.get("operation_id"),
                    "timestamp": token_props.get("timestamp"),
                    "input_hash": token_props.get("input_hash"),
                    "output_hash": token_props.get("output_hash"),
                    "integrity_prooflet": token_props.get("integrity_prooflet"),
                    "parameters_hash": token_props.get("parameters_hash"),
                    "predecessor_ids": token_props.get("predecessor_ids", []),
                    "metadata": token_props.get(
                        "metadata_json", "{}"
                    ),  # Use the JSON string key
                    "provenance_tracked_at": token_props.get("provenance_tracked_at"),
                    "input_state_hash_calculated": token_props.get(
                        "input_state_hash_calculated"
                    ),
                    "output_state_hash_calculated": token_props.get(
                        "output_state_hash_calculated"
                    ),
                    "embedding": token_props.get(
                        "embedding", [0.0] * 384
                    ),  # Default embedding
                }
            }

            # MODIFICATION START: Change recipient from "MemoryAgent" to "EKGInteractionService"
            response = await self.bus.send_request_and_wait(
                sender=self.name,
                recipient="EKGInteractionService",  # CORRECTED RECIPIENT
                message_type="EXECUTE_QUERY",
                payload_data={"query": query, "params": params},
                timeout=30,
            )
            # MODIFICATION END

            if response.get("status") == "SUCCESS" and response.get("result"):
                stored_id = response["result"][0]["stored_token_id"]
                self.logger.info(
                    f"[{self.name}] Successfully stored VOS Token via EKGInteractionService: {stored_id}"
                )
                return {"status": "SUCCESS", "stored_token_id": stored_id}
            else:
                raise Exception(
                    f"EKGInteractionService failed to store VOS Token: {response.get('message', 'Unknown error')}"
                )
        except Exception as e:
            self.logger.error(
                f"[{self.name}] Error storing VOS Token: {e}", exc_info=True
            )
            return {"status": "ERROR", "message": str(e)}

    async def _store_vos_token_dag(
        self, vos_token_dag_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Stores a VOS Token DAG (and its constituent tokens if not already present) in the EKG.
        This functionality should be handled by the MemoryForgeAgent.
        """
        self.logger.info(
            f"[{self.name}] Request to store VOS Token DAG: {vos_token_dag_data.get('dag_id')}"
        )
        try:
            # This is a complex consolidation task. The correct agent for this is MemoryForgeAgent.
            # We will send an INVOKE_REQUEST with a specific payload structure that MemoryForgeAgent
            # can use within its consolidate_interaction method.

            # This assumes a conversation context is not strictly necessary for storing a VOS DAG,
            # or we can provide a placeholder.
            consolidation_payload = {
                "operation": "store",
                "user_input": f"VOS DAG Ingestion: {vos_token_dag_data.get('dag_id')}",
                "ai_response": "Storing verifiable computational proof.",
                "temporal_data": {
                    "timestamp": vos_token_dag_data.get("timestamp", time.time()),
                    "session_turn": -1,
                    "global_turn": -1,
                },
                "triage_data": {
                    "user_intent": "VOS_AUDIT",
                    "domain_classification": "SYSTEM_INTEGRITY",
                },
                "gamified_event_data": {"vos_token_dag_data": vos_token_dag_data},
            }

        # ARCHITECTURAL INTENT: VOS DAGs are a form of memory and should be handled
        # by the memory subsystem. We dispatch them to the MemoryConsolidator.
            response = await self.bus.send_request_and_wait(
                sender=self.name,
                recipient="MemoryConsolidator",
                message_type="INVOKE_REQUEST",
                payload_data=consolidation_payload,
                timeout=60,
            )

            if response.get("status") == "SUCCESS":
                self.logger.info(
                    f"[{self.name}] Successfully dispatched VOS Token DAG to MemoryConsolidator for storage."
                )
                return {
                    "status": "SUCCESS",
                    "message": "VOS Token DAG dispatched to MemoryForgeAgent.",
                }
            else:
                raise Exception(
                    f"MemoryForgeAgent failed to process VOS Token DAG: {response.get('message', 'Unknown error')}"
                )

        except Exception as e:
            self.logger.error(
                f"[{self.name}] Error storing VOS Token DAG: {e}", exc_info=True
            )
            return {"status": "ERROR", "message": str(e)}

    async def handle_message(self, message: Message):
        """Handles requests from the NoeticBus."""
        response_payload = {"status": "ERROR", "message": "Unhandled request"}
        message_type_to_send = "INVOKE_RESPONSE"  # Default for INVOKE_REQUEST

        if message.message_type == "INVOKE_REQUEST":
            mandate = message.payload_data.get("mandate", {})
            operation = mandate.get("operation")

            if operation == "store_vos_token":
                vos_token_data = mandate.get("vos_token")
                if vos_token_data:
                    response_payload = await self._store_vos_token(vos_token_data)
                else:
                    response_payload = {
                        "status": "ERROR",
                        "message": "Missing 'vos_token' in mandate for store_vos_token.",
                    }
            elif operation == "store_vos_token_dag":
                vos_token_dag_data = mandate.get("vos_token_dag")
                if vos_token_dag_data:
                    response_payload = await self._store_vos_token_dag(
                        vos_token_dag_data
                    )
                else:
                    response_payload = {
                        "status": "ERROR",
                        "message": "Missing 'vos_token_dag' in mandate for store_vos_token_dag.",
                    }
            else:
                response_payload = {
                    "status": "ERROR",
                    "message": f"Unsupported operation: '{operation}'",
                }
        else:
            message_type_to_send = "ACK_UNHANDLED"

        await self.bus.send_message(
            sender=self.name,
            recipient=message.sender,
            message_type=message_type_to_send,
            payload_data=response_payload,
            response_to_correlation_id=message.correlation_id,
        )
