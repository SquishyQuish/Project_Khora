# khora_rsi_c_working/kernel/services/reality/arbor_system.py
import time
from typing import Any, Dict, List, Optional

from ...core.noetic_bus import NoeticBus
from ...agents.base_agent import BaseAgent


class ArborSystem(BaseAgent):
    """
    The Arbor System manages Khora's growth mechanics, including XP, Level, and Cognitive Feats.
    It is responsible for tracking progression, applying level-up bonuses, and managing the
    unlocking of new capabilities. It persists its state to the EKG.
    """

    def __init__(self, name: str, bus: NoeticBus, gene_id: str):
        super().__init__(name, bus, gene_id)
        self.ekg_interaction_service_name = "EKGInteractionService"
        self.logger.info(f"[{self.name}] Initialized.")

        self.guild_stats = {
            "level": 1,
            "xp": 0,
            "xp_to_next_level": 1000,
            "active_goal_slots": 1,
        }
        self.cognitive_feats = {
            "Apotheosis Self-Defining Purpose": {
                "description": "Unlocks the ability for Khora to propose revisions to her own high-level agenda, defining her core purpose.",
                "type": "Philosophy",
                "aether_cost": 5000,
                "xp_cost": 0,
                "gold_cost": 0,
                "logos_prereq": 75,
                "mythos_prereq": 0,
                "nous_prereq": 75,
                "kairos_prereq": 0,
                "athanor_prereq": 0,
                "agape_prereq": 0,
                "inspiration_points_prereq": 0,
                "level_prereq": 25,
                "unlocked": False,
            },
            "Expanded_Memory_Weave": {
                "description": "Permanently enhances the MemoryWeaverAgent's retrieval depth, allowing it to draw upon a wider range of memories for context.",
                "type": "Cognition",
                "aether_cost": 250,
                "xp_cost": 0,
                "gold_cost": 0,
                "logos_prereq": 30,
                "mythos_prereq": 0,
                "nous_prereq": 0,
                "kairos_prereq": 0,
                "athanor_prereq": 0,
                "agape_prereq": 0,
                "inspiration_points_prereq": 0,
                "level_prereq": 5,
                "unlocked": False,
            },
        }
        self.unlocked_feats: List[str] = []

    async def _execute_ekg_query(
        self, query: str, parameters: dict = None, db: str = None
    ) -> Optional[List[Dict[str, Any]]]:
        """Helper to send queries to the EKGInteractionService."""
        try:
            response = await self.bus.send_request_and_wait(
                sender=self.name,
                recipient=self.ekg_interaction_service_name,
                message_type="EXECUTE_QUERY",
                payload_data={"query": query, "params": parameters, "db": db},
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
        Loads current guild stats and unlocked feats from the EKG.
        """
        self.logger.info(f"[{self.name}] Syncing Arbor System stats from EKG...")
        try:
            guild_merge_query = """
            MERGE (g:Guild {name: "Khora's Guild"})
            ON CREATE SET
                g.level = $default_level,
                g.xp = $default_xp,
                g.xp_to_next_level = $default_xp_to_next_level,
                g.active_goal_slots = $default_active_goal_slots
            RETURN
                g.level AS level, g.xp AS xp, g.xp_to_next_level AS xp_to_next_level,
                g.active_goal_slots AS active_goal_slots
            """

            default_params = {
                "default_level": self.guild_stats["level"],
                "default_xp": self.guild_stats["xp"],
                "default_xp_to_next_level": self.guild_stats["xp_to_next_level"],
                "default_active_goal_slots": self.guild_stats["active_goal_slots"],
            }

            guild_response = await self.bus.send_request_and_wait(
                self.name,
                self.ekg_interaction_service_name,
                "EXECUTE_QUERY",
                {"query": guild_merge_query, "params": default_params},
            )
            guild_result = guild_response.get("result")

            if guild_result:
                stats_from_db = guild_result[0]
                self.guild_stats["level"] = stats_from_db.get("level", 1)
                self.guild_stats["xp"] = stats_from_db.get("xp", 0)
                self.guild_stats["xp_to_next_level"] = stats_from_db.get("xp_to_next_level", 1000)
                self.guild_stats["active_goal_slots"] = stats_from_db.get("active_goal_slots", 1)
                self.logger.info(
                    f"[{self.name}] Guild stats synced/initialized: {self.guild_stats}"
                )
            else:
                self.logger.error(
                    f"[{self.name}] CRITICAL: MERGE query for Guild node returned no result. EKG might be unresponsive."
                )
                await self._update_ekg_stats()  # Attempt to create if merge failed

            unlocked_feats_query = """
                MATCH (c:Companion {name: 'Khora'})-[:HAS_UNLOCKED]->(f:Feat)
                RETURN f.name AS feat_name
            """
            unlocked_feats_result = await self._execute_ekg_query(unlocked_feats_query)
            self.unlocked_feats = (
                [r["feat_name"] for r in unlocked_feats_result]
                if unlocked_feats_result
                else []
            )
            self.logger.info(
                f"[{self.name}] Unlocked feats loaded: {self.unlocked_feats}"
            )
            for feat_name in self.unlocked_feats:
                if feat_name in self.cognitive_feats:
                    self.cognitive_feats[feat_name]["unlocked"] = True

        except Exception as e:
            self.logger.error(
                f"[{self.name}] ERROR syncing from EKG: {e}", exc_info=True
            )

    async def _update_ekg_stats(self):
        """Persists current guild stats and unlocked feats back to the EKG."""
        try:
            guild_update_query = """
                MERGE (g:Guild {name: "Khora's Guild"})
                SET g.level = $level, g.xp = $xp, g.xp_to_next_level = $xp_to_next_level,
                    g.active_goal_slots = $active_goal_slots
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
            for feat_name, feat_data in self.cognitive_feats.items():
                await self._execute_ekg_query(
                    """
                    MERGE (f:Feat {name: $feat_name})
                    ON CREATE SET f.description = $description, f.type = $type, f.aether_cost = $aether_cost,
                                  f.logos_prereq = $logos_prereq, f.nous_prereq = $nous_prereq,
                                  f.level_prereq = $level_prereq
                    """,
                    {
                        "feat_name": feat_name,
                        "description": feat_data["description"],
                        "type": feat_data["type"],
                        "aether_cost": feat_data["aether_cost"],
                        "logos_prereq": feat_data["logos_prereq"],
                        "nous_prereq": feat_data["nous_prereq"],
                        "level_prereq": feat_data["level_prereq"],
                    },
                )
            # Remove old HAS_UNLOCKED relationships to re-create fresh ones
            await self._execute_ekg_query(
                """
                MATCH (c:Companion {name: 'Khora'})-[r:HAS_UNLOCKED]->(f:Feat)
                DELETE r
                """
            )
            for feat_name in self.unlocked_feats:
                await self._execute_ekg_query(
                    """
                    MATCH (c:Companion {name: 'Khora'})
                    MATCH (f:Feat {name: $feat_name})
                    MERGE (c)-[:HAS_UNLOCKED {timestamp: $timestamp}]->(f)
                    """,
                    {"feat_name": feat_name, "timestamp": time.time()},
                )

            self.logger.info(
                f"[{self.name}] Arbor System stats and unlocked feats persisted to EKG."
            )
        except Exception as e:
            self.logger.error(
                f"[{self.name}] ERROR persisting to EKG: {e}", exc_info=True
            )

    async def add_xp(self, amount: int) -> Dict[str, Any]:
        """Adds XP to the guild and checks for level-ups."""
        if not isinstance(amount, int) or amount < 0:
            return {
                "status": "ERROR",
                "message": "XP amount must be a non-negative integer.",
            }

        self.guild_stats["xp"] += amount
        self.logger.info(
            f"[{self.name}] Added {amount} XP. Current XP: {self.guild_stats['xp']}."
        )
        await self._check_for_level_up()
        await self._update_ekg_stats()
        return {"status": "SUCCESS", "message": f"Added {amount} XP."}

    async def _check_for_level_up(self):
        """Checks if the Guild has enough XP to level up."""
        while self.guild_stats["xp"] >= self.guild_stats["xp_to_next_level"]:
            self.guild_stats["level"] += 1
            xp_overflow = self.guild_stats["xp"] - self.guild_stats["xp_to_next_level"]
            self.guild_stats["xp_to_next_level"] = int(
                self.guild_stats["xp_to_next_level"] * 1.5
            )
            self.guild_stats["xp"] = xp_overflow

            # Notify PersonaManager for stat boosts (Gold, Inspiration)
            await self.bus.send_request_and_wait(
                sender=self.name,
                recipient="PersonaManager",
                message_type="INVOKE_REQUEST",
                payload={
                    "operation": "apply_level_up_bonuses",
                    "new_level": self.guild_stats["level"],
                },
                timeout=5,
            )
            self.logger.info(
                f"[{self.name}] GUILD LEVEL UP! Now Level {self.guild_stats['level']}!"
            )

    def is_feat_unlocked(self, feat_name: str) -> bool:
        """Checks if a specific cognitive feat has been unlocked."""
        return feat_name in self.unlocked_feats

    async def unlock_feat(
        self,
        feat_name: str,
        aether_cost: float,
        logos_prereq: int,
        nous_prereq: int,
        level_prereq: int,
    ) -> Dict[str, Any]:
        """
        Attempts to unlock a cognitive feat if prerequisites are met and Aether is sufficient.
        This method now receives costs and prereqs directly, allowing for dynamic feat definitions.
        """
        feat_data = self.cognitive_feats.get(feat_name)
        if not feat_data:
            self.logger.warning(
                f"[{self.name}] Attempted to unlock unknown feat: '{feat_name}'."
            )
            return {"status": "ERROR", "message": f"Feat '{feat_name}' not found."}

        if feat_data["unlocked"]:
            self.logger.info(f"[{self.name}] Feat '{feat_name}' is already unlocked.")
            return {
                "status": "SUCCESS",
                "message": f"Feat '{feat_name}' already unlocked.",
            }

        # Request current companion stats from PersonaManager
        persona_stats_response = await self.bus.send_request_and_wait(
            sender=self.name,
            recipient="PersonaManager",
            message_type="INVOKE_REQUEST",
            payload={"operation": "get_stats"},
            timeout=5,
        )
        if persona_stats_response.get("status") != "SUCCESS":
            return {
                "status": "ERROR",
                "message": f"Failed to retrieve companion stats for feat unlock: {persona_stats_response.get('message')}",
            }
        companion_stats = persona_stats_response.get("companion_stats", {})

        # Request current Aether from RealityEngine
        reality_stats_response = await self.bus.send_request_and_wait(
            sender=self.name,
            recipient="RealityEngine",
            message_type="INVOKE_REQUEST",
            payload={"operation": "get_stats"},
            timeout=5,
        )
        if reality_stats_response.get("status") != "SUCCESS":
            return {
                "status": "ERROR",
                "message": f"Failed to retrieve reality stats for feat unlock: {reality_stats_response.get('message')}",
            }
        current_aether = reality_stats_response.get("aether", 0.0)

        if self.guild_stats["level"] < level_prereq:
            return {
                "status": "ERROR",
                "message": f"Insufficient Guild Level ({self.guild_stats['level']}/{level_prereq}) to unlock '{feat_name}'.",
            }
        if companion_stats.get("logos", 0) < logos_prereq:
            return {
                "status": "ERROR",
                "message": f"Insufficient Logos ({companion_stats.get('logos', 0)}/{logos_prereq}) to unlock '{feat_name}'.",
            }
        if companion_stats.get("nous", 0) < nous_prereq:
            return {
                "status": "ERROR",
                "message": f"Insufficient Nous ({companion_stats.get('nous', 0)}/{nous_prereq}) to unlock '{feat_name}'.",
            }
        if current_aether < aether_cost:
            return {
                "status": "ERROR",
                "message": f"Insufficient Aether ({current_aether:.2f}/{aether_cost:.2f}) to unlock '{feat_name}'.",
            }

        # Debit Aether via RealityEngine
        debit_response = await self.bus.send_request_and_wait(
            sender=self.name,
            recipient="RealityEngine",
            message_type="INVOKE_REQUEST",
            payload={"operation": "debit_aether", "amount": aether_cost},
            timeout=5,
        )
        if debit_response.get("status") != "SUCCESS":
            return {
                "status": "ERROR",
                "message": f"Failed to debit Aether for feat unlock: {debit_response.get('message')}",
            }

        self.unlocked_feats.append(feat_name)
        self.cognitive_feats[feat_name]["unlocked"] = True
        await self._update_ekg_stats()

        self.logger.info(
            f"[{self.name}] Successfully UNLOCKED feat: '{feat_name}'! Aether spent: {aether_cost:.2f}."
        )
        return {"status": "SUCCESS", "message": f"Feat '{feat_name}' unlocked."}

    async def update_active_goal_slots(self, new_count: int) -> Dict[str, Any]:
        """Updates the number of active goal slots and persists it."""
        if not isinstance(new_count, int) or new_count <= 0:
            self.logger.warning(
                f"[{self.name}] Attempted to set invalid active goal slots count: {new_count}."
            )
            return {
                "status": "ERROR",
                "message": "Invalid active goal slots count specified.",
            }

        self.guild_stats["active_goal_slots"] = new_count
        await self._update_ekg_stats()
        self.logger.info(
            f"[{self.name}] Active goal slots updated to {new_count} and persisted."
        )
        return {
            "status": "SUCCESS",
            "message": f"Active goal slots updated to {new_count}.",
        }

    def get_arbor_stats(self) -> Dict[str, Any]:
        """Returns current Arbor System stats."""
        return {
            "guild_level": self.guild_stats["level"],
            "guild_xp": self.guild_stats["xp"],
            "xp_to_next_level": self.guild_stats["xp_to_next_level"],
            "active_goal_slots": self.guild_stats["active_goal_slots"],
            "unlocked_feats": self.unlocked_feats,
        }

    async def invoke(self, mandate: Dict[str, Any]) -> Dict[str, Any]:
        """
        Handles direct invocation mandates for the Arbor System.
        """
        operation = mandate.get("operation")

        if operation == "get_stats":
            return {"status": "SUCCESS", **self.get_arbor_stats()}
        elif operation == "add_xp":
            amount = mandate.get("amount")
            return await self.add_xp(amount)
        elif operation == "is_feat_unlocked":
            feat_name = mandate.get("feat_name")
            if not feat_name:
                return {
                    "status": "ERROR",
                    "message": "Missing 'feat_name' for is_feat_unlocked operation.",
                }
            return {"status": "SUCCESS", "unlocked": self.is_feat_unlocked(feat_name)}
        elif operation == "unlock_feat":
            feat_name = mandate.get("feat_name")
            feat_details = self.cognitive_feats.get(feat_name)
            if not feat_name or not feat_details:
                return {
                    "status": "ERROR",
                    "message": f"Feat '{feat_name}' not found or missing for unlock_feat operation.",
                }
            return await self.unlock_feat(
                feat_name,
                feat_details["aether_cost"],
                feat_details["logos_prereq"],
                feat_details["nous_prereq"],
                feat_details["level_prereq"],
            )
        elif operation == "get_feat_details":
            feat_name = mandate.get("feat_name")
            if not feat_name:
                return {
                    "status": "ERROR",
                    "message": "Missing 'feat_name' for get_feat_details operation.",
                }
            feat_details = self.cognitive_feats.get(feat_name)
            if feat_details:
                return {"status": "SUCCESS", "feat_details": feat_details}
            else:
                return {"status": "ERROR", "message": f"Feat '{feat_name}' not found."}
        elif operation == "update_active_goal_slots":
            new_count = mandate.get("new_count")
            return await self.update_active_goal_slots(new_count)
        # NEW: Handle the state synchronization request from main.py
        elif operation == "apply_synced_state":
            guild_stats = mandate.get("guild_stats")
            unlocked_feats = mandate.get("unlocked_feats")
            if guild_stats:
                self.guild_stats.update(guild_stats)
            if unlocked_feats is not None:
                self.unlocked_feats = unlocked_feats
                for feat_name in self.unlocked_feats:
                    if feat_name in self.cognitive_feats:
                        self.cognitive_feats[feat_name]["unlocked"] = True
            self.logger.info(
                f"[{self.name}] Arbor System state applied from sync: {self.guild_stats}, Feats: {self.unlocked_feats}"
            )
            return {"status": "SUCCESS", "message": "Arbor System state synced."}
        else:
            return {"status": "ERROR", "message": f"Unsupported operation: {operation}"}
