# khora_rsi_c_working_after/kernel/services/conversation_manager.py

import logging
import time
from typing import Any, Dict, List

from ..core.noetic_bus import Message


class ConversationManager:
    """
    The Verbatim Context Engine.
    Maintains a large, rolling, verbatim short-term conversational context up to a
    significant token limit. It provides a near-perfect recall for the active
    session and gracefully archives older turns to the MemoryForgeAgent for
    permanent consolidation into the EKG.
    """

    _TOKEN_LIMIT = 200000

    def __init__(self, bus: Any):
        self.name = "ConversationManager"
        self.bus = bus
        self.logger = logging.getLogger(self.__class__.__name__)
        self.history: List[Dict[str, str]] = []
        self._token_count: int = 0
        self.bus.register(self.name, self)
        self.logger.info(
            f"ConversationManager (Verbatim Context Engine) initialized with a token limit of {self._TOKEN_LIMIT}."
        )

    def _estimate_tokens(self, text: str) -> int:
        """ A simple, fast heuristic for estimating token count (1 token ~= 4 chars). """
        return len(text) // 4

    async def _add_turn(self, user_input: str, ai_response: str):
        """ Adds a new turn, updates token count, and archives if limit is exceeded. """
        turn_text = f"User: {user_input}\nAI: {ai_response}"
        turn_token_count = self._estimate_tokens(turn_text)

        self.history.append({"user": user_input, "ai": ai_response})
        self._token_count += turn_token_count
        self.logger.info(
            f"Added turn to context. New token count: ~{self._token_count}/{self._TOKEN_LIMIT}"
        )

        if self._token_count > self._TOKEN_LIMIT:
            await self._prune_and_archive_history()

    async def _update_last_turn_response(self, ai_response: str):
        """
        ARCHITECTURAL INTENT (Amnesia Fix): This new method updates the AI's response for the
        most recent turn, which was initially added with a '[PENDING]' placeholder.
        """
        if not self.history:
            self.logger.error("Attempted to update last turn, but history is empty.")
            return

        last_turn = self.history[-1]
        if last_turn["ai"] == "[PENDING]":
            # Remove token count for the placeholder
            old_turn_text = f"User: {last_turn['user']}\nAI: [PENDING]"
            self._token_count -= self._estimate_tokens(old_turn_text)
            
            # Update with the real response
            last_turn["ai"] = ai_response
            
            # Add token count for the final, complete turn
            new_turn_text = f"User: {last_turn['user']}\nAI: {ai_response}"
            self._token_count += self._estimate_tokens(new_turn_text)
            
            self.logger.info("Updated last turn's AI response. Final token count: ~{self._token_count}")
        else:
            self.logger.warning("Attempted to update a turn that was not pending.")

    async def _update_last_turn_response(self, ai_response: str):
        """
        ARCHITECTURAL INTENT (Amnesia Fix): This new method updates the AI's response for the
        most recent turn, which was initially added with a '[PENDING]' placeholder.
        """
        if not self.history:
            self.logger.error("Attempted to update last turn, but history is empty.")
            return

        last_turn = self.history[-1]
        if last_turn["ai"] == "[PENDING]":
            # Remove token count for the placeholder
            old_turn_text = f"User: {last_turn['user']}\nAI: [PENDING]"
            self._token_count -= self._estimate_tokens(old_turn_text)
            
            # Update with the real response
            last_turn["ai"] = ai_response
            
            # Add token count for the final, complete turn
            new_turn_text = f"User: {last_turn['user']}\nAI: {ai_response}"
            self._token_count += self._estimate_tokens(new_turn_text)
            
            self.logger.info("Updated last turn's AI response. Final token count: ~{self._token_count}")
        else:
            self.logger.warning("Attempted to update a turn that was not pending.")


    async def _prune_and_archive_history(self):
        """ Prunes history to get under token limit, sending oldest turns for long-term storage. """
        self.logger.warning("Token limit exceeded. Pruning and archiving oldest turns.")
        turns_to_archive = []
        while self._token_count > self._TOKEN_LIMIT and self.history:
            oldest_turn = self.history.pop(0)
            turns_to_archive.append(oldest_turn)
            turn_text = f"User: {oldest_turn['user']}\nAI: {oldest_turn['ai']}"
            self._token_count -= self._estimate_tokens(turn_text)

        if not turns_to_archive:
            return

        self.logger.info(
            f"Archiving {len(turns_to_archive)} turns. New token count: ~{self._token_count}"
        )
        # In a real implementation, this would dispatch to MemoryConsolidator
        # For now, we just log the action to avoid breaking changes if that agent isn't ready.
        self.logger.info(f"Archival dispatch for {len(turns_to_archive)} turns simulated.")


    def _get_full_context(self) -> str:
        """ Formats the entire current history into a single string for the LLM. """
        if not self.history:
            return "No recent conversation history available."

        context_lines = []
        for turn in self.history:
            context_lines.append(f"User: {turn['user']}")
            context_lines.append(f"AI: {turn['ai']}")

        return "--- VERBATIM CONVERSATION HISTORY (MOST RECENT LAST) ---\n" + "\n".join(context_lines)

    async def handle_message(self, message: Message):
        """ Handles incoming messages from the NoeticBus. """
        response_payload = {}
        message_type_to_send = "INVOKE_RESPONSE"

        operation = message.payload_data.get("operation")
        if operation == "add_turn":
            await self._add_turn(
                message.payload_data.get("user_input", ""), message.payload_data.get("ai_response", "")
            )
            response_payload = {"status": "SUCCESS"}
        elif operation == "update_last_turn_response":
            await self._update_last_turn_response(message.payload_data.get("ai_response", ""))
            response_payload = {"status": "SUCCESS"}
        elif operation == "get_context":
            context = self._get_full_context()
            response_payload = {"status": "SUCCESS", "context": context}
        else:
            response_payload = { "status": "ERROR", "message": f"Unsupported operation: {operation}"}
            message_type_to_send = "ACK_UNHANDLED"

        await self.bus.send_message(
            sender=self.name,
            recipient=message.sender,
            message_type=message_type_to_send,
            payload_data=response_payload,
            response_to_correlation_id=message.correlation_id,
        )