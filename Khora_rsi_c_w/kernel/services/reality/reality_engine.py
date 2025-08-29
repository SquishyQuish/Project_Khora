# khora_rsi_c_working/kernel/services/reality/reality_engine.py
import logging
import time
from typing import Any, Dict

from ...core.noetic_bus import NoeticBus, Message
from .reward_calculator import RewardCalculator


class RealityEngine:
    """
    The Reality Engine manages Khora's core resources (Gold, Aether) and the global turn clock.
    It acts as the central bank and timekeeper, persisting its state to the EKG.
    It does not inherit from BaseAgent as it does not require a system prompt.
    """

    def __init__(
        self, name: str, bus: NoeticBus, reward_calculator: "RewardCalculator"
    ):
        self.name = name
        self.bus = bus
        self.reward_calculator = reward_calculator
        self.ekg_interaction_service_name = "EKGInteractionService"
        self.logger = logging.getLogger(f"Service.{name}")
        self.logger.info(
            f"[{self.name}] Initialized. Dependencies: {self.reward_calculator.name}, {self.ekg_interaction_service_name}"
        )
        self.bus.register(self.name, self)

        self.guild_stats = {
            "gold": 0,
            "aether": 0.0,
            "global_turn": 0,
            "session_turn": 0,
            "reputation": 0,
            "last_turn_timestamp": 0.0,
        }

    async def async_setup(self):
        """
        Asynchronously sets up the service by syncing its state from the EKG.
        """
        await self.sync_from_ekg()

    async def sync_from_ekg(self):
        """
        Loads current guild stats from the EKG.
        """
        self.logger.info(f"[{self.name}]: Syncing RealityEngine state from EKG...")
        try:
            # ARCHITECTURAL INTENT: Correct the Cypher query to use double quotes around the string literal
            # to properly handle the apostrophe in "Khora's Guild".
            guild_merge_query = """
                MERGE (g:Guild {name: "Khora's Guild"})
                ON CREATE SET
                    g.gold = $default_gold, g.aether = $default_aether,
                    g.global_turn = $default_global_turn, g.reputation = $default_reputation,
                    g.session_turn = $default_session_turn, g.last_turn_timestamp = $default_last_turn_timestamp
                RETURN
                    g.gold AS gold, g.aether AS aether, g.global_turn AS global_turn, 
                    g.reputation AS reputation, g.session_turn AS session_turn,
                    g.last_turn_timestamp as last_turn_timestamp
            """

            default_params = {
                "default_gold": self.guild_stats["gold"],
                "default_aether": self.guild_stats["aether"],
                "default_global_turn": self.guild_stats["global_turn"],
                "default_reputation": self.guild_stats["reputation"],
                "default_session_turn": self.guild_stats["session_turn"],
                "default_last_turn_timestamp": self.guild_stats["last_turn_timestamp"],
            }

            guild_response = await self.bus.send_request_and_wait(
                self.name,
                self.ekg_interaction_service_name,
                "EXECUTE_QUERY",
                {"query": guild_merge_query, "params": default_params},
            )
            guild_result = guild_response.get("result")

            if guild_result and guild_result[0]:
                # MODIFIED: Explicitly get each property with a default value to handle None from EKG
                stats_from_db = guild_result[0]
                self.guild_stats["gold"] = stats_from_db.get("gold", 0)
                self.guild_stats["aether"] = stats_from_db.get("aether", 0.0)
                self.guild_stats["reputation"] = stats_from_db.get("reputation", 0)
                self.guild_stats["global_turn"] = stats_from_db.get("global_turn", 0)
                self.guild_stats["last_turn_timestamp"] = stats_from_db.get("last_turn_timestamp", 0.0)
                self.guild_stats["session_turn"] = 0 # Session turn always resets on startup
            else:
                self.logger.info(
                    f"[{self.name}] No existing Guild node found in EKG or no properties returned. Initializing with defaults."
                )
                # Ensure defaults are set if the node didn't exist or returned no properties
                self.guild_stats = {
                    "gold": 0,
                    "aether": 0.0,
                    "global_turn": 0,
                    "reputation": 0,
                }
                await self._update_ekg_stats()  # Persist these defaults

        except Exception as e:
            self.logger.error(
                f"[{self.name}] ERROR syncing from EKG: {e}", exc_info=True
            )

    async def _update_ekg_stats(self):
        """Persists current guild stats back to the EKG."""
        try:
            guild_update_query = """
                MERGE (g:Guild {name: "Khora's Guild"})
                SET g.gold = $gold, g.aether = $aether, g.global_turn = $global_turn, g.reputation = $reputation, g.session_turn = $session_turn, g.last_turn_timestamp = $last_turn_timestamp
            """
            await self.bus.send_request_and_wait(
                self.name,
                self.ekg_interaction_service_name,
                "EXECUTE_QUERY",
                {
                    "query": guild_update_query,
                    "params": self.guild_stats,
                },
            )
            self.logger.info(f"[{self.name}] Guild stats persisted to EKG.")
        except Exception as e:
            self.logger.error(
                f"[{self.name}] ERROR persisting to EKG: {e}", exc_info=True
            )

    async def calculate_apply_rewards(
        self, oracle_verdict: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Receives the final verdict from the Oracle, calculates rewards, applies them,
        dispatches the verdict to the PDSVManager, and advances the turn clock.
        REFACTORED: Now resilient to failures in non-critical reward application steps.
        """
        self.logger.info(
            f"[{self.name}] Processing Oracle verdict to calculate and apply rewards."
        )
        rewards = {}

        try:
            # Pass the full verdict to the RewardCalculator
            reward_response = await self.bus.send_request_and_wait(
                sender=self.name,
                recipient=self.reward_calculator.name,
                message_type="INVOKE_REQUEST",
                payload_data={"operation": "calculate_turn_rewards", **oracle_verdict},
                timeout=10,
            )

            if reward_response.get("status") != "SUCCESS":
                self.logger.error(
                    f"[{self.name}] RewardCalculator failed: {reward_response.get('message')}"
                )
                # Do not return; proceed with PDSV dispatch. Rewards will be empty.
            else:
                rewards = reward_response.get("rewards", {})

            # --- Apply Rewards (Resilient Block) ---
            # This block can fail without stopping the critical PDSV dispatch.
            try:
                self.guild_stats["gold"] += rewards.get("gold_gained", 0)
                self.guild_stats["aether"] += rewards.get("aether_gained", 0.0)

                await self.bus.send_request_and_wait(
                    sender=self.name,
                    recipient="ArborSystem",
                    message_type="INVOKE_REQUEST",
                    payload_data={"operation": "add_xp", "amount": rewards.get("xp_gained", 0)},
                    timeout=5,
                )
                await self.bus.send_request_and_wait(
                    sender=self.name,
                    recipient="PersonaManager",
                    message_type="INVOKE_REQUEST",
                    payload_data={"operation": "add_inspiration_points", "amount": rewards.get("inspiration_gained", 0)},
                    timeout=5,
                )
                self.logger.info(f"[{self.name}] Successfully applied rewards.")
            except Exception as e:
                self.logger.error(f"[{self.name}] A non-critical error occurred during reward application: {e}. The PDSV dispatch will still proceed.", exc_info=True)
            
        finally:
            # --- CRITICAL FINAL STEP: Dispatch to PDSVManager ---
            # This `finally` block ensures this code runs even if the `try` block has an error.
            try:
                self.logger.info(f"[{self.name}] Dispatching oracle scores to PDSVManager for state update.")
                conversation_node_id = oracle_verdict.get("turn_outcome_payload", {}).get("conversation_node_id")

                await self.bus.send_request_and_wait(
                    sender=self.name,
                    recipient="PDSVManager",
                    message_type="INVOKE_REQUEST",
                    payload_data={
                        "operation": "update_pdsv",
                        "oracle_scores": oracle_verdict.get("oracle_scores", {}),
                        "conversation_node_id": conversation_node_id
                    },
                    timeout=10,
                )
            except Exception as e:
                 self.logger.error(f"[{self.name}] CRITICAL FAILURE: Could not dispatch oracle scores to PDSVManager. The performance feedback loop is broken. Error: {e}", exc_info=True)

            # Advance the turn clock after all state updates are complete.
            await self.increment_turns()

        self.logger.info(
            f"[{self.name}] Rewards processed and state updates dispatched. New Gold: {self.guild_stats['gold']}, New Aether: {self.guild_stats['aether']:.2f}"
        )
        return {"status": "SUCCESS", "rewards_applied": rewards}

    async def add_gold(self, amount: int) -> Dict[str, Any]:
        """Adds Gold to the guild."""
        if not isinstance(amount, int) or amount < 0:
            return {
                "status": "ERROR",
                "message": "Gold amount must be a non-negative integer.",
            }
        self.guild_stats["gold"] += amount
        await self._update_ekg_stats()
        return {"status": "SUCCESS", "message": f"Added {amount} Gold."}

    async def debit_gold(self, amount: int) -> Dict[str, Any]:
        """Debits Gold from the guild."""
        if not isinstance(amount, int) or amount < 0:
            return {
                "status": "ERROR",
                "message": "Gold amount must be a non-negative integer.",
            }
        if self.guild_stats["gold"] < amount:
            return {
                "status": "ERROR",
                "message": f"Insufficient Gold. Required: {amount}, Available: {self.guild_stats['gold']}.",
            }
        self.guild_stats["gold"] -= amount
        await self._update_ekg_stats()
        return {"status": "SUCCESS", "message": f"Debited {amount} Gold."}

    async def debit_aether(self, amount: float) -> Dict[str, Any]:
        """Debits Aether from the guild."""
        if not isinstance(amount, (int, float)) or amount < 0:
            return {
                "status": "ERROR",
                "message": "Aether amount must be a non-negative number.",
            }
        if self.guild_stats["aether"] < amount:
            return {
                "status": "ERROR",
                "message": f"Insufficient Aether. Required: {amount:.2f}, Available: {self.guild_stats['aether']:.2f}.",
            }
        self.guild_stats["aether"] -= amount
        await self._update_ekg_stats()
        return {"status": "SUCCESS", "message": f"Debited {amount:.2f} Aether."}

    def get_reality_stats(self) -> Dict[str, Any]:
            """Returns current Reality Engine stats."""
            return self.guild_stats.copy()

    async def increment_turns(self) -> Dict[str, Any]:
        """Increments both session and global turn counters and records the timestamp."""
        self.guild_stats["session_turn"] += 1
        self.guild_stats["global_turn"] += 1
        self.guild_stats["last_turn_timestamp"] = time.time()
        await self._update_ekg_stats()
        self.logger.info(f"Turns incremented. Session: {self.guild_stats['session_turn']}, Global: {self.guild_stats['global_turn']}")
        return {"status": "SUCCESS", "message": "Turns incremented."}

    async def handle_message(self, message: Message):
        """Handles incoming messages from the NoeticBus."""
        response_payload = {"status": "ERROR", "message": "Unhandled request"}
        message_type_to_send = "INVOKE_RESPONSE"

        if message.message_type == "INVOKE_REQUEST":
            operation = message.payload_data.get("operation")
            if operation == "get_stats":
                response_payload = {"status": "SUCCESS", **self.get_reality_stats()}
            elif operation == "debit_gold":
                response_payload = await self.debit_gold(message.payload_data.get("amount"))
            elif operation == "calculate_apply_rewards":
                oracle_verdict = message.payload_data.get("oracle_verdict")
                response_payload = await self.calculate_apply_rewards(oracle_verdict)
            elif operation == "add_gold":
                response_payload = await self.add_gold(message.payload_data.get("amount"))
            elif operation == "debit_gold":
                response_payload = await self.debit_gold(message.payload_data.get("amount"))
            elif operation == "debit_aether":
                response_payload = await self.debit_aether(
                    message.payload_data.get("amount")
                )
            elif operation == "increment_turns":
                response_payload = await self.increment_turns()
            # NEW: Handle the state synchronization request from main.py
            elif operation == "apply_synced_state":
                guild_stats = message.payload_data.get("guild_stats")
                if guild_stats:
                    self.guild_stats.update(guild_stats)
                self.logger.info(
                    f"[{self.name}] Reality Engine state applied from sync: {self.guild_stats}"
                )
                response_payload = {
                    "status": "SUCCESS",
                    "message": "Reality Engine state synced.",
                }
            else:
                response_payload = {
                    "status": "ERROR",
                    "message": f"Unsupported operation: {operation}",
                }
        else:
            message_type_to_send = "ACK_UNHANDLED"

        await self.bus.send_message(
            sender=self.name,
            recipient=message.sender,
            message_type=message_type_to_send,
            payload_data=response_payload,
            response_to_correlation_id=message.correlation_id,
        )