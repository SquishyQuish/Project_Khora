# khora_rsi_c_working/kernel/agents/self_reflection_agent.py
import json
from typing import Any, Dict

from .base_agent import BaseAgent


class SelfReflectionAgent(BaseAgent):
    """
    The Self-Reflection Agent is Khora's introspective consciousness.
    Its purpose is to analyze task outcomes, identify root causes of failure,
    and generate clear, actionable hypotheses for improvement.
    It now incorporates PDSV state for prioritization of actions.
    """

    def __init__(self, name: str, bus: Any, gene_id: str):
        super().__init__(name, bus, gene_id)
        self.logger.info(f"[{self.name}] Initialized.")

    async def invoke(self, mandate: Dict[str, Any]) -> Dict[str, Any]:
        """
        Analyzes a task outcome and generates a hypothesis for improvement.
        """
        self.logger.info(f"[{self.name}] INVOKE PAYLOAD RECEIVED for self-reflection.")

        if not self.system_prompt:
            return {
                "status": "ERROR",
                "message": f"{self.name} has not been properly initialized with a SystemPrompt.",
            }

        task_description = mandate.get("task_description", "An unspecified task.")
        outcome_summary = mandate.get("outcome_summary", "Outcome unknown.")
        log_file_path = mandate.get("log_file_path")  # Path to a log file in workshop
        context = mandate.get("context", "")  # Additional context for reflection
        response_type_override = mandate.get(
            "response_type_override"
        )  # Allows Orchestrator to force JSON output
        current_pdsv_state = mandate.get(
            "current_pdsv_state", {}
        )  # PDSV snapshot for prioritization

        full_context = f"--- TASK DESCRIPTION ---\n{task_description}\n\n--- OUTCOME SUMMARY ---\n{outcome_summary}\n\n"

        if log_file_path:
            self.logger.info(
                f"[{self.name}] Reading relevant log file: {log_file_path}"
            )
            try:
                read_response = await self.bus.send_request_and_wait(
                    sender=self.name,
                    recipient="ExecutionAgent",
                    message_type="READ_FILE_REQUEST",
                    payload_data={"file_path": log_file_path},
                )
                if read_response.get("status") == "SUCCESS":
                    full_context += f"--- RELEVANT LOG CONTENT ({log_file_path}) ---\n{read_response.get('content')}\n\n"
                else:
                    self.logger.warning(
                        f"[{self.name}] Could not read log file '{log_file_path}': {read_response.get('message')}"
                    )
                    full_context += f"--- LOG FILE READ ERROR ({log_file_path}) ---\nCould not read log file: {read_response.get('message')}\n\n"
            except Exception as e:
                self.logger.error(
                    f"[{self.name}] Exception reading log file '{log_file_path}': {e}",
                    exc_info=True,
                )
                full_context += f"--- LOG FILE READ EXCEPTION ({log_file_path}) ---\nException reading log file: {e}\n\n"

        if context:
            full_context += f"--- ADDITIONAL CONTEXT ---\n{context}\n\n"

        # --- NEW: Query SystemHealthMonitor for a holistic view ---
        try:
            health_response = await self.bus.send_request_and_wait(
                sender=self.name,
                recipient="SystemHealthMonitor",
                message_type="INVOKE_REQUEST",
                payload_data={"operation": "get_health_dashboard"},
                timeout=15
            )
            if health_response.get("status") == "SUCCESS":
                full_context += f"--- SYSTEM HEALTH DASHBOARD ---\n{json.dumps(health_response.get('dashboard'), indent=2)}\n\n"
            else:
                 full_context += f"--- SYSTEM HEALTH DASHBOARD ---\n[Error retrieving health data: {health_response.get('message')}]\n\n"
        except Exception as e:
            self.logger.warning(f"[{self.name}] Could not retrieve system health dashboard: {e}")
            full_context += f"--- SYSTEM HEALTH DASHBOARD ---\n[Exception while retrieving health data: {e}]\n\n"


        if current_pdsv_state:
            full_context += f"--- CURRENT PDSV STATE (FOR PRIORITIZATION) ---\n{json.dumps(current_pdsv_state, indent=2)}\n\n"

            # Check for 'Apotheosis Self-Defining Purpose' feat for agenda revision
            is_apotheosis_unlocked = False
            try:
                feat_response = await self.bus.send_request_and_wait(
                    sender=self.name,
                    recipient="ArborSystem",
                    message_type="INVOKE_REQUEST",
                    payload_data={
                        "operation": "is_feat_unlocked",
                        "feat_name": "Apotheosis Self-Defining Purpose",
                    },
                    timeout=5,
                )
                if feat_response.get("status") == "SUCCESS" and feat_response.get(
                    "unlocked"
                ):
                    is_apotheosis_unlocked = True
                    self.logger.info(
                        f"[{self.name}] 'Apotheosis Self-Defining Purpose' feat is unlocked."
                    )
                else:
                    self.logger.debug(
                        f"[{self.name}] 'Apotheosis Self-Defining Purpose' feat is NOT unlocked."
                    )
            except Exception as e:
                self.logger.warning(
                    f"[{self.name}] Failed to check 'Apotheosis Self-Defining Purpose' feat status: {e}"
                )

            # Inject feat status into context for LLM
            full_context += "--- COGNITIVE FEAT STATUS ---\n"
            full_context += f"Apotheosis Self-Defining Purpose Unlocked: {is_apotheosis_unlocked}\n\n"

        final_prompt = await self._construct_v3_prompt(
            task_description=self.system_prompt.reasoning_protocol,  # Reasoning protocol contains specific task for SelfReflectionAgent
            context=full_context,
        )

        self.logger.info(f"[{self.name}] Invoking LLM for self-reflection...")
        try:
            model_tier = self.system_prompt.execution_parameters.tier_selection
            response_type = self.system_prompt.execution_parameters.response_type

            # Override response type if specified by the mandate (e.g., from Orchestrator)
            if response_type_override:
                response_type = response_type_override

            raw_response = await self._query_model(
                prompt=final_prompt, response_type=response_type, model_name=model_tier
            )

            if not raw_response:
                raise ValueError(
                    "Model service returned no content for self-reflection."
                )

            # If JSON output is expected, ensure it's a dict
            if response_type == "json":
                if not isinstance(raw_response, dict):
                    self.logger.error(
                        f"[{self.name}] LLM did not return a dictionary for JSON response_type. Raw response: {raw_response}"
                    )
                    # Attempt to parse if it's a string, otherwise raise error
                    if isinstance(raw_response, str):
                        try:
                            raw_response = json.loads(raw_response)
                        except json.JSONDecodeError:
                            raise ValueError(
                                "LLM response was not a valid JSON dictionary."
                            )
                    else:
                        raise ValueError(
                            "LLM response was not a valid JSON dictionary."
                        )

                # Validate the structure of the JSON response
                if "action" not in raw_response or "content" not in raw_response:
                    raise ValueError(
                        f"JSON response missing 'action' or 'content' keys: {raw_response}"
                    )

                self.logger.info(
                    f"[{self.name}] Self-reflection complete. Proposed action: {raw_response.get('action')}"
                )
                return {"status": "SUCCESS", "hypothesis": raw_response}
            else:
                self.logger.info(
                    f"[{self.name}] Self-reflection complete. Hypothesis generated (text)."
                )
                return {"status": "SUCCESS", "hypothesis": raw_response}

        except Exception as e:
            error_msg = f"[{self.name}] LLM generation for self-reflection failed: {e}"
            self.logger.error(error_msg, exc_info=True)
            return {"status": "ERROR", "message": error_msg}
