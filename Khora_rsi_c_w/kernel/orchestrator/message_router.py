# khora_rsi_c_working_current/kernel/orchestrator/message_router.py

import logging
from typing import Any, Callable, Dict, Tuple

from ..core.noetic_bus import Message


class MessageRouter:
    """
    A utility class for routing incoming messages to specific handler methods
    within an agent or service. This centralizes message dispatch logic.
    """

    def __init__(self, owner_name: str):
        self.owner_name = owner_name
        self.handlers: Dict[str, Callable[[Message], Any]] = {}
        self.logger = logging.getLogger(f"Router.{owner_name}")

    def register(self, message_type: str, handler: Callable[[Message], Any]):
        """
        Registers a handler function for a specific message type.
        The handler function should be an async method of the owning agent/service
        and should accept a 'Message' object as its sole argument.
        It should return a tuple: (response_payload: Dict[str, Any], message_type_to_send: str).
        """
        if message_type in self.handlers:
            self.logger.warning(
                f"[{self.owner_name}] Overwriting handler for message type: {message_type}"
            )
        self.handlers[message_type] = handler
        self.logger.debug(
            f"[{self.owner_name}] Registered handler for message type: {message_type}"
        )

    async def route(self, message: Message) -> Tuple[Dict[str, Any], str]:
        """
        Routes the incoming message to the appropriate handler.
        Returns the response payload and the message type to send back.
        """
        handler = self.handlers.get(message.message_type)
        if handler:
            self.logger.debug(
                f"[{self.owner_name}] Routing message type '{message.message_type}' to handler."
            )
            try:
                # Handlers are expected to return (response_payload, message_type_to_send)
                return await handler(message)
            except Exception as e:
                self.logger.error(
                    f"[{self.owner_name}] Error in handler for message type '{message.message_type}': {e}",
                    exc_info=True,
                )
                return {
                    "status": "ERROR",
                    "message": f"Error processing message type '{message.message_type}': {e}",
                }, "ERROR_RESPONSE"  # Generic error response type
        else:
            self.logger.warning(
                f"[{self.owner_name}] No handler registered for message type: {message.message_type}. Sending ACK_UNHANDLED."
            )
            return {
                "status": "ERROR",
                "message": f"Unhandled message type: {message.message_type}",
                "original_message_type": message.message_type,
            }, "ACK_UNHANDLED"
