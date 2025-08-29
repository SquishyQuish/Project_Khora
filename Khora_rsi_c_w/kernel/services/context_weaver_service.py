# khora_rsi_c_working/kernel/services/context_weaver_service.py
import logging
from typing import Any, Dict, List

from ..core.noetic_bus import NoeticBus, Message


class ContextWeaverService:
    """
    The Context Weaver Service is the "Dynamic Assembler" for the Hyper-Contextual Weave.
    It takes a ranked list of relevant conversations and constructs a massive,
    verbatim context block to saturate the AI's context window.
    REFACTORED: Now a pure service, not a BaseAgent subclass.
    """
    # Set a safety threshold below the model's absolute max (e.g., 1M)
    # to leave room for the prompt, RAG results, and short-term memory.
    MAX_CONTEXT_TOKENS = 800000

    def __init__(self, name: str, bus: NoeticBus):
        self.name = name
        self.bus = bus
        self.logger = logging.getLogger(f"Service.{name}")
        self.bus.register(self.name, self)
        self.logger.info(f"[{self.name}] Initialized as the Hyper-Context Assembler.")

    def _estimate_tokens(self, text: str) -> int:
        """A simple, fast heuristic for estimating token count (1 token ~= 4 chars)."""
        return len(text) // 4

    async def invoke(self, mandate: Dict[str, Any]) -> Dict[str, Any]:
        """
        Builds the Hyper-Contextual Weave from a ranked list of conversations.
        """
        ranked_conversations = mandate.get("ranked_conversations")
        if not isinstance(ranked_conversations, list):
            return {"status": "ERROR", "message": "Missing or invalid 'ranked_conversations' list."}

        self.logger.info(f"[{self.name}] Weaving Hyper-Context from {len(ranked_conversations)} ranked conversations.")
        
        hyper_context_parts = ["--- RELEVANT HISTORICAL CONTEXT (CHRONOSTREAM) ---"]
        current_token_count = 0

        for convo_ref in ranked_conversations:
            convo_id = convo_ref.get("conversation_id")
            if not convo_id:
                continue

            # Retrieve the full verbatim text for this conversation
            query = "MATCH (c:Conversation) WHERE elementId(c) = $id RETURN c.user_input AS user, c.ai_response AS ai"
            ekg_response = await self.bus.send_request_and_wait(
                sender=self.name, recipient="EKGInteractionService", message_type="EXECUTE_QUERY",
                payload_data={"query": query, "params": {"id": convo_id}}, timeout=30
            )

            if ekg_response.get("status") == "SUCCESS" and ekg_response.get("result"):
                # ARCHITECTURAL FIX: The EKG query returns a list of records. We must access the first element.
                convo_data = ekg_response["result"][0] 
                verbatim_text = f"\n---\nUser: {convo_data.get('user', '[User input not found]')}\nAI: {convo_data.get('ai', '[AI response not found]')}\n---"
                
                text_token_size = self._estimate_tokens(verbatim_text)
                if current_token_count + text_token_size > self.MAX_CONTEXT_TOKENS:
                    self.logger.warning(f"Token limit reached. Halting context assembly. Final size: ~{current_token_count} tokens.")
                    break
                
                hyper_context_parts.append(verbatim_text)
                current_token_count += text_token_size
        
        final_weave = "\n".join(hyper_context_parts)
        self.logger.info(f"Hyper-Context Weave complete. Final size: ~{current_token_count} tokens.")
        
        return {"status": "SUCCESS", "hyper_context_weave": final_weave}
    
    async def handle_message(self, message: Message):
        """Handles incoming requests from the NoeticBus."""
        response_payload = {}
        message_type_to_send = "INVOKE_RESPONSE"

        if message.message_type == "INVOKE_REQUEST":
            response_payload = await self.invoke(message.payload_data)
        else:
            self.logger.warning(f"[{self.name}] Unhandled message type '{message.message_type}'.")
            response_payload = {
                "status": "ERROR",
                "message": f"Unhandled message type: {message.message_type}",
            }
            message_type_to_send = "ACK_UNHANDLED"

        await self.bus.send_message(
            sender=self.name,
            recipient=message.sender,
            message_type=message_type_to_send,
            payload_data=response_payload,
            response_to_correlation_id=message.correlation_id,
        )