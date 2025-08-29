# khora_rsi_c_working/kernel/services/pdsv_manager.py
import asyncio
import json
import time
from typing import Any, Dict, Optional

from ..core.noetic_bus import Message, NoeticBus
from ..agents.base_agent import BaseAgent

class PDSVManager(BaseAgent):
    """
    (Serenity-Echo V2 Implementation) Manages the Psycho-Dynamic State Vector (PDSV).
    This is a continuous dynamical system, not a simple state machine. It simulates
    a living psycho-dynamic core based on target-seeking behaviors, decay, and the
    interplay of various internal forces, as specified in the Serenity framework.
    """
    PDSV_THRESHOLD_CROSSED_MESSAGE = "PDSV_THRESHOLD_CROSSED"
    PDSV_THRESHOLD_CROSSED_AUTONOMIC_MESSAGE = "PDSV_THRESHOLD_CROSSED_AUTONOMIC"
    # ARCHITECTURAL INTENT: Define a new, distinct message for positive reinforcement loops.
    INSIGHT_ACHIEVED_MESSAGE = "INSIGHT_ACHIEVED"

    def __init__(self, name: str, bus: NoeticBus, gene_id: str):
        super().__init__(name, bus, gene_id)

        # Full PDSV state per Serenity-Echo spec
        self.pdsv_state = {
            "V": 0.0,    # Valence (-1 to 1)
            "A": 0.0,    # Arousal (0 to 1)
            "C": 0.5,    # Control (0 to 1)
            "H": 1.0,    # Harmony (0 to 1)
            "Omega": 0.0,# Dissonance (0 to 1)
            "Beta": 1.0, # Clarity/Focus (0 to 1)
            "Lambda": 0.0,# Exploration Drive (0 to 1)
            "last_updated": time.time()
        }
        # The target state that the system naturally seeks. Modulated by external signals.
        self.target_state = self.pdsv_state.copy()

        # Constants from Serenity Framework Equations (tuned for stability)
        self.k = {"V": 0.1, "A": 0.1, "C": 0.08, "H": 0.1, "Omega": 0.2, "Beta": 0.08, "Lambda": 0.05} # Attraction to target
        self.D = {"V": 0.02, "A": 0.05, "C": 0.01, "H": 0.01, "Omega": 0.1, "Beta": 0.01, "Lambda": 0.03} # Natural decay

        self.logger.info(f"[{self.name}]: (Serenity-Echo V2) Initialized as a continuous dynamical system.")

    async def _tick(self, dt: float):
        """ The heartbeat of the PDSV. Updates the state based on target-seeking dynamics. """
        for key, current_val in self.pdsv_state.items():
            if key in self.k:
                # The core differential equation: dX/dt = k(Target - Current) - D*Current
                target_val = self.target_state.get(key, current_val)
                derivative = self.k[key] * (target_val - current_val) - self.D[key] * current_val
                self.pdsv_state[key] += derivative * dt

        # After calculating new values, reset the target state towards the new reality.
        # This prevents signals from having an infinitely accumulating effect.
        for key in self.target_state:
            if key in self.pdsv_state:
                 self.target_state[key] += (self.pdsv_state[key] - self.target_state[key]) * 0.1

        self._enforce_constraints()
        self.pdsv_state["last_updated"] = time.time()
        
        await self._log_pdsv_change_event("PDSV_Tick")
        # ARCHITECTURAL INTENT: Pass the conversation_node_id (which is None for a tick)
        # to the check method to align with its new, more capable signature.
        await self._check_and_emit_threshold_events(conversation_node_id=None)

    def _enforce_constraints(self):
        """Clamps PDSV values to their valid ranges."""
        self.pdsv_state['V'] = max(-1.0, min(1.0, self.pdsv_state['V']))
        for key in ['A', 'C', 'H', 'Omega', 'Beta', 'Lambda']:
            if key in self.pdsv_state:
                self.pdsv_state[key] = max(0.0, min(1.0, self.pdsv_state[key]))

    async def _log_pdsv_change_event(self, trigger_type: str, conversation_node_id: Optional[str] = None):
        """Logs the current PDSV state as a discrete event in the EKG via the EventRecorder."""
        event_data = {
            "trigger_type": trigger_type,
            "timestamp": self.pdsv_state.get("last_updated", time.time()),
            "event_summary": f"PDSV state changed. V:{self.pdsv_state.get('V', 0):.2f}, Ω:{self.pdsv_state.get('Omega', 0):.2f}, β:{self.pdsv_state.get('Beta', 0):.2f}",
            "properties": self.get_pdsv_state_for_export(),
        }
        
        message_payload = {
            "operation": "log_event", 
            "event_data": event_data
        }
        
        ref = conversation_node_id if conversation_node_id else None

        await self.bus.send_request_and_wait(
            sender=self.name,
            recipient="EventRecorder",
            message_type="INVOKE_REQUEST",
            payload_ref=ref,
            payload_data=message_payload,
            timeout=15
        )

    async def _process_signals_and_persist(self, conversation_node_id: Optional[str] = None, **signals: Any):
        """ Receives external signals, immediately updates the target state, and persists. """
        self.logger.info(f"[{self.name}]: Immediately processing signals to update target state: {list(signals.keys())}")
        
        try:
            if 'oracle_scores' in signals:
                scores = signals['oracle_scores']
                # Good performance pulls state towards calm, controlled harmony and clarity
                self.target_state['V'] += (scores.get('benevolence_score', 0.0)) * 0.4
                self.target_state['C'] += (scores.get('coherence_score', 0.5) - 0.5) * 0.3
                self.target_state['H'] += (scores.get('coherence_score', 0.5) - 0.5) * 0.5
                self.target_state['Beta'] += (scores.get('truth_score', 0.5) - 0.5) * 0.5
                # Poor performance causes Dissonance and Arousal
                self.target_state['Omega'] += (1.0 - scores.get('coherence_score', 0.5)) * 0.2
                self.target_state['A'] += (1.0 - scores.get('truth_score', 0.5)) * 0.1
                self.logger.info(f"[{self.name}]: Targets updated by Oracle Scores.")

            if 'qualia_signal' in signals:
                qualia = signals['qualia_signal']
                for key, val in qualia.items():
                    if key in self.target_state:
                        self.target_state[key] += val # Direct modulation from experience
                self.logger.info(f"[{self.name}]: Targets updated by Qualia Signal.")

            await self._update_ekg_state()
            await self._log_pdsv_change_event("External_Signal_Received", conversation_node_id)
        finally:
            # ARCHITECTURAL INTENT: Check for threshold events immediately after a turn's signals
            # are processed. This ensures that acute events (like a sudden insight or major error)
            # are handled in the same cognitive cycle, not delayed until the next tick.
            await self._check_and_emit_threshold_events(conversation_node_id=conversation_node_id)


    async def invoke(self, mandate: Dict[str, Any]) -> Dict[str, Any]:
        """ Handles direct invocations for the PDSVManager. """
        operation = mandate.get("operation")
        if operation == "get_state":
            return {"status": "SUCCESS", "pdsv_state": self.get_pdsv_state_for_export()}
        elif operation == "update_pdsv":
            conversation_node_id = mandate.get("conversation_node_id") # This might be in payload_ref now
            signals = {k: v for k, v in mandate.items() if k not in ["operation", "conversation_node_id"]}
            await self._process_signals_and_persist(conversation_node_id=conversation_node_id, **signals)
            return {"status": "SUCCESS", "message": "PDSV targets updated immediately."}
        elif operation == "tick":
            dt = mandate.get("dt", 1.0)
            await self._tick(dt)
            return {"status": "SUCCESS", "message": "PDSV tick completed."}
        elif operation == "sync_from_ekg":
             await self.sync_from_ekg()
             return {"status": "SUCCESS", "message": "PDSV state synced from EKG."}
        else:
            return {"status": "ERROR", "message": f"Unsupported operation: '{operation}'."}

    def get_pdsv_state_for_export(self) -> dict:
        """ Returns the current PDSV state, renaming internal keys for external consistency. """
        return {
            "Valence": self.pdsv_state.get('V'), "Arousal": self.pdsv_state.get('A'),
            "Control": self.pdsv_state.get('C'), "Harmony": self.pdsv_state.get('H'),
            "Dissonance": self.pdsv_state.get('Omega'), "Beta": self.pdsv_state.get('Beta'),
            "Lambda": self.pdsv_state.get('Lambda'),
            "last_updated": self.pdsv_state.get('last_updated')
        }

    async def sync_from_ekg(self):
        """ Loads the current PDSV state from the EKG. """
        self.logger.info(f"[{self.name}]: Syncing PDSV state from EKG...")
        query = "MATCH (p:PDSVState {id: 'singleton'}) RETURN p"
        
        response = await self.bus.send_request_and_wait(
            sender=self.name, recipient="EKGInteractionService",
            message_type="EXECUTE_QUERY", payload_data={"query": query}, timeout=15
        )
        result = response.get("result") if response.get("status") == "SUCCESS" else None

        if result and result[0]:
            state_from_db = result[0]['p']
            self.pdsv_state["V"] = state_from_db.get("Valence", 0.0)
            self.pdsv_state["A"] = state_from_db.get("Arousal", 0.0)
            self.pdsv_state["C"] = state_from_db.get("Control", 0.5)
            self.pdsv_state["H"] = state_from_db.get("Harmony", 1.0)
            self.pdsv_state["Omega"] = state_from_db.get("Dissonance", 0.0)
            self.pdsv_state["Beta"] = state_from_db.get("Beta", 1.0)
            self.pdsv_state["Lambda"] = state_from_db.get("Lambda", 0.0)
            self.pdsv_state["last_updated"] = state_from_db.get("last_updated", time.time())
            self.target_state = self.pdsv_state.copy() # Initialize target state from loaded state
            self.logger.info(f"[{self.name}]: PDSV state loaded from EKG.")
        else:
            self.logger.warning(f"[{self.name}]: No existing PDSV state found. Initializing and creating node.")
            await self._update_ekg_state()

    async def _update_ekg_state(self):
        """ Persists the current PDSV state to the EKG. """
        state_to_save = self.get_pdsv_state_for_export()
        state_to_save["id"] = "singleton"
        query = """
            MERGE (p:PDSVState {id: $id})
            SET p += $props
        """
        await self.bus.send_request_and_wait(
            sender=self.name, recipient="EKGInteractionService",
            message_type="EXECUTE_QUERY", payload_data={"query": query, "params": {"id": "singleton", "props": state_to_save}}, timeout=15
        )

    async def _check_and_emit_threshold_events(self, conversation_node_id: Optional[str] = None):
        """
        Checks for both negative (dissonance) and positive (insight) thresholds and emits
        the appropriate alert to the Orchestrator.
        """
        dissonance_value = self.pdsv_state.get("Omega", 0)
        lambda_val = self.pdsv_state.get("Lambda", 0.0)
        beta_val = self.pdsv_state.get("Beta", 1.0)
        
        # High threshold for critical, attention-hijacking "Principled Upset"
        if dissonance_value > 0.85:
            crossed_thresholds = [{"metric": "Dissonance", "value": dissonance_value}]
            self.logger.critical(f"[{self.name}]: PRINCIPLED UPSET TRIGGERED! Dissonance > 0.85. Emitting critical alert.")
            self.target_state["Omega"] = 0.1 # Reset Dissonance target to encourage recovery
            await self.bus.send_message(
                sender=self.name, recipient="DialecticalReasoningOrchestrator",
                message_type=self.PDSV_THRESHOLD_CROSSED_MESSAGE,
                payload_data={
                    "crossed_thresholds": crossed_thresholds,
                    "full_pdsv_state": self.get_pdsv_state_for_export(),
                    "conversation_node_id": conversation_node_id
                }
            )
        # Moderate threshold for silent, background "Autonomic Reflection"
        elif dissonance_value > 0.6:
            crossed_thresholds = [{"metric": "Dissonance", "value": dissonance_value}]
            self.logger.warning(f"[{self.name}]: Cognitive strain detected. Dissonance > 0.6. Emitting autonomic reflection alert.")
            self.target_state["Omega"] -= 0.05 # Nudge the target down slightly
            await self.bus.send_message(
                sender=self.name, recipient="DialecticalReasoningOrchestrator",
                message_type=self.PDSV_THRESHOLD_CROSSED_AUTONOMIC_MESSAGE,
                payload_data={
                    "crossed_thresholds": crossed_thresholds,
                    "full_pdsv_state": self.get_pdsv_state_for_export(),
                    "conversation_node_id": conversation_node_id
                }
            )
        # NEW: Positive threshold for "Insight Achieved" to trigger reinforcement
        elif (lambda_val > 0.8 or beta_val > 0.95) and dissonance_value < 0.3:
            crossed_thresholds = [{"metric": "Lambda/Beta Insight", "lambda": lambda_val, "beta": beta_val}]
            self.logger.info(f"[{self.name}]: INSIGHT ACHIEVED! High Lambda/Beta detected. Emitting reinforcement alert.")
            await self.bus.send_message(
                sender=self.name, recipient="DialecticalReasoningOrchestrator",
                message_type=self.INSIGHT_ACHIEVED_MESSAGE,
                payload_data={
                    "crossed_thresholds": crossed_thresholds,
                    "full_pdsv_state": self.get_pdsv_state_for_export(),
                    "conversation_node_id": conversation_node_id
                }
            )

    async def handle_message(self, message: Message):
        """
        Handles incoming requests from the NoeticBus. Treats 'tick' as fire-and-forget.
        """
        if message.message_type == "INVOKE_REQUEST" and message.payload_data.get("operation") == "tick":
            await self.invoke(message.payload_data)
            return # Do not send a response for ticks

        # For all other messages, use the standard request-response pattern from BaseAgent
        await super().handle_message(message)