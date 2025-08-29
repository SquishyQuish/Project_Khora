# khora_rsi_c_working/kernel/services/type_management_service.py
import logging
import inspect
import pkgutil
from typing import Any, Dict, Optional, Type

from pydantic import BaseModel, ValidationError

from ..agents.base_agent import BaseAgent
from ..core.noetic_bus import NoeticBus, Message
from .. import core # Import the core package to scan for models

class TypeManagementService(BaseAgent):
    """
    Implements the PTMS (Precision & Type Management System) concept from KASA v1.0.
    This service acts as the central authority for data integrity, validating that
    all data passed between components matches the required types and constraints.
    """

    def __init__(self, name: str, bus: NoeticBus, gene_id: str):
        super().__init__(name, bus, gene_id)
        self.schema_registry: Dict[str, Type[BaseModel]] = {}
        self._build_schema_registry()
        self.logger.info(f"[{self.name}] Initialized and built schema registry with {len(self.schema_registry)} models.")

    def _build_schema_registry(self):
        """
        Scans the 'kernel.core' package to dynamically find all Pydantic models
        and registers them for validation.
        """
        self.logger.info("Building Pydantic schema registry...")
        package = core
        for _, module_name, _ in pkgutil.walk_packages(package.__path__, package.__name__ + '.'):
            try:
                module = __import__(module_name, fromlist=['*'])
                for attribute_name in dir(module):
                    attribute = getattr(module, attribute_name)
                    if inspect.isclass(attribute) and issubclass(attribute, BaseModel) and attribute is not BaseModel:
                        # Use the class name as the key for the schema
                        self.schema_registry[attribute.__name__] = attribute
                        self.logger.debug(f"Registered schema: {attribute.__name__}")
            except Exception as e:
                self.logger.warning(f"Could not inspect module {module_name} for schemas: {e}")

    def validate_payload(self, schema_name: str, payload: Dict[str, Any]) -> tuple[bool, Optional[str]]:
        """
        Validates a payload dictionary against a registered Pydantic schema.
        """
        schema = self.schema_registry.get(schema_name)
        if not schema:
            return False, f"Schema '{schema_name}' not found in registry."
        
        try:
            schema(**payload)
            return True, None
        except ValidationError as e:
            return False, str(e)

    async def invoke(self, mandate: Dict[str, Any]) -> Dict[str, Any]:
        """
        Handles validation requests. The primary interaction is via the bus hook,
        but this allows for direct validation if needed.
        """
        operation = mandate.get("operation")
        if operation == "validate_payload":
            schema_name = mandate.get("schema_name")
            payload = mandate.get("payload")
            if not schema_name or payload is None:
                return {"status": "ERROR", "message": "Missing 'schema_name' or 'payload'."}
            
            is_valid, error_message = self.validate_payload(schema_name, payload)
            if is_valid:
                return {"status": "SUCCESS", "message": "Payload is valid."}
            else:
                return {"status": "ERROR", "message": f"Payload validation failed: {error_message}"}
        else:
            return {"status": "ERROR", "message": f"Unsupported operation: {operation}"}