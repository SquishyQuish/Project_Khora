# khora_rsi_c_working/kernel/agents/chronos_triage_agent.py
import asyncio
import logging
from typing import Any, Dict, List

from .base_agent import BaseAgent
from ..core.noetic_bus import NoeticBus

class ChronosTriageAgent(BaseAgent):
    """
    The Chronos Triage Agent is the "LLM Scorer" for the Hyper-Contextual Weave.
    Its purpose is to perform a massively parallel, brute-force relevance scoring
    of Khora's entire conversational history against a new user prompt.
    IT IS A PURE READ-PATH AGENT AND DOES NOT WRITE TO THE EKG.
    """
    TOKEN_CHUNK_SIZE = 2000  # How large each chunk sent for scoring should be.

    def __init__(self, name: str, bus: NoeticBus, gene_id: str):
        super().__init__(name, bus, gene_id)
        self.logger.info(f"[{self.name}] Initialized as the Massively Parallel Scorer.")

    def _chunk_text(self, text: str) -> List[str]:
        """Splits a long text into chunks of a specified token size."""
        # Simple heuristic: 1 token ~= 4 chars
        char_limit = self.TOKEN_CHUNK_SIZE * 4
        return [text[i:i+char_limit] for i in range(0, len(text), char_limit)]

    async def _score_chunk(self, user_prompt: str, chunk: str) -> int:
        """Sends a single chunk to a cheap LLM for scoring."""
        scoring_prompt = f"""On a scale of 0 to 100, how relevant is the following text to the user's query? Respond with only a single integer number.

--- USER QUERY ---
{user_prompt}

--- TEXT TO SCORE ---
{chunk}

--- RELEVANCE SCORE (0-100) ---
"""
        try:
            # Use the cheapest, fastest model for this high-volume task
            response_dict = await self._query_model(prompt=scoring_prompt, response_type="text", model_name="flash")
            if response_dict.get("status") == "SUCCESS":
                score_text = response_dict.get("content", "0").strip()
                # Find the first number in the response for robustness
                import re
                match = re.search(r'\d+', score_text)
                if match:
                    return int(match.group(0))
            return 0
        except Exception:
            return 0 # Fail silently on scoring errors to not disrupt the whole process

    async def invoke(self, mandate: Dict[str, Any]) -> Dict[str, Any]:
        """
        (V6.1 PURE TOOL REFACTOR) This agent is now a pure, stateless scorer.
        It receives conversation data, scores it, and returns a ranked list.
        It no longer performs any EKG queries or writes.
        """
        user_prompt = mandate.get("user_prompt")
        all_conversations = mandate.get("conversation_data") # Expects [{'id': ..., 'user': ..., 'ai': ...}]

        if not user_prompt:
            return {"status": "ERROR", "message": "Missing 'user_prompt' for scoring."}
        if not all_conversations or not isinstance(all_conversations, list):
            self.logger.warning("No conversation data provided to score.")
            return {"status": "SUCCESS", "ranked_conversations": []}

        self.logger.info(f"[{self.name}] Beginning massively parallel scoring of {len(all_conversations)} conversations against prompt: '{user_prompt[:50]}...'")

        # 1. Chunking and Task Creation
        scoring_tasks = []
        conversation_chunks = {} # Map convo_id to its list of chunks
        for convo in all_conversations:
            convo_id = convo['id']
            full_text = f"User: {convo['user']}\nAI: {convo['ai']}"
            chunks = self._chunk_text(full_text)
            conversation_chunks[convo_id] = chunks
            for chunk in chunks:
                scoring_tasks.append(self._score_chunk(user_prompt, chunk))

        if not scoring_tasks:
            self.logger.info("No text chunks to score.")
            return {"status": "SUCCESS", "ranked_conversations": []}

        # 2. Massively Parallel Scoring
        all_scores = await asyncio.gather(*scoring_tasks)
        
        # 3. Relevance Aggregation
        conversation_scores = {} # Map convo_id to its peak score
        current_task_index = 0
        for convo_id, chunks in conversation_chunks.items():
            num_chunks = len(chunks)
            chunk_scores = all_scores[current_task_index : current_task_index + num_chunks]
            peak_score = max(chunk_scores) if chunk_scores else 0
            conversation_scores[convo_id] = peak_score
            current_task_index += num_chunks
        
        # 4. Rank conversations by their peak score
        ranked_list = sorted(conversation_scores.items(), key=lambda item: item[1], reverse=True)
        
        MINIMUM_RELEVANCE_THRESHOLD = 10
        final_ranked_list = [
            {"conversation_id": convo_id, "relevance_score": score}
            for convo_id, score in ranked_list if score >= MINIMUM_RELEVANCE_THRESHOLD
        ]

        self.logger.info(f"Scoring and ranking complete. Found {len(final_ranked_list)} relevant past conversations.")
        # 5. Return ONLY the data. No Scribe, no delta.
        return {
            "status": "SUCCESS",
            "ranked_conversations": final_ranked_list
        }