# khora_rsi_c_working/kernel/agents/diagnostic_agent.py

import json
from typing import Any, Dict

from .base_agent import BaseAgent


class DiagnosticAgent(BaseAgent):
    """
    The Diagnostic Agent is responsible for analyzing system logs and operational
    outcomes to identify root causes of failures or suboptimal performance.
    It provides actionable insights for self-improvement hypotheses.
    """

    def __init__(self, name: str, bus: Any, gene_id: str):
        super().__init__(name, bus, gene_id)
        self.logger.info(f"[{self.name}] Initialized.")

    async def invoke(self, mandate: Dict[str, Any]) -> Dict[str, Any]:
        """
        Analyzes provided logs and context to determine the root cause of an issue.
        """
        self.logger.info(
            f"[{self.name}] INVOKE PAYLOAD RECEIVED for diagnosis: {mandate}"
        )

        if not self.system_prompt:
            return {
                "status": "ERROR",
                "message": f"{self.name} has not been properly initialized with a SystemPrompt.",
            }

        problem_description = mandate.get(
            "problem_description", "An unspecified issue occurred."
        )
        relevant_log_paths = mandate.get("relevant_logs", [])
        context_data = mandate.get("context_data", {})

        analysis_context_parts = [
            f"Problem Description: {problem_description}",
            f"Additional Context: {json.dumps(context_data, indent=2)}",
        ]

        # Read log files using ExecutionAgent
        log_contents = {}
        for log_path in relevant_log_paths:
            try:
                read_response = await self.bus.send_request_and_wait(
                    sender=self.name,
                    recipient="ExecutionAgent",
                    message_type="READ_FILE_REQUEST",
                    payload_data={"file_path": log_path},
                )
                if read_response.get("status") == "SUCCESS":
                    log_contents[log_path] = read_response.get("content")
                else:
                    # MODIFIED: Capture error_type from ExecutionAgent for higher fidelity
                    error_type_from_ea = read_response.get(
                        "error_type", "UNKNOWN_EA_ERROR"
                    )
                    log_contents[log_path] = (
                        f"Error reading log '{log_path}': {read_response.get('message')} (Error Type: {error_type_from_ea})"
                    )
                    self.logger.warning(
                        f"[{self.name}] ExecutionAgent failed to read log '{log_path}': {read_response.get('message')} (Type: {error_type_from_ea})"
                    )
            except Exception as e:
                log_contents[log_path] = (
                    f"Exception while reading log '{log_path}': {e}"
                )
                self.logger.error(
                    f"[{self.name}] Exception reading log '{log_path}': {e}",
                    exc_info=True,
                )

        if log_contents:
            analysis_context_parts.append("\n--- Relevant Logs ---")
            for path, content in log_contents.items():
                analysis_context_parts.append(f"--- Log: {path} ---\n{content}")

        full_analysis_context = "\n".join(analysis_context_parts)

        task_description = (
            "Analyze the provided problem description, context data, and logs to identify the root cause of the issue. "
            "Formulate a clear, concise root cause statement and propose potential solutions or next steps for resolution. "
            "**Crucially, if the context data or logs contain a machine-readable 'error_type' field (e.g., from ExecutionAgent), "
            "this is the absolute ground truth for the failure and MUST be the primary basis of your root cause analysis. "
            "Your 'root_cause' explanation should directly reference and explain this 'error_type' when applicable.** "
            "Your output should be a JSON object with keys: 'root_cause', 'proposed_solutions', 'severity' (e.g., 'critical', 'major', 'minor')."
        )

        final_prompt = await self._construct_v3_prompt(
            task_description=task_description, context=full_analysis_context
        )

        self.logger.info(f"[{self.name}] Invoking LLM for root cause analysis...")
        try:
            model_tier = self.system_prompt.execution_parameters.tier_selection
            response_type = self.system_prompt.execution_parameters.response_type

            model_response_dict = await self._query_model(
                prompt=final_prompt, response_type=response_type, model_name=model_tier
            )

            if model_response_dict.get("status") == "SUCCESS":
                diagnosis_json = model_response_dict.get("content")
                if isinstance(diagnosis_json, dict) and all(
                    k in diagnosis_json
                    for k in ["root_cause", "proposed_solutions", "severity"]
                ):
                    self.logger.info(
                        f"[{self.name}] Diagnosis complete. Root Cause: {diagnosis_json['root_cause'][:100]}..."
                    )
                    return {"status": "SUCCESS", "diagnosis": diagnosis_json}
                else:
                    missing_keys = [
                        k
                        for k in ["root_cause", "proposed_solutions", "severity"]
                        if not isinstance(diagnosis_json, dict) or k not in diagnosis_json
                    ]
                    raise ValueError(
                        f"Model returned incomplete JSON diagnosis. Missing keys: {missing_keys}. Full content: {diagnosis_json}"
                    )
            else:
                err_msg = f"ChimeraModelService failed: {model_response_dict.get('message')}"
                raise ValueError(err_msg)
        except Exception as e:
            self.logger.error(
                f"[{self.name}] Failed to get diagnosis from model: {e}", exc_info=True
            )
            return {"status": "ERROR", "message": str(e)}
