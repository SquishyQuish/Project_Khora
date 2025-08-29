# khora_rsi_c_working/kernel/agents/veritas_faculty_agent.py
import time
import asyncio
from typing import Any, Dict

from .base_agent import BaseAgent


class VeritasFacultyAgent(BaseAgent):
    """
    The Veritas Faculty Agent is the embodiment of the 'Alpha-Thread' in the Omega Crucible.
    Its purpose is to provide a rigorous, logical, and fact-based analysis for any given prompt,
    grounding the AI's reasoning in verifiable evidence.
    """

    def __init__(self, name: str, bus: Any, gene_id: str):
        super().__init__(name, bus, gene_id)
        self.logger.info(f"[{self.name}] Initialized as the Veritas Faculty.")

    async def invoke(self, mandate: Dict[str, Any]) -> Dict[str, Any]:
        """
        (LIVING CODEX v5 REFACTOR) Produces the Alpha-Thread analysis. This agent is now a
        PURE ANALYST. It receives a pre-forged 'holistic_context' from the orchestrator
        and focuses solely on its core mission: rigorous, evidence-based analysis of that context.
        All data-gathering responsibilities have been centralized in the Orchestrator.
        """
        self.logger.info(f"[{self.name}] INVOKE: Generating the Alpha-Thread from pre-forged context...")

        if not self.system_prompt:
            return {"status": "ERROR", "message": f"{self.name} has not been properly initialized."}

        statement_to_analyze = mandate.get("statement_to_verify")
        holistic_context = mandate.get("holistic_context", "No context was provided.")
        if not statement_to_analyze:
            return {"status": "ERROR", "message": "Missing 'statement_to_verify' in mandate."}

        # The full context is now provided directly by the orchestrator.
        analysis_context = f"""--- CURRENT STATEMENT TO ANALYZE ---\n{statement_to_analyze}\n\n--- HOLISTIC EVIDENCE (EKG & Web) ---\n{holistic_context}"""

        # --- Synthesize Alpha-Thread (Two-Step LLM Call) ---
        self.logger.info(" -> Synthesizing Alpha-Thread...")
        structured_data = {}
        justification_text = "Justification could not be generated due to an internal error."

        try:
            # --- First Call: Get Structured Data (High Reliability) ---
            structured_task_desc = "Analyze the evidence. Your output MUST be a JSON object with ONLY 'verification_status' (e.g., TRUE, FALSE, UNCERTAIN, LOGIC_PUZZLE) and 'confidence_score' (0.0-1.0). Do NOT include the justification."
            structured_prompt = await self._construct_v3_prompt(task_description=structured_task_desc, context=analysis_context)
            structured_response_dict = await self._query_model(prompt=structured_prompt, response_type="json", model_name="flash")
            
            if (structured_response_dict.get("status") == "SUCCESS" and 
                isinstance(structured_response_dict.get("content"), dict) and
                "verification_status" in structured_response_dict.get("content")):
                
                structured_data = structured_response_dict["content"]
            else:
                self.logger.warning(f"Failed to get structured data, using fallback. Response: {structured_response_dict}")
                structured_data = {"verification_status": "UNCERTAIN", "confidence_score": 0.5}

            # --- Second Call: Get Justification Text (High Detail) ---
            justification_task_desc = f"Based on the evidence and your conclusion that the statement is '{structured_data.get('verification_status', 'UNCERTAIN')}', provide a detailed, step-by-step justification for your reasoning. This is the Alpha-Thread. Output ONLY the text of the justification."
            justification_prompt = await self._construct_v3_prompt(task_description=justification_task_desc, context=analysis_context)
            response_dict = await self._query_model(prompt=justification_prompt, response_type="text", model_name="pro")
            if response_dict.get("status") == "SUCCESS" and response_dict.get("content"):
                justification_text = response_dict["content"]

            # --- Combine Results in Code ---
            final_verification_result = {
                "verification_status": structured_data.get("verification_status"),
                "confidence_score": structured_data.get("confidence_score"),
                "justification": justification_text
            }
            
            self.logger.info(f"[{self.name}] Alpha-Thread generation complete.")
            return {"status": "SUCCESS", "verification_result": final_verification_result}

        except Exception as e:
            self.logger.error(f"[{self.name}] Failed to generate Alpha-Thread: {e}", exc_info=True)
            return {"status": "ERROR", "message": str(e)}