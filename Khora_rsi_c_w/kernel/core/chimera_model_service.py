# refractor/kernel/core/chimera_model_service.py
import json
import logging
import os
import re
from typing import Any, Dict, Optional, List
import asyncio

import openai
from openai import OpenAIError

from .noetic_bus import Message

logger = logging.getLogger(__name__)


def sanitize_and_repair_json(dirty_json_string: str) -> Optional[str]:
    """
    Attempts to repair a potentially truncated or malformed JSON string.
    """
    if not isinstance(dirty_json_string, str):
        return None

    text = dirty_json_string.strip()
    if text.startswith("```json"):
        text = text[7:]
    if text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    text = text.strip()

    if not text:
        return None

    text = re.sub(r'\\([^"\\/bfnrtu])', r'\\\\\1', text)

    in_string = False
    escaped_text = []
    for i, char in enumerate(text):
        if char == '"':
            if i > 0 and text[i-1] == '\\':
                escaped_text.append(char)
                continue
            in_string = not in_string
            escaped_text.append(char)
        elif in_string and char == '\n':
            escaped_text.append('\\n')
        else:
            escaped_text.append(char)
    text = "".join(escaped_text)

    last_brace = text.rfind("}")
    last_bracket = text.rfind("]")
    if last_brace == -1 and last_bracket == -1:
        return text

    last_valid_char_pos = max(last_brace, last_bracket)
    text = text[: last_valid_char_pos + 1]

    open_braces = text.count("{")
    close_braces = text.count("}")
    open_brackets = text.count("[")
    close_brackets = text.count("]")

    text += "}" * (open_braces - close_braces)
    text += "]" * (open_brackets - close_brackets)

    text = re.sub(r",\s*([}\]])", r"\1", text)
    return text


