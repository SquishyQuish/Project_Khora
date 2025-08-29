# refractor/kernel/agents/base_agent.py
import logging
from typing import Any, Dict, Optional
import asyncio

from ..core.noetic_bus import NoeticBus, Message
from ..core.system_prompt_models import SystemPrompt


class BaseAgent:
    """
    A base class for all reasoning agents in khora-rsi-c-working.
    Handles common initialization, including fetching and embodying a persistent
    SystemPrompt that defines the agent's core identity and directives.
    (KASA v1.0 Protocol Compliant)
    """

    def __init__(self, name: str, bus: NoeticBus, gene_id: str):
        self.name = name
        self.bus = bus
        self.gene_id = gene_id
        self.logger = logging.getLogger(f"Agent.{name}")
        self.logger.setLevel(logging.INFO)

        self.system_prompt: Optional[SystemPrompt] = None

        self.bus.register(self.name, self)
        self.logger.info(
            f"[{self.name}] Initialized with gene_id: '{self.gene_id}'. Call async_setup() to load system prompt."
        )

    async def async_setup(self):
        """Asynchronously fetches and sets the agent's core system prompt if a gene_id is provided."""
        if not self.gene_id:
            self.logger.info(
                f"[{self.name}] No gene_id provided. Skipping System Prompt loading."
            )
            return

        self.logger.info(f"[{self.name}] Fetching System Prompt '{self.gene_id}'...")
        try:
            response = await self.bus.send_request_and_wait(
                sender=self.name,
                recipient="EKGSeerService",
                message_type="FETCH_SYSTEM_PROMPT_REQUEST",
                payload_data={"gene_id": self.gene_id}, # UNIFIED
                timeout=15,
            )
            if response.get("status") == "SUCCESS":
                self.system_prompt = response.get("system_prompt")
                if self.system_prompt and isinstance(self.system_prompt, SystemPrompt):
                    self.logger.info(
                        f"[{self.name}] System Prompt successfully loaded and embodied."
                    )
                else:
                    raise ValueError(
                        f"EKGSeerService returned success but an invalid prompt object. Type: {type(self.system_prompt)}"
                    )
            else:
                raise RuntimeError(
                    f"Could not fetch System Prompt '{self.gene_id}'. EKG response: {response.get('message')}"
                )
        except Exception as e:
            self.logger.critical(
                f"[{self.name}] FATAL: Could not embody System Prompt. Agent may not function. Error: {e}",
                exc_info=True,
            )

    async def handle_message(self, message: Message):
        """
        Standard entry point for receiving messages. It delegates INVOKE_REQUEST
        to the agent's specific core logic.
        (KASA v1.0 Protocol Compliant)
        """
        self.logger.info(
            f"[{self.name}] Received message from {message.sender}: Type={message.message_type}"
        )

        if message.message_type in ["ACK_UNHANDLED", "ACK_PDSV_THRESHOLD"]:
            self.logger.warning(
                f"[{self.name}] Received terminal message '{message.message_type}' from {message.sender} regarding CorrID {message.response_to_correlation_id}. Terminating exchange."
            )
            return

        if message.message_type == "INVOKE_REQUEST":
            response_payload = await self.invoke(message.payload_data) # UNIFIED
            message_type_to_send = "INVOKE_RESPONSE"
        else:
            self.logger.warning(f"[{self.name}] Unhandled message type '{message.message_type}' from {message.sender}. Sending ACK_UNHANDLED.")
            response_payload = {
                "status": "ERROR",
                "message": f"Unhandled message type: {message.message_type}",
                "original_message_type": message.message_type,
            }
            message_type_to_send = "ACK_UNHANDLED"

        await self.bus.send_message(
            sender=self.name,
            recipient=message.sender,
            message_type=message_type_to_send,
            payload_data=response_payload, # UNIFIED
            response_to_correlation_id=message.correlation_id,
        )
        self.logger.info(
            f"[{self.name}] Sent {message_type_to_send} for CorrID: {message.correlation_id}"
        )

    async def _query_model(
        self, prompt: str, response_type: str = "text", model_name: str = None
    ) -> Dict[str, Any]:
        """
        A more resilient method to query the model service.
        It ALWAYS returns a dictionary with a 'status' key, and never raises an exception itself.
        Callers are responsible for checking the status.
        """
        self.logger.info(
            f"[{self.name}] Sending query to ChimeraModelService (type: {response_type})..."
        )
        try:
            payload = {"prompt": prompt, "response_type": response_type}
            if model_name:
                payload["model_tier"] = model_name
                self.logger.info(
                    f"[{self.name}] Requesting specific model tier: {model_name}"
                )

            response = await self.bus.send_request_and_wait(
                sender=self.name,
                recipient="ChimeraModelService",
                message_type="QUERY_MODEL_REQUEST",
                payload_data=payload,
                timeout=300,
            )
            # Pass the entire response dictionary from the service through.
            # It will contain 'status', and 'content' or 'message'.
            return response

        except Exception as e:
            self.logger.error(
                f"[{self.name}] An exception occurred while waiting for ChimeraModelService: {e}",
                exc_info=True,
            )
            # Construct a standard error response if the wait itself fails (e.g., timeout).
            return {"status": "ERROR", "message": f"Exception during model query: {e}"}

    async def invoke(self, mandate: Dict[str, Any]) -> Dict[str, Any]:
        """
        This method must be implemented by subclasses. It contains the
        agent's core, specialized logic.
        """
        raise NotImplementedError("Subclasses must implement the invoke method.")

    async def _construct_v3_prompt(
        self, task_description: str, context: str = ""
    ) -> str:
        """
        Constructs a prompt using the agent's embodied SystemPrompt.
        """
        if not self.system_prompt:
            self.logger.error(
                f"[{self.name}] Cannot construct prompt; SystemPrompt not loaded. Using fallback."
            )
            return f"TASK: {task_description}\n\nCONTEXT: {context}\n\nRESPONSE:"

        final_prompt_parts = [
            self.system_prompt.persona,
            "--- REASONING PROTOCOL (MANDATORY) ---",
            self.system_prompt.reasoning_protocol,
        ]
        if context:
            final_prompt_parts.extend(["--- CONTEXT ---", context])

        final_prompt_parts.extend(["--- TASK ---", task_description])

        return "\n".join(final_prompt_parts)