# khora_rsi_c_working/kernel/agents/fact_extractor_agent.py
from typing import Any, Dict

from .base_agent import BaseAgent


class FactExtractorAgent(BaseAgent):
    """
    A specialized agent that extracts atomic, standalone facts from a given text.
    It now operates using its persistent, embodied SystemPrompt.
    """

    def __init__(self, name: str, bus: Any, gene_id: str):
        super().__init__(name, bus, gene_id)
        # The main application loop must call async_setup() after initialization.

    async def invoke(self, mandate: Dict[str, Any]) -> Dict[str, Any]:
        """
        Takes a block of text and returns a list of extracted facts in a JSON object.
        ARCHITECTURAL INTENT (Self-Healing): Implements a robust retry loop. If the LLM
        returns malformed JSON, the agent constructs a corrective prompt, including the
        error and the invalid output, to give the LLM a chance to self-correct. This
        hardens the memory pipeline against common LLM formatting failures.
        """
        self.logger.info(f"[{self.name}] INVOKE PAYLOAD RECEIVED for fact extraction.")

        if not self.system_prompt:
            return {"status": "ERROR", "message": f"{self.name} has not been properly initialized with a SystemPrompt."}

        text_to_process = mandate.get("text")
        if not text_to_process:
            return {"status": "ERROR", "message": "Missing 'text' in mandate for FactExtractorAgent."}

        initial_task_description = (
            "From the provided text, extract all distinct, atomic, and verifiable facts. "
            "A fact is a piece of information that is objectively true and can stand alone. "
            "Exclude opinions, questions, conversational filler, or subjective statements. "
            "If no such facts are present, return an empty list. "
            "Your output MUST be a JSON object with a single key 'facts', whose value is a list of strings."
        )
        current_prompt = await self._construct_v3_prompt(task_description=initial_task_description, context=text_to_process)
        
        for attempt in range(3):
            self.logger.info(f" -> Fact extraction attempt {attempt + 1}/3...")
            try:
                model_tier = self.system_prompt.execution_parameters.tier_selection
                response_type = self.system_prompt.execution_parameters.response_type
                response_dict = await self._query_model(prompt=current_prompt, response_type=response_type, model_name=model_tier)

                if response_dict.get("status") == "SUCCESS":
                    json_content = response_dict.get("content")
                    if isinstance(json_content, dict) and isinstance(json_content.get("facts"), list):
                        extracted_facts = json_content.get("facts", [])
                        self.logger.info(f"[{self.name}] Successfully extracted {len(extracted_facts)} facts on attempt {attempt + 1}.")
                        return {"status": "SUCCESS", "facts": extracted_facts}
                
                # If we reach here, the response was not valid. Prepare for retry.
                error_message = f"Model returned invalid data. Status: {response_dict.get('status')}, Content: {response_dict.get('content')}"
                self.logger.warning(f"[{self.name}] Attempt {attempt + 1} failed: {error_message}")
                
                # Construct a corrective prompt for the next attempt
                correction_task = f"""You previously failed to generate a valid JSON object for fact extraction.
--- ORIGINAL TEXT ---
{text_to_process}
--- YOUR INVALID OUTPUT ---
{json_content}
--- ERROR ---
The output was not a valid JSON object with a 'facts' key containing a list of strings.
--- CORRECTIVE INSTRUCTION ---
Please correct your output. Your entire response MUST be ONLY the valid JSON object as requested in the original task.
"""
                current_prompt = await self._construct_v3_prompt(task_description=correction_task, context="")

            except Exception as e:
                self.logger.error(f"[{self.name}] An exception occurred during fact extraction attempt {attempt + 1}: {e}", exc_info=True)

        # If all retries fail, fall back to graceful failure.
        self.logger.error(f"[{self.name}] Failed to extract facts after 3 attempts. Returning empty list to ensure pathway continues.")
        return {"status": "SUCCESS", "facts": []}