class ChimeraModelService:
    """
    (KASA v1.0 Protocol Compliant)
    A centralized service for handling all LLM API interactions.
    """

    def __init__(self, bus: Any):
        self.name = "ChimeraModelService"
        self.bus = bus
        self.api_key = os.environ.get("OPENROUTER_API_KEY")
        if not self.api_key:
            raise ValueError("FATAL ERROR: OPENROUTER_API_KEY is not set.")

        self.client = openai.AsyncOpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=self.api_key,
        )
        logger.info(f"[{self.name}] OpenRouter client configured successfully.")

        self.lite_model_name = "google/gemini-2.5-flash-lite"
        self.pro_model_name = "google/gemini-2.5-flash"

        self.bus.register(self.name, self)

    async def _query_model(
        self,
        model_name: str,
        prompt: str,
        response_format: Optional[Dict[str, str]] = None,
        retries: int = 3,
        delay: int = 5,
    ) -> Optional[str]:
        """A private, robust method for all OpenRouter API calls with retry logic."""
        logger.info(f"[{self.name}] Querying model: {model_name} (JSON Mode: {'Yes' if response_format else 'No'})")
        
        messages = [{"role": "user", "content": prompt}]

        for attempt in range(retries):
            try:
                response = await self.client.chat.completions.create(
                    model=model_name,
                    messages=messages,
                    response_format=response_format,
                    extra_headers={
                        "HTTP-Referer": "khora-rsi-c-working",
                        "X-Title": "Khora RSI",
                    }
                )
                
                # --- UNIFIED PROTOCOL FIX & HARDENING ---
                # The API returns a list of choices. We must access the first element.
                if not response or not response.choices:
                    logger.warning(f"API call returned no response or empty choices list on attempt {attempt + 1}/{retries}.")
                    continue

                # Correctly access the first choice object from the list.
                first_choice = response.choices[0]
                
                if not first_choice.message:
                    logger.warning(f"First choice object contains no message attribute on attempt {attempt + 1}/{retries}.")
                    continue

                content = first_choice.message.content
                if content is None:
                    logger.warning(f"API call returned null content in message on attempt {attempt + 1}/{retries}.")
                    continue

                return content

            except OpenAIError as e:
                if attempt < retries - 1:
                    logger.warning(
                        f"API call failed on attempt {attempt + 1}/{retries}. Retrying in {delay}s. Error: {e}"
                    )
                    await asyncio.sleep(delay)
                else:
                    logger.error(
                        f"API call failed after {retries} attempts. Final error: {e}"
                    )
                    return None
            except Exception as e:
                logger.error(f"An unexpected error occurred during API call: {e}", exc_info=True)
                return None
        return None

    def _process_json_response(self, response_text: Optional[str], prompt: str) -> Optional[Dict[str, Any]]:
        """
        Hardened JSON processing.
        """
        if not response_text:
            logger.warning(f"Query for prompt '{prompt[:50]}...' returned no text content to parse.")
            return None

        repaired_text = sanitize_and_repair_json(response_text)
        if not repaired_text:
            logger.error(f"JSON Sanitizer failed to process the response text: {response_text}")
            return None

        try:
            return json.loads(repaired_text)
        except json.JSONDecodeError as e:
            if e.msg.startswith("Extra data"):
                logger.warning("Recovering from 'Extra data' JSON error. Will parse the first valid object.")
                try:
                    decoder = json.JSONDecoder()
                    obj, end = decoder.raw_decode(repaired_text)
                    logger.info(f"Successfully recovered JSON object, ignoring trailing characters from index {end}.")
                    return obj
                except json.JSONDecodeError as final_e:
                    logger.error(f"Final recovery attempt with raw_decode failed. Error: {final_e}.")
                    return None
            else:
                logger.error(f"Failed to parse JSON even after repair. Error: {e}.")
                return None

    async def query_json(self, model_name: str, prompt: str, retries: int = 3, delay: int = 5) -> Optional[Dict[str, Any]]:
        """Sends a query expecting a JSON response."""
        logger.info(" -> [JSON QUERY] Executing...")
        response_text = await self._query_model(
            model_name, prompt, response_format={"type": "json_object"}, retries=retries, delay=delay
        )
        return self._process_json_response(response_text, prompt)

    async def query_text(self, model_name: str, prompt: str, retries: int = 3, delay: int = 5) -> Optional[str]:
        """Sends a query expecting a standard text response."""
        logger.info(" -> [TEXT QUERY] Executing...")
        return await self._query_model(model_name, prompt, retries=retries, delay=delay)

    async def handle_message(self, message: Message):
        """Handles requests from other agents via the NoeticBus."""
        logger.info(
            f"[{self.name}] Received message from {message.sender}: Type={message.message_type}"
        )

        prompt = message.payload_data.get("prompt")
        response_type = message.payload_data.get("response_type", "text")
        model_tier = message.payload_data.get("model_tier", "lite")

        model_to_use = self.lite_model_name
        if model_tier == "pro":
            model_to_use = self.pro_model_name

        response_payload: Dict[str, Any] = {}

        try:
            if response_type == "json":
                result = await self.query_json(model_to_use, prompt)
                response_payload = (
                    {"status": "SUCCESS", "content": result}
                    if result is not None
                    else {
                        "status": "ERROR",
                        "message": "Model returned no valid JSON content.",
                    }
                )
            else:  # Default to text
                result = await self.query_text(model_to_use, prompt)
                response_payload = (
                    {"status": "SUCCESS", "content": result}
                    if result is not None
                    else {
                        "status": "ERROR",
                        "message": "Model returned no valid text content.",
                    }
                )
        except Exception as e:
            logger.error(
                f"[{self.name}] Unhandled error in handle_message: {e}", exc_info=True
            )
            response_payload = {
                "status": "ERROR",
                "message": f"An unexpected error occurred: {e}",
            }

        await self.bus.send_message(
            sender=self.name,
            recipient=message.sender,
            message_type="QUERY_MODEL_RESPONSE",
            payload_data=response_payload,
            response_to_correlation_id=message.correlation_id,
        )