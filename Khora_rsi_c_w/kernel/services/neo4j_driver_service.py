# khora_rsi_c_working/kernel/services/neo4j_driver_service.py

import logging
from typing import Any, Dict, Optional, List
from neo4j import AsyncGraphDatabase, Driver  # Direct Neo4j imports are fine here


class Neo4jDriverService:  # CORRECTED: NO INHERITANCE FROM BaseAgent
    """
    A dedicated, low-level service for managing the Neo4j driver connection.
    It does not communicate via the NoeticBus directly, but provides a direct
    interface for other services (like EKGInteractionService) to execute queries.
    """

    # CORRECTED: Removed 'bus' argument from __init__
    def __init__(self, name: str, neo4j_config: Dict[str, str]):
        self.name = name
        self.logger = logging.getLogger(f"Service.{name}")
        self.logger.setLevel(logging.INFO)

        self._neo4j_uri = neo4j_config["uri"]
        self._neo4j_auth = (neo4j_config["user"], neo4j_config["password"])
        self._driver: Optional[Driver] = None

        self.logger.info(f"[{self.name}] Initialized.")

    async def connect(self):
        """Establishes the Neo4j driver connection."""
        if self._driver is None:
            try:
                self._driver = AsyncGraphDatabase.driver(
                    self._neo4j_uri, auth=self._neo4j_auth
                )
                await self._driver.verify_connectivity()
                self.logger.info(f"[{self.name}] Successfully connected to Neo4j.")
            except Exception as e:
                self.logger.critical(
                    f"[{self.name}] FATAL: Failed to connect to Neo4j: {e}",
                    exc_info=True,
                )
                self._driver = None
                raise

    async def close(self):
        """Closes the Neo4j driver connection."""
        if self._driver:
            await self._driver.close()
            self.logger.info(f"[{self.name}] Neo4j driver closed.")
            self._driver = None

    async def execute_query(
        self, query: str, parameters: dict = None, db: str = None
    ) -> Optional[List[Dict[str, Any]]]:
        """
        Executes a Neo4j query asynchronously using the managed driver.
        """
        if self._driver is None:
            self.logger.error(
                f"[{self.name}] Neo4j driver not connected. Attempting to reconnect..."
            )
            try:
                await self.connect()
            except Exception:
                self.logger.error(
                    f"[{self.name}] Failed to reconnect to Neo4j. Cannot execute query."
                )
                return None

        try:
            db_to_use = db if db else "neo4j"
            async with self._driver.session(database=db_to_use) as session:
                result = await session.run(query, parameters)
                records = await result.data()
            self.logger.debug(
                f"[{self.name}] Query executed successfully. Records returned: {len(records) if records else 0}"
            )
            return records
        except Exception as e:
            self.logger.error(f"[{self.name}] EKG Query failed: {e}", exc_info=True)
            return None
