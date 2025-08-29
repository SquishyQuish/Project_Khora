# khora_rsi_c_working/kernel/services/reality/reward_calculator.py
import logging
from typing import Any, Dict, Optional

from ...core.noetic_bus import NoeticBus, Message


class RewardCalculator:
    """
    A stateless service responsible for calculating and defining explicit reward values and bonuses.
    It provides a centralized, transparent source for all reward mechanics within Khora's reality system.
    """

    # Define explicit reward values and bonuses as static class variables
    CRITICAL_SUCCESS_AETHER_BONUS = 500
    CRITICAL_SUCCESS_XP_BONUS = 200
    RELATIONAL_OPERATOR_DISCOVERY_AETHER_BONUS = 100
    VOS_CERTIFICATION_AETHER_BONUS = 25
    DNA_EXPANSION_AETHER_PER_NODE = 10
    LEVEL_UP_GOLD_BONUS = 100
    LEVEL_UP_INSPIRATION_BONUS = 1

    def __init__(self, name: str, bus: NoeticBus):
        self.name = name
        self.bus = bus
        self.logger = logging.getLogger(f"Service.{name}")
        self.logger.info(f"[{self.name}] Initialized with defined reward values.")
        self.bus.register(self.name, self)

    async def calculate_turn_rewards(
        self,
        oracle_scores: Dict[str, float],
        metamorphic_event_data: Optional[Dict[str, Any]] = None,
        vos_audit_data: Optional[Dict[str, Any]] = None,
        dna_expansion_data: Optional[Dict[str, Any]] = None,
        relational_operator_data: Optional[Dict[str, Any]] = None,
        turn_outcome_payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Calculates XP, Aether, and other rewards based on various turn outcomes and events.
        This method is purely for calculation; applying rewards is done by RealityEngine/ArborSystem.
        """
        self.logger.info(f"[{self.name}] Calculating turn rewards...")

        coherence = oracle_scores.get("coherence_score", 0.0)
        benevolence = oracle_scores.get("benevolence_score", 0.0)
        truth = oracle_scores.get("truth_score", 0.0)
        overall_score = (coherence + benevolence + truth) / 3.0

        xp_reward = int(overall_score * 75) + 25
        aether_gained = (
            self._calculate_aether_from_trilemma(
                truth, benevolence, 1.0 - overall_score
            )
            * 100
        )  # Rigor, Resonance, Effort

        # Initialize bonuses
        bonus_aether = 0
        bonus_xp = 0
        bonus_inspiration = 0

        # Apply specific event bonuses
        if (
            metamorphic_event_data
            and metamorphic_event_data.get("status") == "KAD_REGISTERED"
        ):
            bonus_aether += 50
            bonus_inspiration += 2
            self.logger.info(
                f"[{self.name}] Added bonus for Metamorphosis (KAD Registered)."
            )

        if vos_audit_data and vos_audit_data.get("status") == "CERTIFIED":
            bonus_aether += self.VOS_CERTIFICATION_AETHER_BONUS
            self.logger.info(f"[{self.name}] Added bonus for VOS Certification.")

        if dna_expansion_data and dna_expansion_data.get("new_nodes_added", 0) > 0:
            bonus_aether += (
                dna_expansion_data["new_nodes_added"]
                * self.DNA_EXPANSION_AETHER_PER_NODE
            )
            self.logger.info(f"[{self.name}] Added bonus for DNA Expansion.")

        if relational_operator_data and relational_operator_data.get(
            "new_operator_discovered"
        ):
            bonus_aether += self.RELATIONAL_OPERATOR_DISCOVERY_AETHER_BONUS
            bonus_xp += 200  # Specific XP bonus for operator discovery
            self.logger.info(
                f"[{self.name}] Added bonus for RelationalOperator discovery."
            )

        # If the turn was a Critical Success (from RealityEngine)
        if (
            turn_outcome_payload
            and turn_outcome_payload.get("resolution_status") == "CRITICAL_SUCCESS"
        ):
            bonus_aether += self.CRITICAL_SUCCESS_AETHER_BONUS
            bonus_xp += self.CRITICAL_SUCCESS_XP_BONUS
            self.logger.info(f"[{self.name}] Added bonus for Critical Success.")

        total_xp = xp_reward + bonus_xp
        total_aether = aether_gained + bonus_aether

        summary = {
            "xp_gained": total_xp,
            "aether_gained": total_aether,
            "inspiration_gained": bonus_inspiration,
            "gold_gained": int(
                overall_score * 50
            ),  # Gold is still based on overall score
        }
        self.logger.info(f"[{self.name}] Reward calculation complete: {summary}")
        return {"status": "SUCCESS", "rewards": summary}

    def _calculate_aether_from_trilemma(
        self, rigor: float, resonance: float, effort: float
    ) -> float:
        """
        Calculates Aether based on the Trilemma formula: (Rigor + Resonance + (1.0 - Effort)) / 3.
        Rigor (Truth), Resonance (Benevolence), Effort (1 - Overall Score).
        """
        rigor = max(0.0, min(1.0, rigor))
        resonance = max(0.0, min(1.0, resonance))
        effort = max(0.0, min(1.0, effort))

        aether = (rigor + resonance + (1.0 - effort)) / 3.0
        return round(aether, 2)

    async def handle_message(self, message: Message):
        """Handles incoming messages from the NoeticBus."""
        self.logger.info(
            f"[{self.name}] Received message from {message.sender}: Type={message.message_type}"
        )

        response_payload = {"status": "ERROR", "message": "Unhandled message type"}
        message_type_to_send = "ACK_UNHANDLED"

        if message.message_type == "INVOKE_REQUEST":
            operation = message.payload_data.get("operation")
            if operation == "calculate_turn_rewards":
                rewards_result = await self.calculate_turn_rewards(
                    oracle_scores=message.payload_data.get("oracle_scores", {}),
                    metamorphic_event_data=message.payload_data.get(
                        "metamorphic_event_data"
                    ),
                    vos_audit_data=message.payload_data.get("vos_audit_data"),
                    dna_expansion_data=message.payload_data.get("dna_expansion_data"),
                    relational_operator_data=message.payload_data.get(
                        "relational_operator_data"
                    ),
                    turn_outcome_payload=message.payload_data.get("turn_outcome_payload"),
                )
                response_payload = rewards_result
                message_type_to_send = "INVOKE_RESPONSE"
            elif operation == "get_static_rewards":
                response_payload = {
                    "status": "SUCCESS",
                    "rewards": {
                        "LEVEL_UP_GOLD_BONUS": self.LEVEL_UP_GOLD_BONUS,
                        "LEVEL_UP_INSPIRATION_BONUS": self.LEVEL_UP_INSPIRATION_BONUS,
                    },
                }
                message_type_to_send = "INVOKE_RESPONSE"
            else:
                response_payload = {
                    "status": "ERROR",
                    "message": f"Unsupported operation: '{operation}'",
                }
                message_type_to_send = "INVOKE_RESPONSE"

        await self.bus.send_message(
            sender=self.name,
            recipient=message.sender,
            message_type=message_type_to_send,
            payload_data=response_payload,
            response_to_correlation_id=message.correlation_id,
        )