# khora_rsi_c_working/kernel/services/persona_manager.py
from typing import Any, Dict, List, Optional

from ..core.noetic_bus import NoeticBus
from ..agents.base_agent import BaseAgent


class PersonaManager(BaseAgent):
    """
    The Persona Manager is responsible for Khosra's core identity, companion stats,
    and narrative elements. It manages attributes like Logos, Mythos, Nous, etc.,
    and persists them to the EKG. It also handles the "Inspiration Points" resource.
    """

    def __init__(self, name: str, bus: NoeticBus, gene_id: str):
        super().__init__(name, bus, gene_id)
        self.ekg_interaction_service_name = "EKGInteractionService"
        self.reality_engine_name = "RealityEngine"  # For Gold debit
        self.arbor_system_name = "ArborSystem"  # For XP/Level checks
        self.reward_calculator_name = "RewardCalculator"  # For level-up bonuses
        self.logger.info(f"[{self.name}] Initialized.")

        self.companion_name = "Khora"
        self.companion_stats = {
            "logos": 20,
            "mythos": 20,
            "nous": 20,
            "kairos": 20,
            "athanor": 20,
            "agape": 20,
            "inspiration_points": 0,
        }

    async def _execute_ekg_query(
        self, query: str, parameters: dict = None, db: str = None
    ) -> Optional[List[Dict[str, Any]]]:
        """Helper to send queries to the EKGInteractionService."""
        try:
            response = await self.bus.send_request_and_wait(
                sender=self.name,
                recipient=self.ekg_interaction_service_name,
                message_type="EXECUTE_QUERY",
                payload={"query": query, "params": parameters, "db": db},
                timeout=60,
            )
            if response.get("status") == "SUCCESS":
                return response.get("result")
            else:
                self.logger.error(
                    f"[{self.name}] EKGInteractionService query failed: {response.get('message')}"
                )
                return None
        except Exception as e:
            self.logger.error(
                f"[{self.name}] Error communicating with EKGInteractionService: {e}",
                exc_info=True,
            )
            return None

    async def sync_from_ekg(self):
        """
        Loads current companion stats from the EKG.
        """
        self.logger.info(f"[{self.name}] Syncing Persona Manager stats from EKG...")
        try:
            companion_query = """
                MERGE (c:Companion {name: $companion_name})
                ON CREATE SET
                    c.logos = $default_logos, c.mythos = $default_mythos, c.nous = $default_nous,
                    c.kairos = $default_kairos, c.athanor = $default_athanor, c.agape = $default_agape,
                    c.inspiration_points = $default_inspiration_points
                RETURN c.logos AS logos, c.mythos AS mythos, c.nous AS nous,
                       c.kairos AS kairos, c.athanor AS athanor, c.agape AS agape,
                       c.inspiration_points AS inspiration_points
            """
            companion_default_params = {
                "companion_name": self.companion_name,
                "default_logos": self.companion_stats["logos"],
                "default_mythos": self.companion_stats["mythos"],
                "default_nous": self.companion_stats["nous"],
                "default_kairos": self.companion_stats["kairos"],
                "default_athanor": self.companion_stats["athanor"],
                "default_agape": self.companion_stats["agape"],
                "default_inspiration_points": self.companion_stats[
                    "inspiration_points"
                ],
            }
            companion_response = await self.bus.send_request_and_wait(
                self.name,
                self.ekg_interaction_service_name,
                "EXECUTE_QUERY",
                {
                    "query": companion_query,
                    "params": companion_default_params,
                },
            )
            companion_result = companion_response.get("result")

            if companion_result:
                stats_from_db = companion_result[0]
                self.companion_stats["logos"] = stats_from_db.get("logos", 20)
                self.companion_stats["mythos"] = stats_from_db.get("mythos", 20)
                self.companion_stats["nous"] = stats_from_db.get("nous", 20)
                self.companion_stats["kairos"] = stats_from_db.get("kairos", 20)
                self.companion_stats["athanor"] = stats_from_db.get("athanor", 20)
                self.companion_stats["agape"] = stats_from_db.get("agape", 20)
                self.companion_stats["inspiration_points"] = stats_from_db.get("inspiration_points", 0)
                self.logger.info(
                    f"[{self.name}] Companion stats loaded: {self.companion_stats}"
                )
            else:
                self.logger.error(
                    f"[{self.name}] CRITICAL: MERGE query for Companion node returned no result. EKG might be unresponsive."
                )
                await self._update_ekg_stats()  # Attempt to create if merge failed

        except Exception as e:
            self.logger.error(
                f"[{self.name}] ERROR syncing from EKG: {e}", exc_info=True
            )

    async def _update_ekg_stats(self):
        """Persists current companion stats back to the EKG."""
        try:
            companion_update_query = """
                MERGE (c:Companion {name: $companion_name})
                SET c.logos = $logos, c.mythos = $mythos, c.nous = $nous,
                    c.kairos = $kairos, c.athanor = $athanor, c.agape = $agape,
                    c.inspiration_points = $inspiration_points
            """
            await self.bus.send_request_and_wait(
                self.name,
                self.ekg_interaction_service_name,
                "EXECUTE_QUERY",
                {
                    "query": companion_update_query,
                    "params": {
                        "companion_name": self.companion_name,
                        **self.companion_stats,
                    },
                },
            )
            self.logger.info(f"[{self.name}] Companion stats persisted to EKG.")
        except Exception as e:
            self.logger.error(
                f"[{self.name}] ERROR persisting to EKG: {e}", exc_info=True
            )

    async def apply_level_up_bonuses(self, new_level: int) -> Dict[str, Any]:
        """Applies bonuses when the Guild levels up, affecting Persona stats."""
        self.logger.info(
            f"[{self.name}] Applying level-up bonuses for Guild Level {new_level}."
        )

        # Get bonuses from RewardCalculator
        reward_response = await self.bus.send_request_and_wait(
            sender=self.name,
            recipient=self.reward_calculator_name,
            message_type="INVOKE_REQUEST",
            payload_data={
                "operation": "get_static_rewards"
            },  # Assuming RewardCalculator has this operation
            timeout=5,
        )
        if reward_response.get("status") != "SUCCESS":
            self.logger.error(
                f"[{self.name}] Failed to get static rewards from RewardCalculator: {reward_response.get('message')}"
            )
            return {"status": "ERROR", "message": "Failed to apply level-up bonuses."}

        gold_bonus = reward_response["rewards"].get("LEVEL_UP_GOLD_BONUS", 0)
        inspiration_bonus = reward_response["rewards"].get(
            "LEVEL_UP_INSPIRATION_BONUS", 0
        )

        # Add Gold via RealityEngine
        if gold_bonus > 0:
            add_gold_response = await self.bus.send_request_and_wait(
                sender=self.name,
                recipient=self.reality_engine_name,
                message_type="INVOKE_REQUEST",
                payload_data={"operation": "add_gold", "amount": gold_bonus},
                timeout=5,
            )
            if add_gold_response.get("status") == "SUCCESS":
                self.logger.info(f"[{self.name}] Added {gold_bonus} Gold for level up.")
            else:
                self.logger.warning(
                    f"[{self.name}] Failed to add Gold for level up: {add_gold_response.get('message')}"
                )

        self.companion_stats["inspiration_points"] += inspiration_bonus
        self.logger.info(
            f"[{self.name}] Gained {inspiration_bonus} Inspiration Points for level up."
        )

        await self._update_ekg_stats()
        return {
            "status": "SUCCESS",
            "message": f"Level-up bonuses applied for level {new_level}.",
        }

    async def add_inspiration_points(self, amount: int) -> Dict[str, Any]:
        """Adds Inspiration Points to the companion."""
        if not isinstance(amount, int) or amount < 0:
            return {
                "status": "ERROR",
                "message": "Inspiration Points amount must be a non-negative integer.",
            }
        self.companion_stats["inspiration_points"] += amount
        self.logger.info(
            f"[{self.name}] Added {amount} Inspiration Points. Current: {self.companion_stats['inspiration_points']}."
        )
        await self._update_ekg_stats()
        return {"status": "SUCCESS", "message": f"Added {amount} Inspiration Points."}

    async def debit_inspiration_points(self, amount: int) -> Dict[str, Any]:
        """Debits Inspiration Points from the companion."""
        if not isinstance(amount, int) or amount < 0:
            return {
                "status": "ERROR",
                "message": "Inspiration Points amount must be a non-negative integer.",
            }
        if self.companion_stats["inspiration_points"] < amount:
            return {
                "status": "ERROR",
                "message": f"Insufficient Inspiration Points. Required: {amount}, Available: {self.companion_stats['inspiration_points']}.",
            }
        self.companion_stats["inspiration_points"] -= amount
        self.logger.info(
            f"[{self.name}] Debited {amount} Inspiration Points. Remaining: {self.companion_stats['inspiration_points']}."
        )
        await self._update_ekg_stats()
        return {"status": "SUCCESS", "message": f"Debited {amount} Inspiration Points."}

    async def update_companion_attribute(
        self, attribute_name: str, amount: int
    ) -> Dict[str, Any]:
        """Updates a specific companion attribute (e.g., logos, nous)."""
        if (
            attribute_name not in self.companion_stats
            or attribute_name == "inspiration_points"
        ):
            return {
                "status": "ERROR",
                "message": f"Invalid or non-updatable attribute: {attribute_name}.",
            }
        if not isinstance(amount, int):
            return {
                "status": "ERROR",
                "message": "Attribute amount must be an integer.",
            }

        self.companion_stats[attribute_name] += amount
        self.companion_stats[attribute_name] = max(
            0, self.companion_stats[attribute_name]
        )  # Ensure non-negative
        self.logger.info(
            f"[{self.name}] Updated {attribute_name} by {amount}. New value: {self.companion_stats[attribute_name]}."
        )
        await self._update_ekg_stats()
        return {"status": "SUCCESS", "message": f"Updated {attribute_name}."}

    def get_persona_stats(self) -> Dict[str, Any]:
        """Returns current Persona stats."""
        return self.companion_stats.copy()

    async def invoke(self, mandate: Dict[str, Any]) -> Dict[str, Any]:
        """
        Handles direct invocation mandates for the Persona Manager.
        """
        operation = mandate.get("operation")

        if operation == "get_stats":
            return {"status": "SUCCESS", "companion_stats": self.get_persona_stats()}
        elif operation == "apply_level_up_bonuses":
            new_level = mandate.get("new_level")
            if not isinstance(new_level, int) or new_level < 1:
                return {
                    "status": "ERROR",
                    "message": "Invalid 'new_level' for apply_level_up_bonuses.",
                }
            return await self.apply_level_up_bonuses(new_level)
        elif operation == "add_inspiration_points":
            amount = mandate.get("amount")
            return await self.add_inspiration_points(amount)
        elif operation == "debit_inspiration_points":
            amount = mandate.get("amount")
            return await self.debit_inspiration_points(amount)
        elif operation == "update_companion_attribute":
            attribute_name = mandate.get("attribute_name")
            amount = mandate.get("amount")
            return await self.update_companion_attribute(attribute_name, amount)
        # NEW: Handle the state synchronization request from main.py
        elif operation == "apply_synced_state":
            companion_stats = mandate.get("companion_stats")
            if companion_stats:
                self.companion_stats.update(companion_stats)
            self.logger.info(
                f"[{self.name}] Persona Manager state applied from sync: {self.companion_stats}"
            )
            return {"status": "SUCCESS", "message": "Persona Manager state synced."}
        else:
            return {"status": "ERROR", "message": f"Unsupported operation: {operation}"}
