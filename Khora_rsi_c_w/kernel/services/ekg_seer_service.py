# khora_rsi_c_working/kernel/services/ekg_seer_service.py
import logging
import json
from pathlib import Path
from typing import Any, Dict

from ..core.noetic_bus import NoeticBus, Message
from ..core.system_prompt_models import SystemPrompt, SystemPromptExecutionParameters


class EKGSeerService:
    """
    The EKG-Seer-Service acts as the system's interface to its own self-knowledge.
    It constructs and provides structured SystemPrompt objects (Crystalline Genes)
    to agents upon their initialization by loading them from a centralized JSON file.
    """

    def __init__(self, name: str, bus: NoeticBus):
        self.name = name
        self.bus = bus
        self.logger = logging.getLogger(f"Service.{name}")
        self.logger.setLevel(logging.INFO)
        self.bus.register(self.name, self)

        self._crystalline_genes: Dict[str, Dict] = {}
        self._load_genes_from_file()
        self.logger.info(f"[{self.name}] Initialized and loaded {len(self._crystalline_genes)} Crystalline Genes.")

    def _load_genes_from_file(self):
        """Loads all Crystalline Genes from the dedicated JSON blueprint file."""
        # The path is relative to this file's location.
        # kernel/services/ekg_seer_service.py -> kernel/blueprints/prompts/crystalline_genes.json
        genes_path = Path(__file__).parent.parent / "blueprints/prompts/crystalline_genes.json"
        try:
            with open(genes_path, 'r', encoding='utf-8') as f:
                self._crystalline_genes = json.load(f)
            self.logger.info(f"Successfully loaded Crystalline Genes from {genes_path}")
        except FileNotFoundError:
            self.logger.critical(f"FATAL: Crystalline Genes file not found at {genes_path}. Agents cannot be initialized.")
            raise
        except json.JSONDecodeError as e:
            self.logger.critical(f"FATAL: Failed to parse Crystalline Genes file at {genes_path}. Error: {e}")
            raise

    async def handle_message(self, message: Message):
        """Handles requests for SystemPrompts from the NoeticBus."""
        response_payload = {"status": "ERROR", "message": "Unhandled request"}
        message_type_to_send = "ACK_UNHANDLED"

        if message.message_type == "FETCH_SYSTEM_PROMPT_REQUEST":
            gene_id = message.payload_data.get("gene_id")
            gene_data = self._crystalline_genes.get(gene_id)
            if gene_data:
                try:
                    prompt_object = SystemPrompt(
                        persona=gene_data["persona"],
                        reasoning_protocol=gene_data["reasoning_protocol"],
                        cognitive_architecture=gene_data["cognitive_architecture"],
                        execution_parameters=SystemPromptExecutionParameters(
                            **gene_data.get("execution_parameters", {})
                        ),
                    )
                    response_payload = {
                        "status": "SUCCESS",
                        "system_prompt": prompt_object,
                    }
                    message_type_to_send = "FETCH_SYSTEM_PROMPT_RESPONSE"
                except Exception as e:
                    self.logger.error(
                        f"Failed to construct SystemPrompt for '{gene_id}': {e}",
                        exc_info=True,
                    )
                    response_payload = {
                        "status": "ERROR",
                        "message": f"Data for gene '{gene_id}' is malformed.",
                    }
                    message_type_to_send = "FETCH_SYSTEM_PROMPT_RESPONSE"
            else:
                response_payload = {
                    "status": "ERROR",
                    "message": f"Crystalline Gene '{gene_id}' not found.",
                }
                message_type_to_send = "FETCH_SYSTEM_PROMPT_RESPONSE"

        await self.bus.send_message(
            sender=self.name,
            recipient=message.sender,
            message_type=message_type_to_send,
            payload_data=response_payload,
            response_to_correlation_id=message.correlation_id,
        )