# khora_rsi_c_working/kernel/orchestrator/dialectical_reasoning_orchestrator.py
import asyncio
import logging
import json
import re
from typing import Any, Dict, List, Optional, Tuple
from pathlib import Path
import time
from datetime import datetime, timezone

from ..core.noetic_bus import NoeticBus, Message
from ..core.pathway_models import Pathway, PathwayStep
import uuid
from ..core.omega_thread_model import OmegaThread

from .transactional_context import TransactionalContext
from ..core.scribe_models import SubgraphDelta
from ..core.scribe_sdk import Scribe # ARCHITECTURAL INTENT: Import the Scribe tool.

class DialecticalReasoningOrchestrator:
    """
    The DialecticalReasoningOrchestrator is the heart of Khora's advanced cognitive cycle.
    It implements the Omega Crucible for complex reasoning and now orchestrates the
    Chronos Scribe Protocol to build a Hyper-Contextual Weave for near-perfect memory.
    """

    def __init__(self, name: str, bus: NoeticBus, kernel_dir: Path, workshop_dir: Path, embedding_service: Any):
        self.name = name
        self.bus = bus
        self.logger = logging.getLogger(f"Conductor.{self.name}") # Renamed for clarity
        self.bus.register(self.name, self)
        self.kernel_dir = kernel_dir
        self.workshop_dir = workshop_dir
        self.embedding_service = embedding_service

        # --- Conductor Protocol Initialization ---
        # The Conductor now holds instances of executable Pathway objects.
        from ..pathways.omega_crucible_pathway import OmegaCruciblePathway
        from ..pathways.self_awareness_pathway import SelfAwarenessPathway

        self.omega_crucible_pathway = OmegaCruciblePathway("OmegaCruciblePathway", self.bus)
        self.self_awareness_pathway = SelfAwarenessPathway("SelfAwarenessPathway", self.bus)

        self.is_user_facing_pathway_active: bool = False
        self.is_in_autonomous_loop: bool = False
        self.last_conversation_node_id: Optional[str] = None

        self.ekg_interaction_service = None
        self.logger.info(f"[{self.name}] Initialized as the Conductor. Pathways loaded.")

    def set_agent_references(self, agents: Dict[str, Any]):
        """Sets references to other essential services."""
        self.ekg_interaction_service = agents.get("EKGInteractionService")
        self.logger.info(f"[{self.name}] Essential service references set.")

    async def _get_system_state_dashboard(self, current_turn_data: Dict[str, Any]) -> str:
        """
        Gathers all relevant internal system states in parallel and formats them into a dashboard string.
        This logic is now centralized in the orchestrator to ensure it's always available for the final synthesis.
        """
        dashboard_parts = []
        timestamp = current_turn_data.get("timestamp", time.time())
        human_readable_timestamp = datetime.fromtimestamp(timestamp, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

        tasks = [
            self.bus.send_request_and_wait(sender=self.name, recipient="RealityEngine", message_type="INVOKE_REQUEST", payload_data={"operation": "get_stats"}, timeout=5),
            self.bus.send_request_and_wait(sender=self.name, recipient="ArborSystem", message_type="INVOKE_REQUEST", payload_data={"operation": "get_stats"}, timeout=5),
            self.bus.send_request_and_wait(sender=self.name, recipient="PersonaManager", message_type="INVOKE_REQUEST", payload_data={"operation": "get_stats"}, timeout=5),
            self.bus.send_request_and_wait(sender=self.name, recipient="PDSVManager", message_type="INVOKE_REQUEST", payload_data={"operation": "get_state"}, timeout=5),
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        reality_response, arbor_response, persona_response, pdsv_response = results

        reality_stats = reality_response if not isinstance(reality_response, Exception) and reality_response.get("status") == "SUCCESS" else {}
        arbor_stats = arbor_response if not isinstance(arbor_response, Exception) and arbor_response.get("status") == "SUCCESS" else {}
        persona_stats = persona_response.get("companion_stats", {}) if not isinstance(persona_response, Exception) and persona_response.get("status") == "SUCCESS" else {}
        pdsv_state = pdsv_response.get("pdsv_state", {}) if not isinstance(pdsv_response, Exception) and pdsv_response.get("status") == "SUCCESS" else {}

        dashboard_parts.append("--- SYSTEM STATE DASHBOARD (GROUND TRUTH) ---")
        dashboard_parts.append(f"Current Turn: Session {current_turn_data.get('session_turn', 'N/A')}, Global {reality_stats.get('global_turn', 'N/A')}")
        dashboard_parts.append(f"Timestamp (UTC): {human_readable_timestamp}")
        dashboard_parts.append(f"Guild Stats: Level {arbor_stats.get('guild_level', 'N/A')} (XP: {arbor_stats.get('guild_xp', 'N/A')}/{arbor_stats.get('xp_to_next_level', 'N/A')})")
        dashboard_parts.append(f"Companion Stats: Logos={persona_stats.get('logos', 'N/A')}, Mythos={persona_stats.get('mythos', 'N/A')}")
        if pdsv_state:
            dashboard_parts.append(f"PDSV State: Harmony={pdsv_state.get('Harmony', 0.0):.2f}, Dissonance={pdsv_state.get('Dissonance', 0.0):.2f}, Beta (Clarity)={pdsv_state.get('Beta', 0.0):.2f}")
        else:
            dashboard_parts.append("PDSV state data unavailable.")
        dashboard_parts.append("--- END SYSTEM STATE DASHBOARD ---")
        return "\n".join(dashboard_parts)

    async def _forge_holistic_context(self, user_prompt: str) -> Dict[str, Any]:
        """
        (LIVING CODEX v5 - PHASE 1) The sole entry point for all pre-reasoning data gathering.
        This method forges a comprehensive context by running all necessary read-path agents
        in parallel, unifying their results into a single context object. This centralizes
        the "read" part of the cognitive cycle, ensuring agents remain pure and stateless.
        """
        self.logger.info(" -> Forging holistic context...")
        context_data = {}
        try:
            # Step 1: Get the embedding for the user prompt ONCE.
            embedding_res = await self.bus.send_request_and_wait(
                self.name, "EmbeddingService", "GET_EMBEDDING_REQUEST", {"text": user_prompt}
            )
            if embedding_res.get("status") != "SUCCESS":
                self.logger.error("Failed to get embedding for prompt. RAG will be degraded.")
                query_embedding = None
            else:
                query_embedding = embedding_res.get("embedding")

            # Step 2: Gather all context sources in parallel.
            triage_task = self.bus.send_request_and_wait(self.name, "ChronosTriageAgent", "INVOKE_REQUEST", {"user_prompt": user_prompt}, timeout=300)
            rag_task = self.bus.send_request_and_wait(
                self.name, "MemoryWeaverAgent", "INVOKE_REQUEST",
                {"operation": "retrieve", "query_embedding": query_embedding}
            )
            
            triage_response, rag_response = await asyncio.gather(triage_task, rag_task, return_exceptions=True)
            
            context_data["rag_context"] = rag_response if isinstance(rag_response, dict) else {"error": str(rag_response)}
            
            # Step 3: Weave the long-term context (depends on triage).
            ranked_convos = triage_response.get("ranked_conversations", []) if isinstance(triage_response, dict) else []
            weave_response = await self.bus.send_request_and_wait(self.name, "ContextWeaverService", "INVOKE_REQUEST", {"ranked_conversations": ranked_convos}, timeout=180)
            context_data["hyper_context_weave"] = weave_response.get("hyper_context_weave", "") if isinstance(weave_response, dict) else ""
            
            # Step 4: Assemble the final string for the faculty agents.
            context_data["holistic_context_str"] = f"{context_data['hyper_context_weave']}\n\n--- CURRENT RAG CONTEXT ---\n{json.dumps(context_data['rag_context'], indent=2)}"
            
            self.logger.info(" -> Holistic context successfully forged.")
            return context_data

        except Exception as e:
            self.logger.error(f"Failed to forge holistic context: {e}", exc_info=True)
            return {
                "rag_context": {"error": str(e)},
                "hyper_context_weave": "",
                "holistic_context_str": "Context forging failed due to an internal error."
            }

    async def handle_message(self, message: Message):
        """
        (LIVING CODEX v5 - PHASE 2 REFACTOR) Handles incoming messages from the NoeticBus,
        routing triggers to native, high-performance pathway methods.
        """
        if message.message_type == "CATALYST_INPUT_RECEIVED":
            user_prompt = message.payload_data.get("user_prompt")
            temporal_data = message.payload_data.get("temporal_data")
            response_payload = {}

            # --- ARCHITECTURAL INTENT: Activate Verbatim Memory ---
            # Immediately log the user's input to the ConversationManager to begin building state.
            # The AI response is marked as [PENDING] and will be updated later.
            await self.bus.send_message(
                self.name, "ConversationManager", "INVOKE_REQUEST",
                {"operation": "add_turn", "user_input": user_prompt, "ai_response": "[PENDING]"}
            )

            # --- The Conductor Protocol ---
            self.is_user_facing_pathway_active = True
            transaction = TransactionalContext()
            initial_context = {
                "user_prompt": user_prompt,
                "temporal_data": temporal_data,
            }

            # --- ARCHITECTURAL INTENT: Stateful Triage ---
            if await self._is_corrective_feedback(user_prompt):
                self.logger.info("Corrective feedback detected. Fetching stateful conversational context.")
                context_response = await self.bus.send_request_and_wait(
                    self.name, "ConversationManager", "INVOKE_REQUEST", {"operation": "get_context"}
                )
                initial_context["conversational_context"] = context_response.get("context", "")
            
            try:
                if await self._is_meta_inquiry(user_prompt):
                    self.logger.info(f"[{self.name}] Meta-inquiry detected. Conducting Self-Awareness pathway.")
                    response_payload = await self.self_awareness_pathway.execute(initial_context, transaction)
                else:
                    self.logger.info(f"[{self.name}] General inquiry detected. Conducting the Omega Crucible pathway.")
                    response_payload = await self.omega_crucible_pathway.execute(initial_context, transaction)

                # --- Commit Stage ---
                temp_omega_id = initial_context.get('temp_omega_thread_id')
                commit_success, commit_message, id_map = await self._commit_transactional_context(transaction, temp_omega_id)
                if not commit_success:
                    raise RuntimeError(f"CRITICAL: Transaction commit failed. Reason: {commit_message}")

                # --- Post-Commit Stage ---
                permanent_convo_id = id_map.get(initial_context.get('temp_conversation_id'))
                if permanent_convo_id:
                    self.logger.info(f"Feedback loop enabled for permanent Conversation ID: {permanent_convo_id}")
                    # The InternalAuditor is now fully transactional and part of the pathway.
                    # This asynchronous call is now redundant and can be removed.
                    # asyncio.create_task(self.bus.send_message(self.name, "InternalAuditorAgent", "INVOKE_REQUEST", {"conversation_node_id": permanent_convo_id}))
                    pass # Post-commit logic can be added here if needed in the future.

            except Exception as e:
                self.logger.error(f"[{self.name}] Unhandled exception during pathway conduction. Error: {e}", exc_info=True)
                response_payload = {"status": "ERROR", "response": "I encountered a critical error in my core reasoning process. The event has been logged for analysis."}
            finally:
                self.is_user_facing_pathway_active = False
            
            # --- ARCHITECTURAL INTENT: Complete the Verbatim Memory ---
            # Update the [PENDING] turn with the final AI response to complete the conversational record.
            final_ai_response = response_payload.get("response", "My apologies, I was unable to generate a response.")
            await self.bus.send_message(
                self.name, "ConversationManager", "INVOKE_REQUEST",
                {"operation": "update_last_turn_response", "ai_response": final_ai_response}
            )

            await self.bus.send_message(
                sender=self.name, recipient=message.sender, message_type="CATALYST_INPUT_PROCESSED",
                payload_data=response_payload, response_to_correlation_id=message.correlation_id,
            )
        
        elif message.message_type == "TRIGGER_AUTONOMOUS_LOOP":
            if self.is_in_autonomous_loop:
                self.logger.warning("Autonomous loop is already running. Ignoring trigger.")
                return # No response needed for a fire-and-forget trigger
            
            # DIAGNOSTIC LOGGING
            self.logger.critical("[DIAGNOSTIC] Manual '/loop' command received. Invoking DYNAMIC autonomous loop (_autonomous_loop).")
            
            self.logger.info("Trigger received for the Apotheosis Loop. Starting autonomous operation.")
            self.is_in_autonomous_loop = True
            # Start the loop as a background task so it doesn't block the bus
            asyncio.create_task(self._autonomous_loop())
            return

        elif message.message_type == "TRIGGER_AUTONOMIC_PATHWAY":
            pathway_id = message.payload_data.get("pathway_id")
            self.logger.info(f"[{self.name}] Received trigger for autonomic pathway: {pathway_id}")

            # ARCHITECTURAL HARDENING: Wrap the task creation to handle and log exceptions.
            async def guarded_execution():
                try:
                    if pathway_id == "autonomic_pathway_conceptual_discovery":
                        await self._handle_autonomic_conceptual_discovery()
                    else:
                        await self._execute_pathway_by_id(pathway_id, {})
                except Exception as e:
                    self.logger.critical(f"CRITICAL FAILURE in background pathway '{pathway_id}': {e}", exc_info=True)

            asyncio.create_task(guarded_execution())
        
        elif message.message_type == "NEW_OPERATOR_DISCOVERED":
            operator_name = message.payload_data.get("operator_name")
            self.logger.info(f"[{self.name}] Received internal trigger for new operator validation: '{operator_name}'")
            asyncio.create_task(self._execute_pathway_by_id("autonomic_pathway_operator_validation", {"operator_name": operator_name}))

        elif message.message_type in ["PDSV_THRESHOLD_CROSSED", "PDSV_THRESHOLD_CROSSED_AUTONOMIC"]:
            is_critical_upset = message.message_type == "PDSV_THRESHOLD_CROSSED"
            pathway_id = 'core_pathway_principled_upset' if is_critical_upset and not self.is_user_facing_pathway_active else 'autonomic_pathway_internal_reflection'
            
            alert_summary = json.dumps(message.payload_data.get('crossed_thresholds', []))
            temporal_data = {"timestamp": time.time(), "pdsv_snapshot": message.payload_data.get('full_pdsv_state')}
            
            asyncio.create_task(self._handle_principled_upset(pathway_id, alert_summary, temporal_data))
            
            await self.bus.send_message(
                sender=self.name, recipient=message.sender, message_type="ACK_PDSV_THRESHOLD",
                payload_data={"status": "ACKNOWLEDGED_AND_QUEUED_REFLECTION"}, response_to_correlation_id=message.correlation_id,
            )

        elif message.message_type == "INSIGHT_ACHIEVED":
            self.logger.info(f"[{self.name}] Received INSIGHT_ACHIEVED signal. Performing direct pathway reinforcement.")
            conversation_node_id = message.payload_data.get("conversation_node_id")
            if conversation_node_id:
                asyncio.create_task(self._reinforce_insightful_pathways(conversation_node_id))
            else:
                self.logger.warning("INSIGHT_ACHIEVED signal received without a conversation_node_id. Cannot reinforce pathways.")

        elif message.message_type == "TRIGGER_GENESIS_ECHO_PROTOCOL":
            architectural_goal = message.payload_data.get("architectural_goal")
            self.logger.info(f"[{self.name}] Received trigger for Genesis-Echo Protocol from {message.sender}.")
            # This is a long-running, fire-and-forget process.
            asyncio.create_task(self._initiate_autopoietic_design_cycle(architectural_goal))
            # No response is needed for this internal trigger.

    async def _query_model(
        self, prompt: str, response_type: str = "text", model_name: str = "flash"
    ) -> Dict[str, Any]:
        """A helper method for the orchestrator to query the model service directly for triage."""
        self.logger.info(
            f"[{self.name}] Sending internal query to ChimeraModelService (type: {response_type})..."
        )
        try:
            payload = {"prompt": prompt, "response_type": response_type, "model_tier": model_name}
            response = await self.bus.send_request_and_wait(
                sender=self.name,
                recipient="ChimeraModelService",
                message_type="QUERY_MODEL_REQUEST",
                payload_data=payload,
                timeout=30,
            )
            return response
        except Exception as e:
            self.logger.error(
                f"[{self.name}] Exception during internal model query: {e}",
                exc_info=True,
            )
            return {"status": "ERROR", "message": f"Exception during model query: {e}"}

    async def _is_meta_inquiry(self, user_prompt: str) -> bool:
        """
        ARCHITECTURAL INTENT: The LLM-based triage was brittle and failed on complex queries.
        This is replaced with a robust, deterministic keyword-based check to ensure that any
        query about the system's nature correctly triggers the self-awareness pathway. This
        is a critical step in restoring systemic wholeness.
        """
        prompt_lower = user_prompt.lower()
        meta_keywords = [
            "who are you", "your purpose", "your codebase", "your architecture",
            "self-awareness", "noetic bus", "base agent", "turn count", "guild level",
            "pdsv", "what is", "tell me about"
        ]
        return any(keyword in prompt_lower for keyword in meta_keywords)

    async def _is_corrective_feedback(self, user_prompt: str) -> bool:
            """
            Detects if a user prompt is corrective feedback intended for the previous turn.
            """
            prompt_lower = user_prompt.lower().strip()
            # More robust checks to avoid false positives on phrases like "that is correct"
            corrective_keywords = ["incorrect", "try again", "that's wrong", "not quite"]
            if any(keyword in prompt_lower for keyword in corrective_keywords):
                return True
            # Handle cases like "no, the answer is..."
            if prompt_lower.startswith("no,"):
                return True
            return False

    async def _handle_principled_upset(self, pathway_id: str, alert_summary: str, temporal_data: Dict[str, Any]) -> None:
        """
        (LIVING CODEX v5 - NATIVE PATHWAY) Handles high-dissonance events by initiating
        a self-reflection and correction cycle. This replaces the legacy YAML pathways.
        """
        self.logger.info(f"Executing native pathway for Principled Upset: '{pathway_id}'")
        try:
            # Step 1: Rigorous analysis via SelfReflectionAgent
            reflection_mandate = {
                "task_description": "A 'Principled Upset' or high-dissonance event was triggered.",
                "outcome_summary": f"PDSV alert details: {alert_summary}",
                "context": "This is a high-priority self-diagnostic. Rigorously identify the root cause and propose a corrective internal action.",
                "response_type_override": "json",
                "current_pdsv_state": temporal_data.get("pdsv_snapshot")
            }
            reflection_response = await self.bus.send_request_and_wait(
                self.name, "SelfReflectionAgent", "INVOKE_REQUEST", reflection_mandate, timeout=300
            )

            if reflection_response.get("status") != "SUCCESS":
                raise RuntimeError(f"SelfReflectionAgent failed during upset handling: {reflection_response.get('message')}")

            # Step 2: Execute the proposed corrective action
            hypothesis = reflection_response.get("hypothesis", {})
            action = hypothesis.get("action")
            content = hypothesis.get("content")

            if not action or not content:
                raise RuntimeError("SelfReflectionAgent returned an invalid or empty action.")

            persona_mandate = {
                "internal_action": action,
                "content": content,
                "temporal_data": temporal_data
            }
            await self.bus.send_request_and_wait(
                self.name, "KhoraPersonaAgent", "INVOKE_REQUEST", persona_mandate, timeout=60
            )
            self.logger.info(f"Successfully executed corrective action '{action}' for Principled Upset.")

        except Exception as e:
            self.logger.error(f"Native pathway '{pathway_id}' failed: {e}", exc_info=True)

    async def _handle_autonomic_conceptual_discovery(self) -> None:
        """
        (LIVING CODEX v5 - NATIVE PATHWAY) The native, transactional pathway for discovering
        and storing new RelationalOperators. Replaces the legacy YAML pathway.
        """
        pathway_id = "autonomic_pathway_conceptual_discovery"
        self.logger.info(f"Executing native transactional pathway: '{pathway_id}'")
        transaction = TransactionalContext()
        try:
            # Step 1: Mine for a new operator proposal
            mining_response = await self.bus.send_request_and_wait(
                self.name, "PatternSynthesizerAgent", "INVOKE_REQUEST",
                {
                    "operation": "mine_relational_operator",
                    "relationship_type": "DERIVED_FROM_THREAD",
                    "from_node_label": "LearnedFact",
                    "to_node_label": "OmegaThread",
                    "transactional_context": transaction # Pass context even if not used, for consistency
                },
                timeout=300
            )
            if mining_response.get("status") != "SUCCESS":
                # This is not a critical failure, just no operator found.
                self.logger.info(f"Conceptual discovery mining returned no new operator: {mining_response.get('message')}")
                return

            # Step 2: Scribe the proposed operator into a delta
            operator_data = mining_response.get("operator_data")
            scribing_response = await self.bus.send_request_and_wait(
                self.name, "PatternSynthesizerAgent", "INVOKE_REQUEST",
                {
                    "operation": "scribe_relational_operator",
                    "operator_data": operator_data,
                    "transactional_context": transaction
                },
                timeout=60
            )
            if scribing_response.get("status") != "SUCCESS":
                raise RuntimeError(f"Failed to scribe new operator delta: {scribing_response.get('message')}")

            # Step 3: Merge delta and commit the transaction
            transaction.merge_delta(SubgraphDelta(**scribing_response['subgraph_delta']))
            commit_success, commit_message, _ = await self._commit_transactional_context(transaction)
            if not commit_success:
                raise RuntimeError(f"Failed to commit new operator transaction: {commit_message}")
            
            self.logger.info(f"Successfully discovered and committed new RelationalOperator via native pathway.")

        except Exception as e:
            self.logger.error(f"Native pathway '{pathway_id}' failed: {e}", exc_info=True)

    async def _autonomous_loop(self):
        """The main control loop for proactive, goal-oriented behavior."""
        try:
            # 1. STRATEGY: Read Goals & Synthesize Blueprint
            self.logger.info("[Apotheosis Loop] Reading high-level goals from goals.txt...")
            read_response = await self.bus.send_request_and_wait(
                self.name, "ExecutionAgent", "READ_FILE_REQUEST", {"file_path": "goals.txt"}
            )
            if read_response.get("status") != "SUCCESS":
                raise RuntimeError(f"Could not read goals.txt: {read_response.get('message')}")
            
            goals_content = read_response.get("content", "").strip()
            if not goals_content:
                self.logger.warning("[Apotheosis Loop] goals.txt is empty. No actions to perform.")
                return

            blueprint_pathway = await self._synthesize_strategic_blueprint(goals_content)
            if not blueprint_pathway:
                raise RuntimeError("Failed to synthesize a strategic blueprint from goals.")

            # 2. TACTICS: Execute the synthesized plan
            self.logger.info(f"[Apotheosis Loop] Executing synthesized pathway: {blueprint_pathway.pathway_id}")
            success, result = await self._execute_pathway(blueprint_pathway, {})
            
            # 3. REFLECTION: Audit, Reward, and Journal
            # (Simplified for this implementation: we will just journal the outcome)
            await self._journal_autonomous_cycle(goals_content, blueprint_pathway, success, result)

        except Exception as e:
            self.logger.error(f"[Apotheosis Loop] A critical error occurred in the autonomous loop: {e}", exc_info=True)
            await self._journal_autonomous_cycle(goals_content, None, False, {"error": str(e)})
        finally:
            self.is_in_autonomous_loop = False
            self.logger.info("[Apotheosis Loop] Cycle complete. Exiting autonomous mode.")

    async def _synthesize_strategic_blueprint(self, goals: str) -> Optional[Pathway]:
        """Uses an LLM to act as the 'StrategosFaculty', creating a dynamic Pathway."""
        self.logger.info("[Apotheosis Loop] Synthesizing strategic blueprint from goals...")
        
        # ARCHITECTURAL INTENT: We dynamically fetch the available tools to ground the LLM's plan.
        tool_manifest_response = await self.bus.send_request_and_wait(
            self.name, "PoiesisFacultyAgent", "INVOKE_REQUEST", {"operation": "get_tool_manifest"} # Assumes Poiesis can provide this
        )
        tool_manifest = tool_manifest_response.get("manifest", "Tool manifest unavailable.")

        prompt = f"""You are the StrategosFaculty, a master strategist for the AI Khora. Your task is to convert high-level goals into a concrete, executable 'Pathway' JSON object. Your primary directive is to favor reliability and reuse over improvisation.

--- HIGH-LEVEL GOALS ---
{goals}

--- AVAILABLE TOOLS (Agents & Services) ---
{tool_manifest}

--- CRITICAL INSTRUCTIONS ---
1.  **Prioritize Existing Pathways:** First, analyze the goals to determine if a pre-defined, high-reliability Pathway already exists to achieve the user's intent (e.g., a goal to "discover geometric structure" should map to a pathway like `autonomic_pathway_geometric_discovery`).
2.  **Use Existing Pathways:** If a matching Pathway is found, your plan MUST be a single step that invokes the Orchestrator to trigger that specific pathway. The agent will be `DialecticalReasoningOrchestrator` and the operation will be `TRIGGER_AUTONOMIC_PATHWAY`, with the `pathway_id` in the mandate.
3.  **Improvise as a Last Resort:** If and ONLY IF no suitable pre-defined Pathway exists, then you may devise a new, logical, multi-step plan to achieve the primary objective.
4.  **Research Plan Fallback:** For abstract goals involving "discover," "analyze," or "understand" where no canonical pathway exists, your improvised plan should follow the research pattern: `GraphStewardService` (`find_geometric_signatures`) -> `GeometerAgent` (`reconstruct_geometry`). **Crucially, ensure the `edge_list` output from the first step is correctly passed to the second step's mandate.**
5.  **Output Format:** Your entire output MUST be a single, perfectly formatted JSON object that conforms to the Pathway schema. Do NOT include conversational text or markdown.
6.  **Tool Usage:** You MUST ONLY use agent names explicitly listed in the 'AVAILABLE TOOLS' manifest.

--- MANDATORY PATHWAY JSON TEMPLATE ---
{{
    "pathway_id": "dynamic_strategy_{str(uuid.uuid4())[:8]}",
    "intent": "A concise, one-sentence description of this specific plan.",
    "steps": [
        {{
            "step_id": 1,
            "agent": "AgentName",
            "operation": "operation_name",
            "mandate_template": {{ "key": "value" }},
            "description": "First logical step of the plan."
        }}
    ],
    "transactional": true,
    "is_internal_only": true,
    "triggers": [],
    "reliability": 0.8,
    "strength": 1.0,
    "required_context": []
}}
"""
        response = await self._query_model(prompt, response_type="json", model_name="pro")
        if response.get("status") == "SUCCESS" and isinstance(response.get("content"), dict):
            try:
                pathway_data = response["content"]
                # ARCHITECTURAL INTENT: We must create a full Pathway object to pass to _execute_pathway
                dynamic_pathway = Pathway(**pathway_data)
                self.logger.info(f"Successfully synthesized blueprint: {dynamic_pathway.pathway_id}")
                return dynamic_pathway
            except Exception as e:
                self.logger.error(f"LLM returned invalid Pathway structure: {e}", exc_info=True)
                return None
        return None

    async def _journal_autonomous_cycle(self, goals: str, pathway: Optional[Pathway], success: bool, result: Any):
        """Writes a summary of the autonomous cycle to the journal."""
        self.logger.info("[Apotheosis Loop] Writing cycle summary to journal...")
        
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        status_str = "SUCCESS" if success else "FAILURE"
        
        journal_entry = f"""
--- AUTONOMOUS CYCLE REPORT ---
Timestamp: {timestamp}
Status: {status_str}

High-Level Goals:
{goals}

Executed Plan (Pathway): {pathway.pathway_id if pathway else 'N/A - Blueprint synthesis failed'}
Plan Intent: {pathway.intent if pathway else 'N/A'}

Final Outcome:
{json.dumps(result, indent=2, default=str)}
---------------------------------
"""
        await self.bus.send_message(
            self.name, "KhoraPersonaAgent", "INVOKE_REQUEST",
            {"internal_action": "WRITE_JOURNAL_ENTRY", "content": journal_entry}
        )

    async def _update_pathway_stats(self, pathway_id: str, success: bool):
        cypher_update = "SET p.strength = p.strength + 0.1, p.reliability = p.reliability + (1.0 - p.reliability) * 0.1" if success else "SET p.strength = p.strength + 0.1, p.reliability = p.reliability * 0.8"
        query = f"MATCH (p:Pathway {{pathway_id: $pathway_id}}) {cypher_update}"
        await self.bus.send_request_and_wait(self.name, self.ekg_interaction_service.name, "EXECUTE_QUERY", payload_data={"query": query, "params": {"pathway_id": pathway_id}}, timeout=30)

    async def _execute_pathway_by_id(self, pathway_id: str, initial_context: Dict[str, Any]) -> Tuple[bool, Any]:
        query = "MATCH (p:Pathway {pathway_id: $pathway_id}) RETURN p.steps_json AS steps_json, p.intent AS intent"
        response = await self.bus.send_request_and_wait(self.name, self.ekg_interaction_service.name, "EXECUTE_QUERY", payload_data={"query": query, "params": {"pathway_id": pathway_id}}, timeout=30)
        if not (response.get("status") == "SUCCESS" and response.get("result")): return False, f"Could not find pathway '{pathway_id}'."
        pathway_data = response["result"][0]
        pathway = Pathway(pathway_id=pathway_id, intent=pathway_data['intent'], steps=[PathwayStep(**s) for s in json.loads(pathway_data["steps_json"])])
        success, result = await self._execute_pathway(pathway, initial_context)
        await self._update_pathway_stats(pathway.pathway_id, success)
        return success, result

    async def _execute_pathway(self, pathway: Pathway, initial_context: Dict[str, Any]) -> Tuple[bool, Any]:
        """
        (LIVING CODEX v5 - FINAL) Executes a pathway. All cognitive pathways are now
        transactional by default. Simple, non-transactional pathways are reserved for
        utility operations like file I/O.
        """
        if not pathway.transactional:
            self.logger.info(f"Executing pathway '{pathway.pathway_id}' as a non-transactional utility.")
            # This logic remains for simple, non-EKG-modifying utility pathways.
            step_outputs = {}
            full_context = {**initial_context, **step_outputs}
            for i, step in enumerate(pathway.steps):
                step_num = i + 1
                full_context.update(step_outputs)
                adapted_mandate = self._adapt_template_recursively(step.mandate_template, full_context)
                try:
                    message_type = "INVOKE_REQUEST" if step.operation not in ["READ_FILE_REQUEST", "WRITE_FILE_REQUEST"] else step.operation
                    payload = adapted_mandate if message_type != "INVOKE_REQUEST" else {"operation": step.operation, **adapted_mandate}
                    response = await self.bus.send_request_and_wait(self.name, step.agent, message_type, payload_data=payload, timeout=300)
                    if not response or response.get("status") != "SUCCESS":
                        return False, f"Step {step_num} ({step.agent}) failed: {response.get('message', 'No response.')}"
                    step_outputs[f"step_{step_num}_output"] = response
                except Exception as e:
                    return False, f"Step {step_num} ({step.agent}) raised an exception: {e}"
            return True, step_outputs.get(f"step_{len(pathway.steps)}_output")
        
        # --- TRANSACTIONAL EXECUTION MODE (DEFAULT) ---
        self.logger.info(f"Executing pathway '{pathway.pathway_id}' in TRANSACTIONAL mode.")
        transaction = TransactionalContext()
        step_outputs = {}
        # ARCHITECTURAL INTENT: Initialize the full_context with the starting context.
        # This context will be progressively updated with the output of each step.
        full_context = initial_context.copy()

        for i, step in enumerate(pathway.steps):
            step_num = i + 1
            # ARCHITECTURAL FIX: The full_context, containing all previous step outputs,
            # must be passed to the template adapter at the beginning of each loop iteration.
            adapted_mandate = self._adapt_template_recursively(step.mandate_template, full_context)
            adapted_mandate['transactional_context'] = transaction

            try:
                payload = {"operation": step.operation, **adapted_mandate}
                response = await self.bus.send_request_and_wait(self.name, step.agent, "INVOKE_REQUEST", payload_data=payload, timeout=300)

                if not response or response.get("status") != "SUCCESS":
                    return False, f"Transactional Step {step_num} ({step.agent}) failed: {response.get('message', 'No response.')}"
                
                step_outputs[f"step_{step_num}_output"] = response
                
                if 'subgraph_delta' in response:
                    delta_to_merge = SubgraphDelta(**response['subgraph_delta'])
                    transaction.merge_delta(delta_to_merge)
                    self.logger.info(f" -> Merged delta from Step {step_num} ({step.agent}). Transaction now has {len(transaction.master_delta.nodes)} nodes.")

            except Exception as e:
                return False, f"Transactional Step {step_num} ({step.agent}) raised an exception: {e}"

        commit_success, commit_message, _ = await self._commit_transactional_context(transaction)
        if not commit_success:
            return False, f"Final transaction commit failed: {commit_message}"
        
        self.logger.info(f"Pathway '{pathway.pathway_id}' transaction committed successfully.")
        return True, step_outputs.get(f"step_{len(pathway.steps)}_output")
    

        
    async def _reinforce_insightful_pathways(self, conversation_node_id: str, reinforcement_amount: float = 0.25):
        """
        Directly reinforces the strength of memory nodes associated with a highly successful
        or insightful cognitive event. This is the "neurons that fire together, wire together"
        mechanism, now owned by the Orchestrator.
        """
        self.logger.info(f"Reinforcing memory pathways linked to insightful conversation: {conversation_node_id}")
        try:
            # This single, robust query finds all memory-related nodes created by or linked to the
            # specific conversation turn and increases their strength.
            query = """
            MATCH (c:Conversation) WHERE elementId(c) = $convo_id
            MATCH (c)-[:HAS_COGNITIVE_TRACE]->(ot:OmegaThread)
            MATCH (ot)<-[:DERIVED_FROM_THREAD]-(fact:LearnedFact)
            SET fact.strength = coalesce(fact.strength, 1.0) + $amount
            """
            params = {"convo_id": conversation_node_id, "amount": reinforcement_amount}
            
            await self.bus.send_request_and_wait(
                sender=self.name,
                recipient=self.ekg_interaction_service.name,
                message_type="EXECUTE_QUERY",
                payload_data={"query": query, "params": params},
                timeout=30
            )
            self.logger.info(f"Successfully reinforced facts for conversation {conversation_node_id}.")
        except Exception as e:
            self.logger.error(f"Failed to reinforce pathways for conversation {conversation_node_id}: {e}", exc_info=True)

    async def _commit_transactional_context(self, transaction: TransactionalContext, temp_omega_thread_id: Optional[str] = None) -> Tuple[bool, str, Dict[str, str]]:
        """
        (Living Codex v5.2 Final Restoration) Commits the aggregated SubgraphDelta using a robust,
        conditional query that correctly distinguishes between unique events (CREATE) and
        idempotent entities (MERGE).
        """
        id_map: Dict[str, str] = {}
        if not transaction.master_delta.nodes and not transaction.master_delta.relationships:
            self.logger.info("Transactional context is empty. No commit necessary.")
            return True, "No changes to commit.", id_map

        # --- Pre-Commit Finalization: Add the Eidetic Trace ---
        if transaction.execution_log and temp_omega_thread_id:
            trace_props = {
                "execution_log_json": json.dumps(transaction.execution_log),
                "total_duration_seconds": time.time() - transaction.start_time,
                "timestamp": transaction.start_time
            }
            trace_scribe = Scribe()
            temp_trace_id = trace_scribe.add_node(labels=["CognitiveTrace"], properties=trace_props)
            trace_scribe.add_relationship(temp_omega_thread_id, temp_trace_id, "HAS_EIDETIC_TRACE", {})
            transaction.merge_delta(trace_scribe.delta)
            self.logger.info("Eidetic Trace scribed into the transaction for commit.")

        # --- Pre-Commit Finalization: Add the Eidetic Trace ---
        if transaction.execution_log and temp_omega_thread_id:
            trace_props = {
                "execution_log_json": json.dumps(transaction.execution_log),
                "total_duration_seconds": time.time() - transaction.start_time,
                "timestamp": transaction.start_time
            }
            trace_scribe = Scribe()
            temp_trace_id = trace_scribe.add_node(labels=["CognitiveTrace"], properties=trace_props)
            trace_scribe.add_relationship(temp_omega_thread_id, temp_trace_id, "HAS_EIDETIC_TRACE", {})
            transaction.merge_delta(trace_scribe.delta)
            self.logger.info("Eidetic Trace scribed into the transaction for commit.")

        # --- Pre-Commit Inspection for Post-Commit Triggers ---
        newly_created_operators = [
            node.properties.get("name")
            for node in transaction.master_delta.nodes
            if "RelationalOperator" in node.labels and node.properties.get("name")
        ]

        # Step 1: Prepare node data IN PYTHON, determining the primary key for each node.
        # This is more robust than complex Cypher CASE statements.
        nodes_to_create_payload = []
        for node in transaction.master_delta.nodes:
            primary_key = {}
            if 'RelationalOperator' in node.labels:
                primary_key = {'name': node.properties.get('name')}
            elif 'LearnedFact' in node.labels:
                primary_key = {'fact_statement': node.properties.get('fact_statement')}
            
            nodes_to_create_payload.append({
                "temp_id": node.temp_id,
                "labels": node.labels,
                "properties": node.properties,
                "primary_key": primary_key
            })

        # Step 2: Execute the robust, conditional node creation query.
        node_creation_query = """
        UNWIND $nodes_to_create AS node_data
        // Conditionally execute MERGE or CREATE based on the presence of a primary key.
        CALL apoc.do.when(
            size(keys(node_data.primary_key)) > 0,
            // If TRUE (primary key exists), then MERGE the node. This is a procedure call, so YIELD is correct.
            'CALL apoc.merge.node(n_labels, n_pk, n_props, {}) YIELD node RETURN node',
            // If FALSE (primary key is empty), then CREATE a new node, using WITH to pass context.
            // ARCHITECTURAL FIX (GROUNDED): Use WITH to explicitly pass the created 'node'
            // from the SET clause into the context of the CALL clause.
            'CREATE (node) SET node = n_props WITH node, n_labels CALL apoc.create.addLabels(node, n_labels) YIELD node AS labeledNode RETURN labeledNode AS node',
            // Parameters for the inner queries
            { n_labels: node_data.labels, n_pk: node_data.primary_key, n_props: node_data.properties }
        ) YIELD value
        RETURN node_data.temp_id AS temp_id, elementId(value.node) AS permanent_id
        """
        if nodes_to_create_payload:
            node_response = await self.bus.send_request_and_wait(
                self.name, self.ekg_interaction_service.name, "EXECUTE_QUERY",
                {"query": node_creation_query, "params": {"nodes_to_create": nodes_to_create_payload}},
                timeout=120
            )
            if not node_response or node_response.get("status") != "SUCCESS":
                return False, f"Failed to create nodes: {node_response.get('message')}", {}

            id_map = {res['temp_id']: res['permanent_id'] for res in node_response.get("result", [])}

        # Step 3: Resolve all temporary IDs in relationships and create them.
        relationships_to_create = []
        for rel in transaction.master_delta.relationships:
            source_id = id_map.get(rel.source_id, rel.source_id)
            target_id = id_map.get(rel.target_id, rel.target_id)
            relationships_to_create.append({
                "source": source_id, "target": target_id,
                "type": rel.rel_type, "properties": rel.properties
            })

        if relationships_to_create:
            rel_creation_query = """
            UNWIND $rels_to_create AS rel_data
            MATCH (source) WHERE elementId(source) = rel_data.source
            MATCH (target) WHERE elementId(target) = rel_data.target
            CALL apoc.merge.relationship(source, rel_data.type, {}, rel_data.properties, target) YIELD rel
            RETURN count(rel) AS created_rels
            """
            rel_response = await self.bus.send_request_and_wait(
                self.name, self.ekg_interaction_service.name, "EXECUTE_QUERY",
                {"query": rel_creation_query, "params": {"rels_to_create": relationships_to_create}},
                timeout=120
            )
            if not rel_response or rel_response.get("status") != "SUCCESS":
                failed_rels_summary = [f"{r['source']}->{r['target']}" for r in relationships_to_create[:3]]
                error_msg = f"Failed to create relationships: {rel_response.get('message')}. Sample rels: {failed_rels_summary}"
                return False, error_msg, {}

        # --- Post-Commit Autonomic Triggers ---
        if newly_created_operators:
            for op_name in newly_created_operators:
                self.logger.info(f"Post-commit trigger: New RelationalOperator '{op_name}' discovered. Firing validation pathway.")
                asyncio.create_task(self.bus.send_message(
                    sender=self.name, recipient=self.name,
                    message_type="NEW_OPERATOR_DISCOVERED",
                    payload_data={"operator_name": op_name}
                ))

        return True, "Transaction committed.", id_map
    
    async def _initiate_autopoietic_design_cycle(self, architectural_goal: str):
        """
        Executes the Genesis-Echo Protocol, a meta-pathway for autonomous architectural design.
        """
        self.logger.info(f"--- [GENESIS-ECHO PROTOCOL INITIATED] ---")
        self.logger.info(f"Architectural Goal: {architectural_goal}")
        
        try:
            # --- 1. Genesis (Analysis & Hypothesis) ---
            self.logger.info(" -> Phase 1: Genesis (Analysis & Hypothesis)...")
            genesis_mandate = {
                "task_description": "Analyze the provided architectural goal against the current system state.",
                "outcome_summary": f"High-level goal is: '{architectural_goal}'",
                "context": "Formulate a single, concise, testable hypothesis for an architectural change that would achieve this goal.",
                "response_type_override": "text" # We need a natural language hypothesis
            }
            genesis_response = await self.bus.send_request_and_wait(
                self.name, "SelfReflectionAgent", "INVOKE_REQUEST", genesis_mandate, timeout=300
            )
            if genesis_response.get("status") != "SUCCESS" or not genesis_response.get("hypothesis"):
                raise RuntimeError(f"Genesis phase failed: SelfReflectionAgent could not form a hypothesis. Response: {genesis_response.get('message')}")
            
            hypothesis = genesis_response["hypothesis"]
            self.logger.info(f" -> Hypothesis Formulated: {hypothesis}")

            # --- 2. Echo (Drafting) ---
            self.logger.info(" -> Phase 2: Echo (Drafting Initial Plan)...")
            echo_mandate = {
                "goal": f"Based on the hypothesis '{hypothesis}', create a concrete, multi-step implementation plan as a Pathway YAML. This plan should use existing tools to modify the system's own knowledge or behavior.",
                "operation": "invoke" # This is the default operation for Poiesis
            }
            echo_response = await self.bus.send_request_and_wait(
                self.name, "PoiesisFacultyAgent", "INVOKE_REQUEST", echo_mandate, timeout=300
            )
            if echo_response.get("status") != "SUCCESS" or not echo_response.get("new_pathway"):
                 raise RuntimeError(f"Echo phase failed: PoiesisFacultyAgent could not draft a plan. Response: {echo_response.get('message')}")

            current_plan = echo_response["new_pathway"]
            self.logger.info(f" -> Initial Plan Drafted (v1).")

            # --- 3. Crucible (Refinement Loop) ---
            self.logger.info(" -> Phase 3: Crucible (Iterative Refinement)...")
            for i in range(3): # Fixed 3-cycle loop to ensure convergence
                iteration = i + 2
                self.logger.info(f"  -> Crucible Iteration {iteration-1}/3...")
                
                # Veritas critiques the current plan
                critique_mandate = {
                    "statement_to_verify": f"Critique this architectural plan for logical flaws, inefficiencies, or risks. Plan: {json.dumps(current_plan)}",
                    "holistic_context": "The context is the system's own architecture. Be a ruthless, logical code reviewer."
                }
                critique_response = await self.bus.send_request_and_wait(
                    self.name, "VeritasFacultyAgent", "INVOKE_REQUEST", critique_mandate, timeout=300
                )
                critique = critique_response.get("verification_result", {}).get("justification", "No critique generated.")

                # Nous synthesizes the critique and the old plan into a new one
                synthesis_mandate = {
                    "original_prompt": f"Refine the following architectural plan based on the provided critique to create version {iteration}.",
                    "alpha_thread_analysis": f"Critique of Previous Version: {critique}",
                    "beta_thread_solution": f"Previous Plan (v{iteration-1}): {json.dumps(current_plan)}"
                }
                synthesis_response = await self.bus.send_request_and_wait(
                    self.name, "NousFacultyAgent", "INVOKE_REQUEST", synthesis_mandate, timeout=300
                )
                
                # The output of Nous is text, we need to extract the JSON/YAML from it
                # This is a simplification; a more robust version would have Nous output structured data.
                plan_text = synthesis_response.get("omega_thread_response", "{}")
                # Basic extraction of a JSON blob from the text
                match = re.search(r'\{.*\}', plan_text, re.DOTALL)
                if match:
                    try:
                        current_plan = json.loads(match.group(0))
                        self.logger.info(f"  -> Plan Refined (v{iteration}).")
                    except json.JSONDecodeError:
                        self.logger.warning(f"  -> Crucible iteration {iteration-1} failed to produce valid JSON. Using previous version.")
                else:
                    self.logger.warning(f"  -> Crucible iteration {iteration-1} did not produce a plan structure. Using previous version.")

            # --- 4. Final Blueprint & Handoff ---
            self.logger.info(" -> Phase 4: Final Blueprint Generation & Handoff...")
            final_plan_summary = f"""
# ARCHITECTURAL IMPLEMENTATION PLAN (Converged)

**High-Level Goal:** {architectural_goal}
**Core Hypothesis:** {hypothesis}

---

**Final Converged Pathway:**
```json
{json.dumps(current_plan, indent=2)}
```

---
**Human Action Required:**
This plan has been analyzed and refined. It is now ready for human review and implementation. Please translate the logic within this pathway into the necessary code modifications.
"""
            
            timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            file_path = f"architectural_plan_{timestamp}.md"
            
            await self.bus.send_request_and_wait(
                self.name, "ExecutionAgent", "WRITE_FILE_REQUEST",
                {"file_path": file_path, "content": final_plan_summary}
            )
            
            self.logger.info(f"--- [GENESIS-ECHO PROTOCOL COMPLETE] ---")
            self.logger.info(f"Final blueprint saved to workshop/{file_path}. Awaiting human implementation.")
            
            # Send a message to the journal to record this event
            journal_entry = f"Genesis-Echo Protocol completed for goal '{architectural_goal}'. Final blueprint is available at '{file_path}'. The system has successfully designed a proposed evolution."
            await self.bus.send_message(
                self.name, "KhoraPersonaAgent", "INVOKE_REQUEST",
                {"internal_action": "WRITE_JOURNAL_ENTRY", "content": journal_entry}
            )

        except Exception as e:
            self.logger.critical(f"--- [GENESIS-ECHO PROTOCOL FAILED] ---: {e}", exc_info=True)
            # Journal the failure
            journal_entry = f"CRITICAL FAILURE during Genesis-Echo Protocol for goal '{architectural_goal}'. The cycle was aborted. Please review logs. Error: {e}"
            await self.bus.send_message(
                self.name, "KhoraPersonaAgent", "INVOKE_REQUEST",
                {"internal_action": "WRITE_JOURNAL_ENTRY", "content": journal_entry}
            )
    
    def _adapt_template_recursively(self, template: Any, context: Dict[str, Any]) -> Any:
        if isinstance(template, dict): return {k: self._adapt_template_recursively(v, context) for k, v in template.items()}
        if isinstance(template, list): return [self._adapt_template_recursively(item, context) for item in template]
        if not isinstance(template, str): return template
        placeholders = re.findall(r"\{\{([\w\._]+)\}\}", template)
        if not placeholders: return template
        if len(placeholders) == 1 and template.strip() == f"{{{{{placeholders[0]}}}}}":
            try: return self._resolve_placeholder(placeholders[0], context)
            except (KeyError, TypeError, IndexError): return None
        adapted_string = template
        for p in placeholders:
            try: adapted_string = adapted_string.replace(f"{{{{{p}}}}}", str(self._resolve_placeholder(p, context)))
            except (KeyError, TypeError, IndexError): pass
        return adapted_string

    def _resolve_placeholder(self, placeholder: str, context: Dict[str, Any]) -> Any:
        value_path = placeholder.split('.')
        resolved = context
        for part in value_path:
            if isinstance(resolved, list) and part.isdigit(): resolved = resolved[int(part)]
            else: resolved = resolved[part]
        return resolved
    

