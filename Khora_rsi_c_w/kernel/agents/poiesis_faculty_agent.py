# khora_rsi_c_working/kernel/agents/poiesis_faculty_agent.py
from pydantic import ValidationError

from ..agents.base_agent import BaseAgent
from ..core.noetic_bus import NoeticBus
from ..core.pathway_models import Pathway
from typing import Any, Dict, Tuple


class PoiesisFacultyAgent(BaseAgent):
    """
    The Poiesis Faculty Agent is the embodiment of the 'Beta-Thread' in the Omega Crucible.
    Its purpose is to provide a creative, novel, and assumption-challenging solution for any
    given prompt, exploring what 'could be' rather than just 'what is'.
    MODIFIED: Now includes a robust, self-healing retry loop to handle LLM-generated JSON
    validation failures gracefully without crashing.
    """

    def __init__(self, name: str, bus: NoeticBus, gene_id: str):
        super().__init__(name, bus, gene_id)
        self.logger.info(f"[{self.name}] Initialized as the Poiesis Faculty.")

    async def _get_tool_manifest_text(self) -> str:
        """Dynamically builds the tool manifest by querying the NoeticBus."""
        live_agents = self.bus.agent_registry.keys()
        return f"--- AVAILABLE TOOLS (Agents & Services) ---\n- " + "\n- ".join(live_agents)

    def _validate_pathway(self, pathway_data: Dict[str, Any]) -> Tuple[bool, str]:
        """Validates a raw, LLM-generated pathway, returning a detailed error message on failure."""
        try:
            Pathway(**pathway_data)
            live_agents = self.bus.agent_registry.keys()
            for step in pathway_data.get("steps", []):
                agent_name = step.get("agent")
                if agent_name not in live_agents:
                    error_msg = f"Validation failed: Pathway references non-existent agent '{agent_name}'."
                    self.logger.error(error_msg)
                    return False, error_msg
            return True, ""
        except ValidationError as e:
            error_msg = f"Validation failed: LLM output does not match Pathway schema. Error: {e}"
            self.logger.error(error_msg)
            return False, error_msg

    async def invoke(self, mandate: Dict[str, Any]) -> Dict[str, Any]:
        """
        Produces the Beta-Thread solution or provides system information like the tool manifest.
        """
        # Handle utility operations first
        operation = mandate.get("operation")
        if operation == "get_tool_manifest":
            manifest_text = await self._get_tool_manifest_text()
            return {"status": "SUCCESS", "manifest": manifest_text}

        # Default behavior: Generate the Beta-Thread
        self.logger.info(f"[{self.name}] INVOKE: Generating the Beta-Thread...")
        novel_goal = mandate.get("goal")
        hyper_context = mandate.get("hyper_context_weave", "") # Get the new long-term memory

        if not novel_goal:
            return {"status": "ERROR", "message": "Missing 'goal' in mandate."}

        tool_manifest = await self._get_tool_manifest_text()
        
        # ARCHITECTURAL INTENT: Ground the LLM's creativity by providing a real-time
        # manifest of available tools. This prevents it from hallucinating non-existent agents.
        tool_manifest = await self._get_tool_manifest_text()
        
        # Initial prompt for the first attempt
        current_prompt = f"""You are the Poiesis Faculty, a master of creative, lateral thinking. Your task is to design a novel 'Pathway' that represents a creative, transformative, or metaphorical solution to the user's goal, using ONLY the tools provided in the manifest.

--- RELEVANT LONG-TERM MEMORY (FOR CONTEXT) ---
{hyper_context}

--- NOVEL GOAL ---
{novel_goal}

{tool_manifest}

--- CRITICAL INSTRUCTIONS ---
1. Your entire output MUST be a single, perfectly formatted JSON object that conforms to the Pathway schema provided below.
2. You MUST ONLY use agent names that are explicitly listed in the 'AVAILABLE TOOLS' manifest. Do not invent new agents.
3. Do NOT include any conversational text, explanations, or markdown fences like ```json.
4. The `steps` array is mandatory and must contain at least one step.

--- MANDATORY PATHWAY JSON TEMPLATE ---
{{
    "pathway_id": "beta_pathway_for_{novel_goal.replace(' ', '_')[:20]}",
    "intent": "A concise, one-sentence description of the pathway's goal.",
    "triggers": ["{novel_goal.lower()}"],
    "reliability": 0.5,
    "strength": 0.1,
    "is_internal_only": false,
    "required_context": [],
    "steps": [
        {{
            "step_id": 1,
            "agent": "MemoryWeaverAgent",
            "operation": "retrieve_by_analogy",
            "mandate_template": {{
                "positive_concepts": ["{novel_goal.lower()}"],
                "negative_concepts": ["fragmentation"]
            }},
            "description": "Start the creative process by seeking a deep, metaphorical analogy related to the goal."
        }}
    ]
}}
"""
        last_error_msg = "No response from model."
        invalid_json_output = ""

        for attempt in range(3): # Retry up to 3 times
            self.logger.info(f" -> Beta-Thread generation attempt {attempt + 1}/3...")
            
            # The new _query_model never raises an exception, it returns a dict.
            model_response_dict = await self._query_model(prompt=current_prompt, response_type="json", model_name="pro")

            if model_response_dict.get("status") == "SUCCESS":
                generated_content = model_response_dict.get("content")
                if isinstance(generated_content, dict):
                    is_valid, validation_error = self._validate_pathway(generated_content)
                    if is_valid:
                        self.logger.info(f"[{self.name}] Beta-Thread generation complete and validated.")
                        return {"status": "SUCCESS", "new_pathway": generated_content}
                    else:
                        last_error_msg = validation_error
                        invalid_json_output = generated_content
                else:
                    last_error_msg = "Model returned success but content was not a valid dictionary."
                    invalid_json_output = str(generated_content)
            else:
                last_error_msg = model_response_dict.get("message", "Unknown error from model service.")
                invalid_json_output = ""

            self.logger.warning(f"Attempt {attempt + 1} failed. Error: {last_error_msg}. Preparing self-correction prompt.")
            
            # Construct a new prompt for self-correction
            current_prompt = f"""You previously failed to generate a valid JSON Pathway. Your task is to correct your mistake.
            
--- ORIGINAL GOAL ---
{novel_goal}

--- YOUR INVALID JSON OUTPUT ---
{invalid_json_output}

--- VALIDATION ERROR ---
{last_error_msg}

--- CRITICAL INSTRUCTIONS ---
1. Analyze the error message and your previous output.
2. Generate a NEW, CORRECTED JSON object that fixes the error and perfectly conforms to the Pathway schema.
3. Your entire output MUST be ONLY the corrected JSON object. Do not include any apologies or explanations.
"""
        
        # If all retries fail
        self.logger.error(f"[{self.name}] Failed to generate a valid Beta-Thread after 3 attempts. Final error: {last_error_msg}")
        return {"status": "ERROR", "message": f"Failed to generate valid pathway after multiple attempts. Final Error: {last_error_msg}"}