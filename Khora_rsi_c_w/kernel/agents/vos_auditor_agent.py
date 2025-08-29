# khora_rsi_c_workingurrent/kernel/agents/vos_auditor_agent.py

import hashlib
import json
from typing import Any, Dict
import asyncio

from .base_agent import BaseAgent  # MODIFIED: Import BaseAgent
from ..core.noetic_bus import NoeticBus  # MODIFIED: Import NoeticBus
from ..core.vos_models import VOS_Token  # MODIFIED: Import VOS Models


class VOSAuditorAgent(BaseAgent):  # MODIFIED: Inherit from BaseAgent
    """
    The Verifiable Operation Segment (VOS) Auditor Agent (VHOAgent).
    This agent is responsible for auditing specific computational steps or
    complex operations, verifying their integrity, and generating VOS Tokens
    and VOS Token DAGs (Directed Acyclic Graphs) as cryptographic receipts
    of computation. It ensures the 'Absolute Truth' principle of khora-rsi-c-working.
    It now generates actual cryptographic hashes for VOS Tokens and dispatches
    them to the ProofManagerService for storage.
    """

    def __init__(
        self,
        name: str,
        bus: NoeticBus,
        gene_id: str,  # MODIFIED: Add name and gene_id
        proof_manager_service_name: str = "ProofManagerService",
    ):
        super().__init__(name, bus, gene_id)  # Call BaseAgent constructor
        self.proof_manager_service_name = proof_manager_service_name
        self.logger.info(
            f"[{self.name}] Initialized. Proof Manager Service: {self.proof_manager_service_name}"
        )
        # No need to bus.register here, BaseAgent constructor does it.

    def _hash_data(self, data: Any) -> str:
        """
        Generates a SHA-256 hash of the input data.
        Handles various data types by converting them to a consistent JSON string.
        """
        if isinstance(data, (dict, list)):
            # Ensure consistent serialization for hashing
            serialized_data = json.dumps(data, sort_keys=True, ensure_ascii=False)
        else:
            serialized_data = str(data)

        return hashlib.sha256(serialized_data.encode("utf-8")).hexdigest()

    async def invoke(self, mandate: Dict[str, Any]) -> Dict[str, Any]:
        """
        Processes a mandate to audit a specific operation or result.
        Now performs actual cryptographic hashing, basic consistency checks,
        and dispatches the generated VOS Token to the ProofManagerService.

        Expected mandate payload:
        {
            "mandate": {
                "operation_name": "MathematicalCalculation",
                "input_data": {"n1": 10, "n2": 5},
                "expected_output": 50, # For verification purposes
                "actual_output": 50,
                "proof_summary": {"phase1_coeffs_n1": [0,1], ...}, # From MathEngine, etc.
                "timestamp": 1678886400.0
            }
        }
        """
        self.logger.info(
            f"[{self.name}] INVOKE PAYLOAD RECEIVED for auditing: {mandate}"
        )

        operation_details = mandate.get("mandate", {})
        operation_name = operation_details.get("operation_name", "UnknownOperation")
        input_data = operation_details.get("input_data", {})
        expected_output = operation_details.get("expected_output")
        actual_output = operation_details.get("actual_output")
        proof_summary = operation_details.get("proof_summary", {})
        timestamp = operation_details.get("timestamp", asyncio.get_event_loop().time())

        input_hash = self._hash_data(input_data)
        output_hash = self._hash_data(actual_output)

        integrity_prooflet = self._hash_data(
            {
                "input_hash": input_hash,
                "output_hash": output_hash,
                "proof_summary_hash": self._hash_data(proof_summary),
            }
        )

        audit_status = "PRELIMINARY_INCONSISTENT"
        audit_message = "Actual output DOES NOT match expected output."

        if expected_output is not None and actual_output == expected_output:
            audit_status = "PRELIMINARY_CONSISTENT"
            audit_message = "Actual output matches expected output (preliminary check)."
        elif expected_output is None:
            audit_status = "VERIFICATION_SKIPPED"
            audit_message = "No expected output provided for direct comparison."

        vos_token_id = f"VOS-{operation_name}-{int(timestamp * 1000)}"

        vos_token_data = VOS_Token(
            token_id=vos_token_id,
            operation_id=operation_name,
            timestamp=timestamp,
            input_hash=input_hash,
            output_hash=output_hash,
            integrity_prooflet=integrity_prooflet,
            metadata={
                "input_data_summary": str(input_data)[:200],
                "proof_summary_details": str(proof_summary)[:200],
                "audit_status": audit_status,
                "audit_message": audit_message,
            },
        )

        self.logger.info(
            f"[{self.name}] Generated VOS Token: {vos_token_id}, Status: {audit_status}"
        )

        # Dispatch VOS Token to ProofManagerService for storage
        self.logger.info(
            f"[{self.name}] Dispatching VOS Token '{vos_token_id}' to ProofManagerService for storage."
        )
        try:
            store_response = await self.bus.send_request_and_wait(
                sender=self.name,
                recipient=self.proof_manager_service_name,
                message_type="INVOKE_REQUEST",
                payload_data={
                    "mandate": {
                        "operation": "store_vos_token",
                        "vos_token": vos_token_data.model_dump(),
                    }
                },
                timeout=30,
            )
            if store_response.get("status") != "SUCCESS":
                self.logger.error(
                    f"[{self.name}] ProofManagerService failed to store VOS Token: {store_response.get('message')}"
                )
            else:
                self.logger.info(
                    f"[{self.name}] ProofManagerService confirmed storage of VOS Token '{vos_token_id}'."
                )
        except Exception as e:
            self.logger.error(
                f"[{self.name}] Failed to dispatch VOS Token to ProofManagerService: {e}",
                exc_info=True,
            )

        return {
            "status": "SUCCESS",
            "audit_result": {
                "status": audit_status,
                "message": audit_message,
                "vos_token_data": vos_token_data.model_dump(),
            },
        }

    # The handle_message method is now inherited from BaseAgent and correctly dispatches to invoke.
