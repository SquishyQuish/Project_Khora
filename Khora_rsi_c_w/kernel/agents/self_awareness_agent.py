# khora_rsi_c_working/kernel/agents/self_awareness_agent.py
import json
from typing import Any, Dict

from .base_agent import BaseAgent

class SelfAwarenessAgent(BaseAgent):
    """
    Khora's faculty of self-awareness. This agent is the sole expert on the system's
    own architecture as represented in the EKG's "Living Blueprint". It retrieves
    and synthesizes verbatim code, architectural insights, and structural data
    to answer questions about Khora's own nature.
    """

    def __init__(self, name: str, bus: Any, gene_id: str):
        super().__init__(name, bus, gene_id)
        self.logger.info(f"[{self.name}] Initialized.")

    async def _gather_architectural_context(self, topic: str) -> str:
        """Gathers all available self-knowledge about a specific topic from the EKG."""
        self.logger.info(f"[{self.name}] Gathering architectural context for topic: '{topic}'")
        
        # ARCHITECTURAL FIX: Pre-process the topic to remove spaces, bridging the gap
        # between natural language ("base agent") and code identifiers ("BaseAgent").
        processed_topic = topic.replace(" ", "")
        self.logger.info(f"[{self.name}] Using processed topic for search: '{processed_topic}'")

        # This query finds a Module, Class, or Function whose name or path contains the topic,
        # then fetches its raw code and any linked ArchitecturalInsight.
        # It now also fetches foundational LearnedFacts that act as a glossary.
        query = """
        // Part 1: Search for structural components (Modules, Classes, Functions)
        MATCH (n)
        WHERE (n:Module OR n:Class OR n:Function)
          // Use case-insensitive regex for more robust matching against the processed topic
          AND (n.path =~ '(?i).*' + $topic + '.*' OR n.name =~ '(?i).*' + $topic + '.*' OR n.fqn =~ '(?i).*' + $topic + '.*')
        OPTIONAL MATCH (n)<-[:ANALYZES_MODULE]-(ai:ArchitecturalInsight)
        RETURN n.raw_content AS code,
               n.path AS path,
               n.name AS name,
               n.fqn AS fqn,
               n.docstring AS docstring,
               ai { .purpose_and_responsibility, .architectural_intent, .synergies_and_dependencies, .potential_and_evolution } AS insights,
               "component" as result_type,
               "" as fact_statement // Add placeholder for UNION compatibility
        LIMIT 5
        UNION ALL
        // Part 2: Search for glossary-style LearnedFacts
        MATCH (f:LearnedFact)
        // Use the original topic for fact searching, as facts are written in natural language.
        WHERE f.source_urn = 'architectural_glossary_seed' AND f.fact_statement =~ '(?i).*' + $original_topic + '.*'
        RETURN "" as code, "" as path, "" as name, "" as fqn, "" as docstring,
               null as insights,
               "glossary" as result_type,
               f.fact_statement as fact_statement
        LIMIT 2
        """
        params = {"topic": processed_topic, "original_topic": topic}
        
        response = await self.bus.send_request_and_wait(
            sender=self.name, recipient="EKGInteractionService",
            message_type="EXECUTE_QUERY", payload_data={"query": query, "params": params}, timeout=30
        )

        if not response or response.get("status") != "SUCCESS" or not response.get("result"):
            return f"No architectural information found in the EKG for the topic: '{topic}'."
        
        context_parts = []
        for record in response["result"]:
            if record.get("result_type") == "component":
                context_parts.append("--- ARCHITECTURAL CONTEXT ---")
                context_parts.append(f"Component: {record.get('name') or record.get('path') or record.get('fqn')}")
                if record.get("docstring"):
                    context_parts.append(f"Docstring: {record['docstring']}")
                
                insights = record.get("insights")
                if insights:
                    context_parts.append("\n--- ARCHITECTURAL INSIGHTS (Felt Sense) ---")
                    for key, value in insights.items():
                        if value:
                            context_parts.append(f"- {key.replace('_', ' ').capitalize()}: {value}")

                if record.get("code"):
                    context_parts.append("\n--- VERBATIM SOURCE CODE ---")
                    context_parts.append(f"```python\n{record['code'][:4000]}...\n```") # Truncate for context
            
            elif record.get("result_type") == "glossary":
                context_parts.append("--- FOUNDATIONAL DEFINITION ---")
                context_parts.append(record.get("fact_statement"))

        return "\n\n".join(context_parts)

    async def invoke(self, mandate: Dict[str, Any]) -> Dict[str, Any]:
        """
        (LIVING CODEX v5 - PHASE 2 REFACTOR) This agent is now a pure, stateless tool.
        It receives a pre-distilled topic from the Orchestrator and returns the
        relevant architectural context from the EKG.
        """
        topic = mandate.get("topic")
        if not topic:
            return {"status": "ERROR", "message": "Missing 'topic' in mandate."}

        try:
            architectural_context = await self._gather_architectural_context(topic)
            return {"status": "SUCCESS", "response": architectural_context}
        except Exception as e:
            self.logger.error(f"[{self.name}] Failed to gather EKG-grounded self-awareness context: {e}", exc_info=True)
            return {"status": "ERROR", "message": f"Error during EKG-grounded self-awareness context gathering: {e}"}