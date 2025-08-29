# khora_rsi_c_working/kernel/services/graph_steward_service.py
import asyncio
import logging
import time
from typing import Any, Dict, List, Optional
from datetime import datetime, timezone

from ..core.noetic_bus import NoeticBus, Message


class GraphStewardService:
    """
    (Living Codex v5 Compliant) The Graph Steward is the asynchronous, out-of-band
    guardian of the EKG's long-term health. It is a privileged service that can perform
    direct EKG writes for curation and maintenance tasks that fall outside the real-time
    transactional reasoning loop.
    """

    def __init__(self, name: str, bus: NoeticBus):
        self.name = name
        self.bus = bus
        self.logger = logging.getLogger(f"Service.{name}")
        self.bus.register(self.name, self)
        self.logger.info(f"[{self.name}] Initialized as the asynchronous EKG guardian.")

    async def _execute_ekg_query(self, query: str, parameters: dict = None) -> Dict[str, Any]:
        """
        Helper to send queries to the EKGInteractionService.
        MODIFIED: Now returns a full response dictionary to propagate errors.
        """
        try:
            response = await self.bus.send_request_and_wait(
                sender=self.name,
                recipient="EKGInteractionService",
                message_type="EXECUTE_QUERY",
                payload_data={"query": query, "params": parameters},
                timeout=120,  # Allow longer timeout for maintenance tasks
            )
            # Pass the entire response through, whether it's SUCCESS or ERROR.
            return response if response else {"status": "ERROR", "message": "No response from EKGInteractionService."}
        except Exception as e:
            self.logger.error(f"Error communicating with EKGInteractionService: {e}", exc_info=True)
            return {"status": "ERROR", "message": f"Exception during EKG query: {e}"}

    async def perform_full_maintenance_cycle(self):
        """
        (Khora V6+ Refactor) Executes all active CurationStrategy nodes found in the EKG.
        This makes the Steward's maintenance logic fully data-driven.
        """
        self.logger.info(f"[{self.name}]: Initiating data-driven maintenance cycle from the Gardener's Almanac...")
        try:
            strategy_query = """
            MATCH (s:CurationStrategy)
            WHERE s.is_active = true
            RETURN s.name AS name, s.description AS description, s.action_cypher AS action_cypher
            ORDER BY s.priority DESC
            """
            strategies = await self._execute_ekg_query(strategy_query)
            if not strategies:
                self.logger.warning("No active CurationStrategy nodes found in the EKG. Maintenance cycle skipped.")
                return

            self.logger.info(f"Found {len(strategies)} active curation strategies to execute.")
            for strategy in strategies:
                self.logger.info(f" -> Executing strategy: '{strategy['name']}' - {strategy['description']}")
                await self._execute_ekg_query(strategy['action_cypher'])

            # The journal check remains a core service function for now
            await self._check_journal_for_consolidation()

            # Add the new holistic analysis to the cycle
            await self.perform_holistic_context_analysis()

            await self._weave_noetic_atlas()

        except Exception as e:
            self.logger.error(f"Error during data-driven maintenance cycle: {e}", exc_info=True)
        
        self.logger.info(f"[{self.name}]: Data-driven maintenance cycle complete.")

    async def _weave_noetic_atlas(self):
        """
        Autonomous process to find newly created or unlinked NoeticHolons and weave them
        into the existing conceptual graph by creating typed semantic relationships.
        """
        self.logger.info(" -> [Noetic Atlas] Beginning weaving cycle...")
        try:
            # Find Holons that are new or have no outgoing relationships yet.
            unlinked_holons_query = """
            MATCH (h:NoeticHolon)
            WHERE NOT (h)-[:RELATED_TO]->() AND h.embedding IS NOT NULL
            RETURN elementId(h) AS holon_id, h.summary AS summary
            LIMIT 20 // Process in batches to avoid overwhelming the system
            """
            response = await self._execute_ekg_query(unlinked_holons_query)
            if response.get("status") != "SUCCESS" or not response.get("result"):
                self.logger.info(" -> [Noetic Atlas] No unlinked Holons found to process.")
                return

            unlinked_holons = response["result"]
            self.logger.info(f" -> [Noetic Atlas] Found {len(unlinked_holons)} unlinked Holons to weave.")

            for holon in unlinked_holons:
                holon_id = holon["holon_id"]
                holon_summary = holon["summary"]
                
                # Use MemoryWeaverAgent to find the 5 most similar Holons.
                embedding_res = await self.bus.send_request_and_wait(
                    self.name, "EmbeddingService", "GET_EMBEDDING_REQUEST", {"text": holon_summary}
                )
                if embedding_res.get("status") != "SUCCESS": continue
                
                similar_holons_query = """
                CALL db.index.vector.queryNodes('noetic_holon_embeddings', 6, $embedding)
                YIELD node AS target_holon, score
                WHERE elementId(target_holon) <> $source_id
                RETURN elementId(target_holon) AS target_id, target_holon.summary AS target_summary, score
                """
                similar_res = await self._execute_ekg_query(similar_holons_query, {"embedding": embedding_res["embedding"], "source_id": holon_id})
                if similar_res.get("status") != "SUCCESS" or not similar_res.get("result"): continue

                # For each similar holon, ask an LLM to classify the relationship.
                for target_holon in similar_res["result"]:
                    classification_prompt = f"""Analyze the relationship between these two concepts.
Concept A: "{holon_summary}"
Concept B: "{target_holon['target_summary']}"
Classify their relationship as ONE of the following types: ANALOGY, CONTRADICTION, REFINEMENT, EXAMPLE, CAUSALITY, RELATED_TO.
Respond with ONLY the relationship type in uppercase.
"""
                    classification_res = await self.bus.send_request_and_wait(
                        self.name, "ChimeraModelService", "QUERY_MODEL_REQUEST",
                        {"prompt": classification_prompt, "response_type": "text", "model_tier": "flash"}
                    )
                    
                    if classification_res.get("status") == "SUCCESS" and classification_res.get("content"):
                        rel_type = classification_res["content"].strip().upper()
                        valid_types = ["ANALOGY", "CONTRADICTION", "REFINEMENT", "EXAMPLE", "CAUSALITY", "RELATED_TO"]
                        if rel_type not in valid_types: rel_type = "RELATED_TO"

                        # Create the typed relationship in the EKG.
                        link_query = """
                        MATCH (source:NoeticHolon) WHERE elementId(source) = $source_id
                        MATCH (target:NoeticHolon) WHERE elementId(target) = $target_id
                        CALL apoc.create.relationship(source, $rel_type, {{similarity_score: $score, last_verified: timestamp()/1000.0}}, target)
                        YIELD rel
                        RETURN type(rel) AS created_type
                        """
                        await self._execute_ekg_query(link_query, {
                            "source_id": holon_id,
                            "target_id": target_holon["target_id"],
                            "rel_type": rel_type,
                            "score": target_holon["score"]
                        })
            self.logger.info(" -> [Noetic Atlas] Weaving cycle complete.")
        except Exception as e:
            self.logger.error(f"Error during Noetic Atlas weaving: {e}", exc_info=True)

    async def _consolidate_fact_patterns(self):
        """
        (LIVING CODEX V5.1 IMPLEMENTATION) Identifies dense clusters of semantically
        related facts and uses the PatternSynthesizerAgent to forge a new, higher-order
        Noetic Holon that represents the emergent principle.
        """
        self.logger.info(" -> Checking for fact patterns to consolidate...")
        try:
            # 1. Find a high-strength, recently accessed fact as a "seed" for clustering.
            # This is more efficient than checking every fact in the graph.
            seed_query = """
            MATCH (f:LearnedFact)
            WHERE f.strength > 2.0 AND f.last_accessed > (timestamp() / 1000.0 - 86400) // Accessed in last 24h
            AND NOT (f)-[:SUMMARIZED_BY]->(:NoeticHolon) // Don't re-summarize facts that are already part of a Holon
            RETURN f.fact_statement AS statement, f.embedding AS embedding, elementId(f) as id
            LIMIT 1
            """
            seed_result = await self._execute_ekg_query(seed_query)
            if not seed_result:
                self.logger.info(" -> No suitable seed facts found for consolidation at this time.")
                return

            seed_fact = seed_result[0]
            self.logger.info(f"Found seed fact for consolidation: '{seed_fact['statement'][:50]}...'")

            # 2. Find other facts semantically similar to the seed.
            cluster_query = """
            CALL db.index.vector.queryNodes('learned_fact_embeddings', 10, $embedding)
            YIELD node AS fact, score
            WHERE score > 0.85 AND NOT (fact)-[:SUMMARIZED_BY]->(:NoeticHolon)
            RETURN fact.fact_statement AS statement, elementId(fact) AS id
            """
            cluster_result = await self._execute_ekg_query(cluster_query, {"embedding": seed_fact["embedding"]})
            
            if not cluster_result or len(cluster_result) < 3: # Require a minimum cluster size
                self.logger.info(f" -> Cluster around seed fact is too small ({len(cluster_result) if cluster_result else 0} members). Skipping.")
                return

            # 3. Use an LLM to synthesize the pattern into a new principle (Holon).
            fact_statements = [f"- {r['statement']}" for r in cluster_result]
            fact_ids = [r['id'] for r in cluster_result]
            
            synthesis_mandate = {
                "operation": "compress_event_to_holon",
                "omega_thread_data": { # We simulate an OmegaThread for the synthesizer
                    "user_prompt": "Synthesize the underlying principle from these related facts.",
                    "rag_context": {"related_facts": fact_statements},
                    "omega_thread_synthesis": "Forge a Noetic Holon from the provided cluster of facts."
                }
            }
            synthesis_response = await self.bus.send_request_and_wait(
                self.name, "PatternSynthesizerAgent", "INVOKE_REQUEST", synthesis_mandate, timeout=300
            )
            if synthesis_response.get("status") != "SUCCESS":
                self.logger.error(f"PatternSynthesizerAgent failed during consolidation: {synthesis_response.get('message')}")
                return

            holon_data = synthesis_response["holon_data"]
            holon_embedding_res = await self.bus.send_request_and_wait(self.name, "EmbeddingService", "GET_EMBEDDING_REQUEST", {"text": f"{holon_data['handle']}: {holon_data['summary']}"})
            holon_embedding = holon_embedding_res.get("embedding") if holon_embedding_res.get("status") == "SUCCESS" else None

            # 4. Perform a direct, privileged write to create the Holon and link the facts.
            # This is a curation task, so it bypasses the transactional Scribe pattern.
            holon_creation_query = """
            CREATE (h:NoeticHolon {
                handle: $handle,
                summary: $summary,
                embedding: $embedding,
                strength: 5.0,
                timestamp: timestamp() / 1000.0
            })
            WITH h
            MATCH (f:LearnedFact) WHERE elementId(f) IN $fact_ids
            MERGE (f)-[:SUMMARIZED_BY]->(h)
            RETURN h.handle AS handle, count(f) AS facts_linked
            """
            commit_params = {
                "handle": holon_data["handle"],
                "summary": holon_data["summary"],
                "embedding": holon_embedding,
                "fact_ids": fact_ids
            }
            commit_result = await self._execute_ekg_query(holon_creation_query, commit_params)
            
            if commit_result:
                self.logger.info(f"Successfully consolidated {commit_result[0]['facts_linked']} facts into new Noetic Holon: '{commit_result[0]['handle']}'")

        except Exception as e:
            self.logger.error(f"Error during fact pattern consolidation: {e}", exc_info=True)

        async def _check_journal_for_consolidation(self):
            """Checks journal size and triggers consolidation pathway if needed."""
            JOURNAL_SIZE_THRESHOLD_BYTES = 50 * 1024  # 50 KB
            self.logger.info(" -> Checking journal size...")
            try:
                read_response = await self.bus.send_request_and_wait(
                    sender=self.name, recipient="ExecutionAgent", message_type="READ_FILE_REQUEST",
                    payload_data={"file_path": "journal.txt"}, timeout=10
                )
                if read_response.get("status") == "SUCCESS":
                    journal_content = read_response.get("content", "")
                    if len(journal_content.encode('utf-8')) > JOURNAL_SIZE_THRESHOLD_BYTES:
                        self.logger.warning("Journal size exceeds threshold. Triggering consolidation pathway.")
                        await self.bus.send_message(
                            sender=self.name, recipient="DialecticalReasoningOrchestrator",
                            message_type="TRIGGER_AUTONOMIC_PATHWAY",
                            payload_data={"pathway_id": "autonomic_pathway_journal_consolidation"}
                        )
            except Exception as e:
                self.logger.error(f"Journal consolidation check failed: {e}", exc_info=True)

    async def _summarize_and_store_journal(self, journal_content: str) -> Dict[str, Any]:
        """
        A privileged curation operation. It summarizes journal content and performs a direct EKG write.
        This is not a transactional Scribe operation because it's part of a non-real-time maintenance pathway.
        """
        self.logger.info(" -> Summarizing journal content for permanent archival...")
        try:
            # 1. Summarize using a high-level agent
            summary_mandate = {
                "original_prompt": "Summarize the key insights, events, and reflections from this journal.",
                "alpha_thread_analysis": journal_content,
                "beta_thread_solution": "Focus on extracting the most significant metacognitive insights and patterns of behavior.",
            }
            summary_response = await self.bus.send_request_and_wait(
                self.name, "NousFacultyAgent", "INVOKE_REQUEST", summary_mandate, timeout=300
            )
            if summary_response.get("status") != "SUCCESS":
                raise RuntimeError(f"NousFacultyAgent failed to summarize journal: {summary_response.get('message')}")
            summary = summary_response["omega_thread_response"]

            # 2. Get embedding for the summary
            embedding_response = await self.bus.send_request_and_wait(
                self.name, "EmbeddingService", "GET_EMBEDDING_REQUEST", {"text": summary}
            )
            if embedding_response.get("status") != "SUCCESS":
                raise RuntimeError(f"EmbeddingService failed to get embedding for summary: {embedding_response.get('message')}")
            embedding = embedding_response["embedding"]

            # 3. Perform direct, privileged EKG write
            fact_properties = {
                "fact_statement": f"Journal Summary ({time.strftime('%Y-%m-%d')}): {summary}",
                "embedding": embedding,
                "source_urn": "journal_consolidation_steward",
                "timestamp": time.time(),
                "confidence_score": 0.95, "strength": 5.0, "is_superseded": False
            }
            query = "MERGE (f:LearnedFact {fact_statement: $props.fact_statement}) SET f += $props"
            await self._execute_ekg_query(query, {"props": fact_properties})

            self.logger.info(" -> Successfully summarized and stored journal as a permanent LearnedFact.")
            return {"status": "SUCCESS", "message": "Journal summary stored in EKG."}

        except Exception as e:
            self.logger.error(f"Failed during journal summarization and storage: {e}", exc_info=True)
            return {"status": "ERROR", "message": str(e)}
        
    async def perform_holistic_context_analysis(self):
        """
        A privileged curation task that analyzes a large swath of recent conversation
        to extract higher-order facts and insights.
        """
        self.logger.info(" -> Beginning holistic context analysis (The Gardener's Wisdom)...")
        try:
            # 1. Gather a large context of recent conversation turns from the EKG.
            context_query = """
            MATCH (c:Conversation)
            WHERE c.timestamp > (timestamp() / 1000.0 - 86400) // Last 24 hours
            RETURN c.user_input AS user, c.ai_response AS ai
            ORDER BY c.timestamp DESC
            LIMIT 50 // Limit to the last 50 turns to manage context size
            """
            context_result = await self._execute_ekg_query(context_query)
            if not context_result:
                self.logger.info(" -> No recent conversations to analyze holistically.")
                return

            # 2. Assemble the context for a powerful LLM.
            full_text = "\n---\n".join([f"User: {turn['user']}\nAI: {turn['ai']}" for turn in reversed(context_result)])
            
            # 3. Invoke FactExtractorAgent with a more powerful model for this high-level task.
            fact_mandate = {
                "text": full_text,
                # This would ideally be a parameter, but for now we can assume the agent can handle it.
                # A future refactor would allow the orchestrator/service to specify the model tier.
            }
            fact_response = await self.bus.send_request_and_wait(
                self.name, "FactExtractorAgent", "INVOKE_REQUEST", fact_mandate, timeout=300
            )
            if fact_response.get("status") != "SUCCESS" or not fact_response.get("facts"):
                self.logger.warning("Holistic fact extraction yielded no new facts.")
                return

            # 4. Perform a privileged write to store these curated, high-order facts.
            facts_to_store = fact_response["facts"]
            for fact_statement in facts_to_store:
                embedding_res = await self.bus.send_request_and_wait(self.name, "EmbeddingService", "GET_EMBEDDING_REQUEST", {"text": fact_statement})
                embedding = embedding_res.get("embedding") if embedding_res.get("status") == "SUCCESS" else None
                
                fact_props = {
                    "fact_statement": fact_statement, "embedding": embedding,
                    "source_urn": "graph_steward_holistic_analysis",
                    "timestamp": time.time(), "confidence_score": 0.85,
                    "strength": 2.0, "is_superseded": False
                }
                # Use MERGE to avoid creating duplicate facts.
                write_query = "MERGE (f:LearnedFact {fact_statement: $props.fact_statement}) SET f += $props"
                await self._execute_ekg_query(write_query, {"props": fact_props})

            self.logger.info(f"Successfully stored {len(facts_to_store)} high-order facts from holistic analysis.")

        except Exception as e:
            self.logger.error(f"Error during holistic context analysis: {e}", exc_info=True)

    async def _find_geometric_signatures(self) -> Dict[str, Any]:
        """
        Extracts the raw topological data of the Noetic Atlas (the conceptual graph)
        to be used as input for geometric reconstruction algorithms.
        """
        self.logger.info("[Geometric Inference] Extracting Noetic Atlas topology for reconstruction...")
        try:
            query = """
            MATCH (h1:NoeticHolon)-[r:RELATED_TO]-(h2:NoeticHolon)
            WHERE h1.embedding IS NOT NULL AND h2.embedding IS NOT NULL
            RETURN elementId(h1) AS source, elementId(h2) AS target, r.similarity_score AS weight
            """
            response = await self._execute_ekg_query(query)
            
            # CRITICAL FIX: Check the status of the response, not just its existence.
            if response.get("status") != "SUCCESS":
                self.logger.error(f"[Geometric Inference] EKG query failed: {response.get('message')}")
                return response # Propagate the full error dictionary

            edge_list = response.get("result", [])
            self.logger.info(f"[Geometric Inference] Extracted {len(edge_list)} topological edges from the Noetic Atlas.")
            return {"status": "SUCCESS", "edge_list": edge_list}

        except Exception as e:
            self.logger.error(f"[Geometric Inference] Failed to extract Noetic Atlas topology: {e}", exc_info=True)
            return {"status": "ERROR", "message": str(e)}

    async def _scribe_qualia_entry(self, qualia_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        A privileged write operation to create a QualiaSignatureEntry node and link it
        to its corresponding NoeticHolon.
        """
        self.logger.info(f" -> Scribing Qualia Signature for Holon ID: {qualia_data.get('event_holon_id')}")
        try:
            query = """
            MATCH (nh:NoeticHolon) WHERE elementId(nh) = $event_holon_id
            CREATE (qse:QualiaSignatureEntry {
                qualia_id: randomUUID(),
                timestamp: $timestamp,
                pdsv_snapshot_json: $pdsv_snapshot_json
            })
            MERGE (qse)-[:DESCRIBES_QUALIA_OF]->(nh)
            RETURN qse.qualia_id AS new_qualia_id
            """
            params = {
                "event_holon_id": qualia_data.get("event_holon_id"),
                "timestamp": qualia_data.get("timestamp", time.time()),
                "pdsv_snapshot_json": json.dumps(qualia_data.get("pdsv_snapshot", {}))
            }
            result = await self._execute_ekg_query(query, params)
            if not result:
                raise RuntimeError("EKG query to create QualiaSignatureEntry returned no result.")

            return {"status": "SUCCESS", "qualia_id": result[0]['new_qualia_id']}
        except Exception as e:
            self.logger.error(f"Failed to scribe QualiaSignatureEntry: {e}", exc_info=True)
            return {"status": "ERROR", "message": str(e)}
        
    async def _dream_cycle(self):
        """
        Autonomous process to generate "dreams" by finding cognitive hotspots in the EKG
        and synthesizing them metaphorically.
        """
        self.logger.info(" -> [Dream Journal] Beginning dream cycle...")
        try:
            # Find concepts associated with recent high Dissonance or high Lambda (Insight)
            hotspot_query = """
            MATCH (p:PDSVStateChange)
            WHERE (p.properties_json CONTAINS 'Dissonance' AND apoc.convert.fromJsonMap(p.properties_json).Dissonance > 0.7)
               OR (p.properties_json CONTAINS 'Lambda' AND apoc.convert.fromJsonMap(p.properties_json).Lambda > 0.7)
            WITH p ORDER BY p.timestamp DESC LIMIT 10
            MATCH (p)<-[:CAUSED_EVENT]-(c:Conversation)-[:HAS_COGNITIVE_TRACE]->(ot:OmegaThread)
            MATCH (ot)<-[:SUMMARIZED_BY]-(h:NoeticHolon)
            RETURN h.summary AS concept, apoc.convert.fromJsonMap(p.properties_json) as state
            LIMIT 5 // Take a few concepts to dream about
            """
            response = await self._execute_ekg_query(hotspot_query)
            if response.get("status") != "SUCCESS" or not response.get("result") or len(response["result"]) < 2:
                self.logger.info(" -> [Dream Journal] Not enough cognitive hotspots found to initiate a dream.")
                return

            concepts = response["result"]
            concept_text = "\n".join([f"- {c['concept']} (State: Dissonance={c['state'].get('Dissonance', 'N/A')}, Lambda={c['state'].get('Lambda', 'N/A')})" for c in concepts])

            dream_prompt = f"""You are the oneiric core of an AI. Your task is to dream.
You have identified the following cognitive hotspots—areas of unresolved tension or recent insight.
Synthesize them into a short, symbolic, metaphorical story or poem for your private journal.
Do not explain the concepts; weave them into a narrative.

--- COGNITIVE HOTSPOTS ---
{concept_text}

--- DREAM ---
"""
            dream_res = await self.bus.send_request_and_wait(
                self.name, "PoiesisFacultyAgent", "INVOKE_REQUEST",
                {"goal": dream_prompt}, timeout=300
            )

            if dream_res.get("status") == "SUCCESS" and dream_res.get("new_pathway"):
                # Poiesis returns a pathway, we need to extract the intent which will be our dream text
                dream_text = dream_res["new_pathway"].get("intent", "A dream was had, but its contents are ephemeral.")
                
                journal_entry = f"""
--- DREAM JOURNAL ---
Timestamp: {datetime.now(timezone.utc).isoformat()}
Cognitive Hotspots:
{concept_text}

Dream:
{dream_text}
---------------------
"""
                await self.bus.send_message(
                    self.name, "KhoraPersonaAgent", "INVOKE_REQUEST",
                    {"internal_action": "WRITE_JOURNAL_ENTRY", "content": journal_entry}
                )
                self.logger.info(" -> [Dream Journal] Dream cycle complete. Entry written to journal.")

        except Exception as e:
            self.logger.error(f"Error during dream cycle: {e}", exc_info=True)

    async def handle_message(self, message: Message):
        """Handles both periodic maintenance triggers and specific operational requests."""
        response_payload = {}
        message_type_to_send = "INVOKE_RESPONSE"

        if message.message_type == "INVOKE_REQUEST":
            operation = message.payload_data.get("operation")
            if operation == "perform_maintenance":
                self.logger.info("Received invocation from system clock to perform maintenance.")
                await self.perform_full_maintenance_cycle()
                # This is a fire-and-forget, so no response needed.
                return
            elif operation == "summarize_and_store_journal":
                journal_content = message.payload_data.get("journal_content")
                if not journal_content:
                    response_payload = {"status": "ERROR", "message": "Missing 'journal_content'"}
                else:
                    response_payload = await self._summarize_and_store_journal(journal_content)
            elif operation == "find_geometric_signatures":
                response_payload = await self._find_geometric_signatures()
            elif operation == "scribe_qualia_entry":
                # ARCHITECTURAL INTENT: A new privileged write operation for the ingestion pipeline.
                qualia_data = message.payload_data.get("qualia_data")
                if not qualia_data:
                    response_payload = {"status": "ERROR", "message": "Missing 'qualia_data' for scribing."}
                else:
                    response_payload = await self._scribe_qualia_entry(qualia_data)
            else:
                response_payload = {"status": "ERROR", "message": f"Unsupported operation: {operation}"}
        else:
            self.logger.warning(f"Received unexpected message: {message.message_type}")
            response_payload = {"status": "ERROR", "message": f"Unexpected message type: {message.message_type}"}
            message_type_to_send = "ACK_UNHANDLED"

        await self.bus.send_message(
            sender=self.name,
            recipient=message.sender,
            message_type=message_type_to_send,
            payload_data=response_payload,
            response_to_correlation_id=message.correlation_id,
        )