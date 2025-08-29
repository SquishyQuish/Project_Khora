# khora_rsi_c_working/kernel/core/noetic_bus.py
import asyncio
import logging
from typing import Any, Dict, Optional
import uuid

# KASA v1.0: Import the correct, refactored Message model
from .message_models import Message

class NoeticBus:
    """
    (KASA v1.0 Compliant) The central asynchronous messaging system for khora-rsi-c-working.
    It enables decoupled communication between all components and now includes a
    validation hook to the TypeManagementService for enhanced data integrity.
    """

    def __init__(self):
        self.agent_registry: Dict[str, Any] = {}
        self.message_queue: asyncio.Queue[Optional[Message]] = asyncio.Queue()
        self.response_futures: Dict[str, asyncio.Future] = {}
        self.worker_task: Optional[asyncio.Task] = None
        self.logger = logging.getLogger(self.__class__.__name__)
        # KASA v1.0: A direct reference to the TypeManagementService for the validation hook.
        self.type_management_service: Optional[Any] = None

    def register(self, name: str, instance: Any):
        """
        Registers an agent or service instance with the NoeticBus.
        Special handling for the TypeManagementService to establish the validation hook.
        """
        if not hasattr(instance, "handle_message") or not asyncio.iscoroutinefunction(
            instance.handle_message
        ):
            raise ValueError(
                f"Instance '{name}' must have an async 'handle_message' method."
            )

        if name == "TypeManagementService":
            self.type_management_service = instance
            self.logger.info(f"TypeManagementService validation hook established on NoeticBus.")

        self.agent_registry[name] = instance
        self.logger.info(f"Agent/Service '{name}' registered with NoeticBus.")

    async def send_message(
        self,
        sender: str,
        recipient: str,
        message_type: str,
        payload_data: Optional[Dict] = None,
        *,
        payload_ref: Optional[Any] = None,
        correlation_id: Optional[str] = None,
        response_to_correlation_id: Optional[str] = None,
    ):
        """
        Creates a KASA v1.0 compliant Message object and puts it onto the queue.
        """
        message = Message(
            sender=sender,
            recipient=recipient,
            message_type=message_type,
            payload_data=payload_data or {},
            payload_ref=payload_ref,
            correlation_id=correlation_id or str(uuid.uuid4()),
            response_to_correlation_id=response_to_correlation_id,
        )
        await self.message_queue.put(message)

    async def _dispatch_worker(self):
        """
        The heart of the NoeticBus. Processes messages from the queue and dispatches
        them to registered recipients, now with a type validation hook.
        """
        self.logger.info("NoeticBus dispatch worker started (KASA v1.0 Compliant).")
        while True:
            try:
                message = await self.message_queue.get()
                if message is None:
                    break

                # --- KASA v1.0: Type Validation Hook ---
                # Before dispatching, validate the message's payload_data if a schema is defined.
                # This is a critical step for system integrity.
                if self.type_management_service and message.message_type.endswith("_REQUEST"):
                    # Convention: Schema name is derived from the message type.
                    # e.g., 'CREATE_NODE_REQUEST' might have a 'CreateNodeRequestPayload' schema.
                    # For now, we'll keep it simple and look for a schema matching the message type.
                    schema_name_to_check = message.message_type 
                    is_valid, error_msg = self.type_management_service.validate_payload(schema_name_to_check, message.payload_data)
                    if not is_valid:
                        self.logger.error(f"Message validation FAILED for {message.message_type} from {message.sender}. Error: {error_msg}. Discarding message.")
                        # In a more advanced system, we would send an error response.
                        # For now, we drop the message to prevent propagation of corrupt data.
                        continue
                # --- END Validation Hook ---

                if (
                    message.response_to_correlation_id
                    and message.response_to_correlation_id in self.response_futures
                ):
                    future = self.response_futures.pop(
                        message.response_to_correlation_id
                    )
                    if not future.done():
                        # The response payload is the entire payload_data part of the message
                        future.set_result(message.payload_data)
                else:
                    recipient_instance = self.agent_registry.get(message.recipient)
                    if recipient_instance:
                        asyncio.create_task(recipient_instance.handle_message(message))
                    else:
                        self.logger.warning(
                            f"Recipient '{message.recipient}' not found for message from '{message.sender}'. Type: {message.message_type}."
                        )
                self.message_queue.task_done()
            except Exception as e:
                self.logger.critical(
                    f"Critical error in NoeticBus dispatch worker: {e}", exc_info=True
                )

    async def send_request_and_wait(
        self,
        sender: str,
        recipient: str,
        message_type: str,
        payload_data: Optional[Dict] = None,
        *,
        payload_ref: Optional[Any] = None,
        timeout: int = 30,
    ) -> Any:
        """
        Sends a KASA v1.0 compliant request and waits for a response.
        """
        correlation_id = str(uuid.uuid4())
        future = asyncio.Future()
        self.response_futures[correlation_id] = future
        
        try:
            await self.send_message(
                sender=sender,
                recipient=recipient,
                message_type=message_type,
                payload_data=payload_data,
                payload_ref=payload_ref,
                correlation_id=correlation_id,
            )
            return await asyncio.wait_for(future, timeout)
        except asyncio.TimeoutError:
            self.logger.error(
                f"Request {correlation_id} from {sender} to {recipient} timed out after {timeout} seconds."
            )
            raise
        finally:
            if correlation_id in self.response_futures:
                del self.response_futures[correlation_id]
    
    # start() and stop() methods remain the same as the old version
    def start(self):
        if self.worker_task is None or self.worker_task.done():
            self.worker_task = asyncio.create_task(self._dispatch_worker())

    async def stop(self):
        if self.worker_task and not self.worker_task.done():
            await self.message_queue.put(None)
            await self.worker_task
            self.worker_task = None