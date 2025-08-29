# khora_rsi_c_working/kernel/services/embedding_service.py
import logging
from typing import Any, Dict, List, Optional
import asyncio

from sentence_transformers import SentenceTransformer

from ..core.noetic_bus import NoeticBus, Message


class EmbeddingService:
    """
    A dedicated, unified service for handling all sentence-transformer embedding models.
    This service loads the model ONCE at startup and provides a centralized, asynchronous
    interface for all other components, resolving architectural fragmentation and improving
    resource efficiency.
    """

    def __init__(self, name: str, bus: NoeticBus):
        self.name = name
        self.bus = bus
        self.logger = logging.getLogger(f"Service.{name}")
        self.embedding_model: Optional[SentenceTransformer] = None
        self.model_name = "all-MiniLM-L6-v2"
        self.bus.register(self.name, self)
        self.logger.info(f"[{self.name}] Initialized. Model '{self.model_name}' will be loaded on async_setup.")

    async def async_setup(self):
        """Asynchronously loads the sentence-transformer model."""
        self.logger.info(f"[{self.name}] Loading embedding model '{self.model_name}'...")
        try:
            # Use run_in_executor for the blocking model loading call
            loop = asyncio.get_running_loop()
            self.embedding_model = await loop.run_in_executor(
                None, SentenceTransformer, self.model_name
            )
            self.logger.info(f"[{self.name}] SentenceTransformer model '{self.model_name}' loaded successfully.")
        except Exception as e:
            self.logger.critical(
                f"[{self.name}] FATAL: Failed to load SentenceTransformer model: {e}. Embedding functionality will be UNAVAILABLE.",
                exc_info=True,
            )
            # The service will continue to run but will return errors for embedding requests.

    async def _get_embedding(self, text: str) -> Optional[List[float]]:
        """Encodes a single string into an embedding vector."""
        if not self.embedding_model:
            return None
        try:
            loop = asyncio.get_running_loop()
            # Use run_in_executor for the blocking encode call
            vector = await loop.run_in_executor(
                None, self.embedding_model.encode, text
            )
            return vector.tolist()
        except Exception as e:
            self.logger.error(f"[{self.name}] Error during single text encoding: {e}", exc_info=True)
            return None

    async def _get_embeddings_for_batch(self, texts: List[str]) -> Dict[str, List[float]]:
        """Encodes a batch of strings into a map of text-to-embedding vectors."""
        if not self.embedding_model:
            return {}
        try:
            self.logger.info(f"[{self.name}] Encoding a batch of {len(texts)} texts.")
            loop = asyncio.get_running_loop()
            # Use run_in_executor for the blocking encode call
            vectors = await loop.run_in_executor(
                None, self.embedding_model.encode, texts
            )
            return {text: vector.tolist() for text, vector in zip(texts, vectors)}
        except Exception as e:
            self.logger.error(f"[{self.name}] Error during batch encoding: {e}", exc_info=True)
            return {}

    async def handle_message(self, message: Message):
        """Handles embedding requests from other components."""
        response_payload = {"status": "ERROR", "message": "Unhandled request"}
        message_type_to_send = "ACK_UNHANDLED"

        if message.message_type == "GET_EMBEDDING_REQUEST":
            text = message.payload_data.get("text")
            if not text or not isinstance(text, str):
                response_payload = {"status": "ERROR", "message": "Invalid or missing 'text' in payload."}
            else:
                embedding = await self._get_embedding(text)
                if embedding:
                    response_payload = {"status": "SUCCESS", "embedding": embedding}
                else:
                    response_payload = {"status": "ERROR", "message": "Failed to generate embedding."}
            message_type_to_send = "GET_EMBEDDING_RESPONSE"

        elif message.message_type == "GET_BATCH_EMBEDDING_REQUEST":
            texts = message.payload_data.get("texts")
            if not texts or not isinstance(texts, list):
                response_payload = {"status": "ERROR", "message": "Invalid or missing 'texts' list in payload."}
            else:
                embeddings = await self._get_embeddings_for_batch(texts)
                response_payload = {"status": "SUCCESS", "embeddings": embeddings}
            message_type_to_send = "GET_BATCH_EMBEDDING_RESPONSE"

        await self.bus.send_message(
            sender=self.name,
            recipient=message.sender,
            message_type=message_type_to_send,
            payload_data=response_payload,
            response_to_correlation_id=message.correlation_id,
        )