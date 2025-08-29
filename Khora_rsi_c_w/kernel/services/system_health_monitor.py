# khora_rsi_c_working/kernel/services/system_health_monitor.py
import asyncio
import logging
from typing import Any, Dict, List

from ..agents.base_agent import BaseAgent
from ..core.noetic_bus import NoeticBus

class SystemHealthMonitor(BaseAgent):
    """
    The Eye of Coherence. This service provides a unified, high-level dashboard of
    the entire system's operational health. It aggregates metrics from core
    components to enable more sophisticated, context-aware self-diagnosis.
    """

    def __init__(self, name: str, bus: NoeticBus, gene_id: str):
        super().__init__(name, bus, gene_id)
        self.logger.info(f"[{self.name}] Initialized.")

    async def _get_health_dashboard(self) -> Dict[str, Any]:
        """
        Gathers all relevant system health metrics in parallel.
        """
        self.logger.info(f"[{self.name}] Gathering system-wide health metrics...")
        
        tasks = {
            "pdsv": self.bus.send_request_and_wait(
                sender=self.name, recipient="PDSVManager", message_type="INVOKE_REQUEST",
                payload_data={"operation": "get_state"}, timeout=5
            ),
            "reality": self.bus.send_request_and_wait(
                sender=self.name, recipient="RealityEngine", message_type="INVOKE_REQUEST",
                payload_data={"operation": "get_stats"}, timeout=5
            ),
            "ekg_failures": self.bus.send_request_and_wait(
                sender=self.name, recipient="EKGInteractionService", message_type="EXECUTE_QUERY",
                payload_data={
                    "query": "MATCH (f:FailureEvent) WHERE f.timestamp > timestamp() / 1000.0 - 3600 RETURN count(f) AS recent_failures",
                },
                timeout=10
            )
        }
        
        results = await asyncio.gather(*tasks.values(), return_exceptions=True)
        
        # --- Process Results ---
        pdsv_res, reality_res, ekg_failures_res = results
        
        dashboard = {
            "bus_health": {
                "message_queue_size": self.bus.message_queue.qsize(),
                "pending_responses": len(self.bus.response_futures)
            },
            "pdsv_state": pdsv_res.get("pdsv_state", "Error retrieving PDSV state") if isinstance(pdsv_res, dict) else str(pdsv_res),
            "reality_engine": reality_res if isinstance(reality_res, dict) else {"error": str(reality_res)},
            "recent_ekg_failures": ekg_failures_res["result"][0]["recent_failures"] if isinstance(ekg_failures_res, dict) and ekg_failures_res.get("result") else "Error retrieving failure count"
        }
        
        self.logger.info(f"[{self.name}] Health dashboard compiled successfully.")
        return dashboard

    async def invoke(self, mandate: Dict[str, Any]) -> Dict[str, Any]:
        """Handles requests for the health dashboard."""
        operation = mandate.get("operation")
        if operation == "get_health_dashboard":
            dashboard_data = await self._get_health_dashboard()
            return {"status": "SUCCESS", "dashboard": dashboard_data}
        else:
            return {"status": "ERROR", "message": f"Unsupported operation: {operation}"}