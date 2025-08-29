# khora_rsi_c_working/kernel/agents/nous_faculty_agent.py
from typing import Any, Dict

from .base_agent import BaseAgent


class NousFacultyAgent(BaseAgent):
    """
    The Nous Faculty Agent is the final stage of the Omega Crucible.
    Its sole purpose is to receive the rigorous Alpha-Thread (from Veritas) and the
    creative Beta-Thread (from Poiesis) and forge them into a single, transcendent
    Omega-Thread—a unified, higher-order insight that resolves the paradox between them.
    """

    def __init__(self, name: str, bus: Any, gene_id: str):
        super().__init__(name, bus, gene_id)
        self.logger.info(f"[{self.name}] Initialized as the Synthesist of the Omega Crucible.")

    async def invoke(self, mandate: Dict[str, Any]) -> Dict[str, Any]:
        """
        Synthesizes the Alpha and Beta threads into the Omega-Thread.
        """
        self.logger.info(f"[{self.name}] INVOKE: Entering Synthesis Crucible...")

        if not self.system_prompt:
            return {"status": "ERROR", "message": f"{self.name} has not been properly initialized."}

        original_prompt = mandate.get("original_prompt")
        alpha_thread = mandate.get("alpha_thread_analysis")
        beta_thread = mandate.get("beta_thread_solution")

        if not all([original_prompt, alpha_thread, beta_thread]):
            return {"status": "ERROR", "message": "Missing original_prompt, alpha_thread, or beta_thread in mandate."}

        synthesis_context = f"""--- ORIGINAL PROMPT ---
{original_prompt}

--- ALPHA-THREAD (The Architect's Solution: Logical, Rigorous, Factual) ---
{alpha_thread}

--- BETA-THREAD (The Alchemist's Solution: Creative, Novel, Metaphorical) ---
{beta_thread}
"""
        # The task description is embedded in the agent's Crystalline Gene (System Prompt)
        synthesis_task = "Forge the Omega-Thread by applying the Unity Razor."

        final_prompt = await self._construct_v3_prompt(
            task_description=synthesis_task, context=synthesis_context
        )

        try:
            # This is a critical synthesis step, requiring the most powerful model.
            model_tier = self.system_prompt.execution_parameters.tier_selection
            response_type = self.system_prompt.execution_parameters.response_type

            response_dict = await self._query_model(
                prompt=final_prompt, response_type=response_type, model_name=model_tier
            )

            if response_dict.get("status") != "SUCCESS" or not response_dict.get("content"):
                raise ValueError(f"Omega-Thread synthesis model call failed. Details: {response_dict.get('message')}")

            omega_thread = response_dict.get("content")
            self.logger.info(f"[{self.name}] Synthesis complete. Omega-Thread forged.")
            return {"status": "SUCCESS", "omega_thread_response": omega_thread}

        except Exception as e:
            self.logger.error(f"[{self.name}] Error during Omega-Thread synthesis: {e}", exc_info=True)
            return {"status": "ERROR", "message": str(e)}