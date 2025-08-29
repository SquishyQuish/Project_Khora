# kernel/services/config_service.py
import logging
from typing import Any, Dict, List
import yaml
from pathlib import Path

from ..core.noetic_bus import NoeticBus, Message

class ConfigService:
    """
    A centralized service for loading and providing system configuration.
    It reads from a single YAML file to determine which agents and services
    to initialize, decoupling the main application loop from the system's
    composition.
    """
    def __init__(self, name: str, bus: NoeticBus, config_path: Path):
        self.name = name
        self.bus = bus
        self.config_path = config_path
        self.logger = logging.getLogger(f"Service.{name}")
        self.config: Dict[str, Any] = {}
        self.bus.register(self.name, self)
        self._load_config()

    def _load_config(self):
        """Loads the configuration from the specified YAML file."""
        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                self.config = yaml.safe_load(f)
            self.logger.info(f"[{self.name}] Configuration loaded successfully from {self.config_path}")
        except FileNotFoundError:
            self.logger.critical(f"[{self.name}] FATAL: Configuration file not found at {self.config_path}. Cannot start kernel.")
            raise
        except yaml.YAMLError as e:
            self.logger.critical(f"[{self.name}] FATAL: Error parsing configuration file {self.config_path}: {e}")
            raise

    def get_agents_to_start(self) -> List[Dict[str, Any]]:
        """Returns the list of agent configurations."""
        return self.config.get('agents', [])

    def get_services_to_start(self) -> List[Dict[str, Any]]:
        """Returns the list of service configurations."""
        return self.config.get('services', [])

    async def handle_message(self, message: Message):
        """Handles requests for configuration data."""
        response_payload = {"status": "ERROR", "message": "Unhandled request"}
        message_type_to_send = "ACK_UNHANDLED"

        if message.message_type == "GET_CONFIG_REQUEST":
            key = message.payload_data.get("key")
            if key:
                value = self.config.get(key)
                response_payload = {"status": "SUCCESS", "key": key, "value": value}
            else:
                response_payload = {"status": "SUCCESS", "config": self.config}
            message_type_to_send = "GET_CONFIG_RESPONSE"

        await self.bus.send_message(
            sender=self.name,
            recipient=message.sender,
            message_type=message_type_to_send,
            payload_data=response_payload,
            response_to_correlation_id=message.correlation_id,
        )