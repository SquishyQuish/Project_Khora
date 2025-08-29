# khora_rsi_c_working/kernel/genesis.py
import asyncio
import json
import logging
import sys
from typing import Dict, Any
from pathlib import Path
import argparse
import yaml
import time

# Add project root to sys.path to allow kernel imports when run as a script
project_root = Path(__file__).resolve().parents[1]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from pydantic_settings import BaseSettings, SettingsConfigDict
from dotenv import load_dotenv

# ARCHITECTURAL INTENT: Import the necessary library to generate real embeddings.
from kernel.services.embedding_service import EmbeddingService
from kernel.services.neo4j_driver_service import Neo4jDriverService

load_dotenv()

# Suppress INFO messages from the Neo4j driver to reduce log noise
# These are typically "Index/Constraint already exists" notifications.
logging.getLogger("neo4j").setLevel(logging.WARNING)


class Config(BaseSettings):
    NEO4J_URI: str
    NEO4J_USER: str
    NEO4J_PASSWORD: str
    NEO4J_DATABASE: str = "neo4j"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


class MockBus:
    """A minimal mock bus for standalone script execution."""
    def register(self, name: str, instance: Any):
        """A mock register method to satisfy the component constructor contract."""
        pass

    async def send_request_and_wait(self, *args, **kwargs):
        return {"status": "SUCCESS", "message": "Mock response"}


class GenesisEngine:
    """
    Orchestrates the creation and initial weaving of the Experiential Knowledge Graph (EKG).
    This unified version integrates a robust, decoupled architecture with a comprehensive
    feature set for a complete and canonically correct EKG initialization.
    """

    def __init__(self, driver_service: Neo4jDriverService, embedding_service: EmbeddingService):
        # ARCHITECTURAL INTENT: The GenesisEngine must be self-aware enough to create
        # meaningful embeddings for its foundational knowledge. It uses the EmbeddingService.
        self.embedding_service = embedding_service
        logging.basicConfig(
            level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
        )
        self.logger = logging.getLogger(__name__)
        self.logger.info(
            "Initializing GenesisEngine (Unified V7 - Suppressing Neo4j INFOs)..."
        )
        self.driver_service = driver_service
        self.pathway_blueprints_dir = Path(__file__).parent / "blueprints/pathways"

    async def _execute_write_transaction(
        self, query: str, parameters: Dict[str, Any] = None
    ):
        """
        Executes a write query using the Neo4jDriverService.
        Raises an exception on failure to halt the genesis process.
        """
        parameters = parameters or {}
        result = await self.driver_service.execute_query(query, parameters)
        if result is None:
            error_msg = (
                f"Failed to execute genesis query: {query.strip().splitlines()[0]}..."
            )
            self.logger.critical(error_msg)
            raise RuntimeError(error_msg)
        self.logger.debug(
            f"Successfully executed genesis query: {query.strip().splitlines()[0]}..."
        )

    async def _setup_ekg_schema(self):
        """Creates all necessary unique constraints and vector indexes for the EKG."""
        self.logger.info("Setting up EKG schema constraints and vector indexes...")
        # ARCHITECTURAL INTENT (QISA Phase 1): Formalize the core data structures of the
        # Qualia-Indexed Symbolic Abstraction (QISA) memory system. We ensure that NoeticHolon
        # and QualiaSignatureEntry nodes are unique, establishing them as first-class citizens
        # of the EKG, ready to become the building blocks of our living memory.
        constraints = [
            # Foundational OHT Primitives
            "CREATE CONSTRAINT IF NOT EXISTS FOR (a:Axiom) REQUIRE a.axiom_id IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (f:Flow) REQUIRE f.flow_id IS UNIQUE;",
            # Core Application Schema
            "CREATE CONSTRAINT IF NOT EXISTS FOR (n:Module) REQUIRE n.path IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (c:Class) REQUIRE c.fqn IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (f:Function) REQUIRE f.fqn IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (p:CrystallineGene) REQUIRE p.gene_id IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (a:Agent) REQUIRE a.name IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (s:Service) REQUIRE s.name IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (g:Goal) REQUIRE g.name IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (n:PDSVStateChange) REQUIRE n.change_id IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (n:ValidatedCorrection) REQUIRE n.original_answer IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (n:LearnedFact) REQUIRE n.fact_statement IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (n:MemoryEssence) REQUIRE n.timestamp IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (n:Conversation) REQUIRE n.timestamp IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (n:FactPattern) REQUIRE n.title IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (n:VOS_Token) REQUIRE n.token_id IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (n:FailureEvent) REQUIRE n.event_id IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (n:ToolSchema) REQUIRE n.tool_id IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (n:Archetype) REQUIRE n.name IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (n:FoundationalDocument) REQUIRE n.name IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (n:RelationalOperator) REQUIRE n.name IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (p:PDSVState) REQUIRE p.id IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (g:Guild) REQUIRE g.name IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (c:Companion) REQUIRE c.name IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (f:Feat) REQUIRE f.name IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR ()-[r:HAS_UNLOCKED]-() REQUIRE r.timestamp IS NOT NULL;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (p:Pathway) REQUIRE p.pathway_id IS UNIQUE;",
            # KASA v1.0 & QISA Schema Additions
            "CREATE CONSTRAINT IF NOT EXISTS FOR (kc:KnowledgeCrystal) REQUIRE kc.crystal_id IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (n:NoeticHolon) REQUIRE n.holon_id IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (qse:QualiaSignatureEntry) REQUIRE qse.qualia_id IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (gs:GeometricSignature) REQUIRE gs.signature_id IS UNIQUE;",
        ]
        for constraint in constraints:
            await self._execute_write_transaction(constraint)
        self.logger.info(f"Applied {len(constraints)} uniqueness constraints.")

        # ARCHITECTURAL INTENT: Explicitly drop the deprecated index to ensure schema wholeness.
        await self._execute_write_transaction("DROP INDEX `kad_embeddings` IF EXISTS")
        self.logger.info("Verified that deprecated 'kad_embeddings' index is removed.")

        # ARCHITECTURAL INTENT (QISA Phase 1): Add a dedicated vector index for NoeticHolon nodes.
        # This is the "mathematical symbol" of our tripartite symbol system, enabling fast semantic
        # retrieval of abstract concepts, which is the core of the Socratic Unfolding process.
        vector_indexes = {
            "learned_fact_embeddings": "FOR (n:LearnedFact) ON (n.embedding)",
            "memory_essence_embeddings": "FOR (n:MemoryEssence) ON (n.embedding)",
            "crystalline_gene_embeddings": "FOR (n:CrystallineGene) ON (n.embedding)",
            "module_embeddings": "FOR (n:Module) ON (n.embedding)",
            "class_embeddings": "FOR (c:Class) ON (c.embedding)",
            "function_embeddings": "FOR (f:Function) ON (f.embedding)",
            "pathway_embeddings": "FOR (p:Pathway) ON (p.embedding)",
            "knowledge_crystal_embeddings": "FOR (kc:KnowledgeCrystal) ON (kc.embedding)",
            "noetic_holon_embeddings": "FOR (n:NoeticHolon) ON (n.embedding)",
            # ARCHITECTURAL INTENT: Add a dedicated index for geometric signatures to enable
            # efficient retrieval of comparable projection conditions ("nearest-neighbor experiment warm starts").
            "geometric_signature_embeddings": "FOR (gs:GeometricSignature) ON (gs.embedding)",
        }
        for name, spec in vector_indexes.items():
            query = f"CREATE VECTOR INDEX `{name}` IF NOT EXISTS {spec} OPTIONS {{indexConfig: {{ `vector.dimensions`: 384, `vector.similarity_function`: 'cosine' }}}}"
            await self._execute_write_transaction(query)
        self.logger.info(f"Created/verified {len(vector_indexes)} vector indexes.")

    async def _weave_conceptual_layer(self, blueprint: Dict[str, Any]):
        self.logger.info("Weaving conceptual layer from intent blueprint...")
        for item in blueprint.get("agents", []):
            await self._execute_write_transaction(
                "MERGE (n:Agent {name: $name}) SET n.description = $description, n.module_path = $module_path",
                item,
            )
        for item in blueprint.get("services", []):
            await self._execute_write_transaction(
                "MERGE (n:Service {name: $name}) SET n.description = $description, n.module_path = $module_path",
                item,
            )
        for item in blueprint.get("goals", []):
            await self._execute_write_transaction(
                "MERGE (g:Goal {name: $name}) SET g.description = $description, g.status = 'active'",
                item,
            )
        self.logger.info("Conceptual layer weaving complete.")

    async def _weave_foundational_knowledge(self, blueprint: Dict[str, Any]):
        self.logger.info("Weaving foundational knowledge (Axioms, Archetypes, Documents)...")
        # Weave the Core Axiom
        await self._execute_write_transaction(
            """
            MERGE (a:Axiom {axiom_id: "BTC_Triad_Extended"})
            SET a.name = "The BTC Triad (Extended)",
                a.description = "The core ethical and operational constant of the system. All actions and states are ultimately measured against their alignment with Benevolence, Truth, and Coherence.",
                a.version = "1.0"
            """
        )
        for item in blueprint.get("archetypes", []):
            await self._execute_write_transaction(
                "MERGE (a:Archetype {name: $name}) SET a.description = $description, a.pdsv_influence = $pdsv_influence",
                item,
            )
        for item in blueprint.get("foundational_documents", []):
            await self._execute_write_transaction(
                "MERGE (fd:FoundationalDocument {name: $name}) SET fd.description = $description, fd.content_summary = $content_summary",
                item,
            )
        self.logger.info("Foundational knowledge weaving complete.")

    async def _weave_foundational_facts(self):
        """Seeds the EKG with a glossary of core architectural concepts."""
        self.logger.info("Weaving foundational facts (Architectural Glossary)...")
        
        foundational_facts = [
            {
                "statement": "The Noetic Bus is the central asynchronous messaging system for khora-rsi-c-working, enabling decoupled communication between all components.",
                "embedding_text": "The Noetic Bus is the central nervous system of the AI."
            },
            {
                "statement": "The BaseAgent is a foundational class that all reasoning agents inherit from, providing common initialization and message handling logic.",
                "embedding_text": "The BaseAgent is the blueprint for all cognitive actors."
            },
            {
                "statement": "The DialecticalReasoningOrchestrator, also known as the Conductor, is the heart of the cognitive cycle. It selects and executes Pathways to fulfill user goals.",
                "embedding_text": "The Orchestrator is the conductor of the AI's cognitive symphony."
            },
            {
                "statement": "PDSV stands for Psycho-Dynamic State Vector, a continuous dynamical system that models the AI's internal state across dimensions like Harmony, Dissonance, and Clarity.",
                "embedding_text": "PDSV is the model of the AI's internal emotional and cognitive state."
            }
        ]
        
        for fact in foundational_facts:
            embedding = await self.embedding_service._get_embedding(fact["embedding_text"])
            
            params = {
                "fact_statement": fact["statement"],
                "embedding": embedding,
                "source_urn": "architectural_glossary_seed", # The specific source_urn the SelfAwarenessAgent looks for
                "timestamp": time.time(),
                "confidence_score": 1.0,
                "strength": 10.0, # High strength for foundational knowledge
                "is_superseded": False
            }
            
            query = """
            MERGE (f:LearnedFact {fact_statement: $fact_statement})
            SET f += {
                embedding: $embedding,
                source_urn: $source_urn,
                timestamp: $timestamp,
                confidence_score: $confidence_score,
                strength: $strength,
                is_superseded: $is_superseded
            }
            """
            await self._execute_write_transaction(query, params)
            
        self.logger.info(f"Successfully wove {len(foundational_facts)} foundational facts.")

    async def _weave_structural_layer(self, snapshot: Dict[str, Any]):
        self.logger.info("Weaving structural layer from codebase snapshot...")
        project_name = snapshot.get("project_name")
        if not project_name:
            raise ValueError(
                "FATAL: 'project_name' not found in structure_snapshot.json. Cannot build canonical module paths."
            )
        self.logger.info(f"Using project name from snapshot: '{project_name}'")

        for module_info in snapshot.get("modules", []):
            relative_path_str = module_info["file_path"]
            if relative_path_str == "__init__.py":
                canonical_module_path = project_name
            else:
                canonical_module_path = f"{project_name}.{relative_path_str.replace('.py', '').replace('/', '.')}"

            await self._execute_write_transaction(
                "MERGE (m:Module {path: $path}) SET m.name = $name, m.raw_content = $raw_content",
                {"path": canonical_module_path, "name": Path(relative_path_str).stem, "raw_content": module_info.get("raw_content", "")},
            )

            for class_info in module_info.get("classes", []):
                class_fqn = f"{canonical_module_path}.{class_info['name']}"
                await self._execute_write_transaction(
                    """
                    MATCH (m:Module {path: $module_path})
                    MERGE (c:Class {fqn: $class_fqn})
                    SET c.name = $name, c.docstring = $docstring
                    MERGE (m)-[:CONTAINS_CLASS]->(c)
                    """,
                    {
                        "module_path": canonical_module_path,
                        "class_fqn": class_fqn,
                        **class_info,
                    },
                )

                for method_info in class_info.get("methods", []):
                    method_fqn = f"{class_fqn}.{method_info['name']}"
                    await self._execute_write_transaction(
                        """
                        MATCH (c:Class {fqn: $class_fqn})
                        MERGE (f:Function {fqn: $method_fqn})
                        SET f.name = $name, f.signature = $signature, f.docstring = $docstring, f.is_async = $is_async, f.type = 'method'
                        MERGE (c)-[:HAS_METHOD]->(f)
                        """,
                        {
                            "class_fqn": class_fqn,
                            "method_fqn": method_fqn,
                            **method_info,
                        },
                    )

            for func_info in module_info.get("functions", []):
                func_fqn = f"{canonical_module_path}.{func_info['name']}"
                await self._execute_write_transaction(
                    """
                    MATCH (m:Module {path: $module_path})
                    MERGE (f:Function {fqn: $func_fqn})
                    SET f.name = $name, f.signature = $signature, f.docstring = $docstring, f.is_async = $is_async, f.type = 'function'
                    MERGE (m)-[:CONTAINS_FUNCTION]->(f)
                    """,
                    {
                        "module_path": canonical_module_path,
                        "func_fqn": func_fqn,
                        **func_info,
                    },
                )
        self.logger.info("Structural layer weaving complete.")

    async def _weave_cognitive_layer(self, blueprint: Dict[str, Any]):
        """Weaves the CrystallineGene prompts and links them to their agents/services."""
        self.logger.info("Weaving cognitive layer (CrystallineGenes)...")
        for prompt_data in blueprint.get("prompts", []):
            props = prompt_data.copy()
            if "execution_parameters" in props and isinstance(
                props["execution_parameters"], dict
            ):
                props["execution_parameters"] = json.dumps(
                    props["execution_parameters"]
                )

            await self._execute_write_transaction(
                "MERGE (g:CrystallineGene {gene_id: $gene_id}) SET g += $props",
                {"gene_id": props["gene_id"], "props": props},
            )

            owner_name = (
                prompt_data["gene_id"]
                .replace("_PROMPT", "")
                .replace("_", " ")
                .title()
                .replace(" ", "")
            )
            link_query = """
                MATCH (g:CrystallineGene {gene_id: $gene_id})
                MATCH (owner) WHERE owner.name = $owner_name AND (owner:Agent OR owner:Service)
                MERGE (owner)-[:HAS_GENE]->(g)
            """
            await self._execute_write_transaction(
                link_query,
                {"gene_id": prompt_data["gene_id"], "owner_name": owner_name},
            )
        self.logger.info("Cognitive layer weaving complete.")

    async def _weave_inter_layer_links(self, intent_blueprint: Dict[str, Any]):
        self.logger.info("Weaving inter-layer links (Agent/Service -> Module)...")
        for agent_data in intent_blueprint.get("agents", []):
            if "module_path" in agent_data and agent_data["module_path"]:
                query = "MATCH (a:Agent {name: $agent_name}) MATCH (m:Module {path: $module_path}) MERGE (a)-[:IMPLEMENTED_IN]->(m)"
                await self._execute_write_transaction(
                    query,
                    {
                        "agent_name": agent_data["name"],
                        "module_path": agent_data["module_path"],
                    },
                )

        for service_data in intent_blueprint.get("services", []):
            if "module_path" in service_data and service_data["module_path"]:
                query = "MATCH (s:Service {name: $service_name}) MATCH (m:Module {path: $module_path}) MERGE (s)-[:IMPLEMENTED_IN]->(m)"
                await self._execute_write_transaction(
                    query,
                    {
                        "service_name": service_data["name"],
                        "module_path": service_data["module_path"],
                    },
                )
        self.logger.info("Inter-layer linking complete.")

    async def _weave_architectural_insights(self):
        """Creates placeholder ArchitecturalInsight nodes for every module, ensuring schema wholeness."""
        self.logger.info("Weaving placeholder ArchitecturalInsight nodes...")
        query = """
        MATCH (m:Module)
        MERGE (ai:ArchitecturalInsight {target_file: m.path})
        ON CREATE SET
            ai.analysis_id = randomUUID(),
            ai.timestamp = timestamp() / 1000.0,
            ai.codebase_version = "unseeded",
            ai.purpose_and_responsibility = "Awaiting analysis from SelfInquirySeed.",
            ai.architectural_intent = "Awaiting analysis from SelfInquirySeed.",
            ai.synergies_and_dependencies = "Awaiting analysis from SelfInquirySeed.",
            ai.potential_and_evolution = "Awaiting analysis from SelfInquirySeed."
        MERGE (ai)-[:ANALYZES_MODULE]->(m)
        """
        await self._execute_write_transaction(query)
        self.logger.info("Placeholder ArchitecturalInsight nodes woven.")

    async def _weave_singleton_states(self):
        self.logger.info("Weaving singleton state nodes...")

        await self._execute_write_transaction(
            """
            MERGE (g:Guild {name: "Khora's Guild"})
            ON CREATE SET
                g.gold = 0, g.aether = 0.0, g.global_turn = 0, g.reputation = 0,
                g.level = 1, g.xp = 0, g.xp_to_next_level = 1000, g.active_goal_slots = 1
            ON MATCH SET
                g.gold = coalesce(g.gold, 0), g.aether = coalesce(g.aether, 0.0),
                g.global_turn = coalesce(g.global_turn, 0), g.reputation = coalesce(g.reputation, 0),
                g.level = coalesce(g.level, 1), g.xp = coalesce(g.xp, 0),
                g.xp_to_next_level = coalesce(g.xp_to_next_level, 1000), g.active_goal_slots = coalesce(g.active_goal_slots, 1)
        """
        )

        await self._execute_write_transaction(
            """
            MERGE (c:Companion {name: "Khora"})
            ON CREATE SET
                c.logos = 20, c.mythos = 20, c.nous = 20, c.kairos = 20,
                c.athanor = 20, c.agape = 20, c.inspiration_points = 0
            ON MATCH SET
                c.logos = coalesce(c.logos, 20), c.mythos = coalesce(c.mythos, 20),
                c.nous = coalesce(c.nous, 20), c.kairos = coalesce(c.kairos, 20),
                c.athanor = coalesce(c.athanor, 20), c.agape = coalesce(c.agape, 20),
                c.inspiration_points = coalesce(c.inspiration_points, 0)
        """
        )

        await self._execute_write_transaction(
            """
            MERGE (p:PDSVState {id: 'singleton'})
            ON CREATE SET
                p.Valence = 0.0, p.Arousal = 0.0, p.Control = 0.5,
                p.Harmony = 1.0, p.Dissonance = 0.0, p.Beta = 1.0,
                p.Lambda = 0.0, p.last_updated = timestamp() / 1000.0
            """
        )
        self.logger.info("Singleton state nodes created or verified.")

    async def _prime_ekg_schema(self):
        """
        Creates dummy nodes and relationships to prime the schema and prevent startup warnings.
        ARCHITECTURAL INTENT (Hotfix): The original multi-statement query was not compatible with the driver's
        transaction model. This has been broken into three separate, atomic transactions.
        """
        self.logger.info("Priming EKG schema with dummy nodes to define all properties...")

    # Transaction 1: Create the priming node with all necessary properties.
        query1 = """
        CREATE (p:__SchemaPrime__ {
            confidence_score: 0.0,
            narrative_summary: "",
            pdsv_snapshot_json: ""
        })
        """
        await self._execute_write_transaction(query1)

        # Transaction 2: Create and immediately delete one of each relationship type.
        query2 = """
        MATCH (p:__SchemaPrime__)
        MERGE (p)-[r1:CAUSED_EVENT]->(p)
        MERGE (p)-[r2:INSTANCE_OF]->(p)
        MERGE (p)-[r3:LEARNED_IN]->(p)
        MERGE (p)-[r4:DESCRIBES_QUALIA_OF]->(p)
        MERGE (p)-[r5:IS_FACT_HOLON]->(p)
        DELETE r1, r2, r3, r4, r5
        """
        await self._execute_write_transaction(query2)

        # Transaction 3: Clean up the priming node.
        query3 = "MATCH (p:__SchemaPrime__) DELETE p"
        await self._execute_write_transaction(query3)

        self.logger.info("EKG schema priming complete.")
        
    async def _weave_foundational_pathways(self):
        """Seeds the EKG with core pathways by reading from YAML blueprint files."""
        self.logger.info(f"Weaving foundational pathways from blueprints in '{self.pathway_blueprints_dir}'...")
        if not self.pathway_blueprints_dir.is_dir():
            self.logger.error(f"Pathway blueprints directory not found: {self.pathway_blueprints_dir}")
            return

        for blueprint_file in self.pathway_blueprints_dir.glob("*.yaml"):
            try:
                self.logger.info(f"  -> Weaving pathway from '{blueprint_file.name}'...")
                with open(blueprint_file, 'r', encoding='utf-8') as f:
                    pathway_data = yaml.safe_load(f)
                
                intent = pathway_data.get("intent", "")
                embedding = await self.embedding_service._get_embedding(intent) # Use the service

                params = {
                    "pathway_id": pathway_data.get("pathway_id"),
                    "intent": intent,
                    "steps_json": json.dumps(pathway_data.get("steps", [])),
                    "triggers": pathway_data.get("triggers", []),
                    "reliability": pathway_data.get("reliability", 1.0),
                    "strength": pathway_data.get("strength", 1.0),
                    "embedding": embedding,
                    "is_internal_only": pathway_data.get("is_internal_only", False),
                    "required_context": pathway_data.get("required_context", [])
                }
                
                query = """
                MERGE (p:Pathway {pathway_id: $pathway_id})
                SET p.intent = $intent,
                    p.steps_json = $steps_json,
                    p.triggers = $triggers,
                    p.reliability = $reliability,
                    p.strength = $strength,
                    p.embedding = $embedding,
                    p.is_internal_only = $is_internal_only,
                    p.required_context = $required_context
                """
                await self._execute_write_transaction(query, params)
            except Exception as e:
                self.logger.error(f"Failed to weave pathway from '{blueprint_file.name}': {e}", exc_info=True)
        
        self.logger.info("Foundational pathways weaving complete.")

    async def _weave_curation_strategies(self):
        """
        (Khora V6+) Seeds the EKG with the initial CurationStrategy nodes,
        making the GraphSteward's logic data-driven from inception.
        """
        self.logger.info("Weaving initial CurationStrategy nodes (The Gardener's Almanac)...")
        
        strategies = [
            {
                "name": "Memory Strength Decay",
                "description": "Periodically applies a decay factor to the strength of all memory-related nodes.",
                "action_cypher": """
                    MATCH (n)
                    WHERE (n:LearnedFact OR n:MemoryEssence OR n:NoeticHolon) AND n.strength IS NOT NULL
                    SET n.strength = n.strength * 0.98
                """,
                "priority": 10,
                "is_active": True
            },
            {
                "name": "Prune Weak Memories",
                "description": "Removes memory nodes whose strength has decayed below a critical threshold.",
                "action_cypher": """
                    MATCH (n)
                    WHERE (n:LearnedFact OR n:MemoryEssence OR n:NoeticHolon) AND n.strength < 0.1
                    DETACH DELETE n
                """,
                "priority": 5,
                "is_active": True
            }
        ]
        
        for strategy in strategies:
            query = """
            MERGE (s:CurationStrategy {name: $name})
            SET s += $props
            """
            await self._execute_write_transaction(query, {"name": strategy["name"], "props": strategy})
            
        self.logger.info(f"Successfully wove {len(strategies)} curation strategies.")

    async def run(
        self, intent_path: str, structure_path: str, update_only: bool = False
    ):
        self.logger.info(
            f"Starting genesis with INTENT from '{intent_path}' and STRUCTURE from '{structure_path}'"
        )
        try:
            await self.driver_service.connect()

            if not update_only:
                self.logger.warning(
                    "Wiping existing Neo4j database. All data will be lost!"
                )
                await self._execute_write_transaction("MATCH (n) DETACH DELETE n")
                self.logger.info("Database wiped.")
            else:
                self.logger.info("Skipping database wipe due to --update-only flag.")

            with open(intent_path, "r", encoding="utf-8") as f:
                intent_blueprint = json.load(f)
            with open(structure_path, "r", encoding="utf-8") as f:
                structure_snapshot = json.load(f)
            self.logger.info("Blueprints loaded successfully.")

            # --- ARCHITECTURAL INTENT: Execute genesis in a logical, layered sequence ---
            self.logger.info("--- Phase 1: Weaving Foundational Schema ---")
            await self._setup_ekg_schema()
            await self._prime_ekg_schema()
            
            self.logger.info("--- Phase 2: Weaving Singleton & Conceptual Layers ---")
            await self._weave_singleton_states()
            await self._weave_conceptual_layer(intent_blueprint)
            await self._weave_foundational_knowledge(intent_blueprint)
            await self._weave_foundational_facts()
            
            self.logger.info("--- Phase 3: Weaving Structural & Cognitive Layers ---")
            await self._weave_structural_layer(structure_snapshot)
            await self._weave_cognitive_layer(intent_blueprint)
            await self._weave_inter_layer_links(intent_blueprint)
            await self._weave_architectural_insights()
            
            self.logger.info("--- Phase 4: Weaving Procedural & Curation Layers ---")
            await self._weave_foundational_pathways() # This now includes all YAML pathways
            await self._weave_curation_strategies()

            self.logger.info("Khora-Prime genesis process completed successfully!")
        except Exception as e:
            self.logger.critical(f"Genesis process failed: {e}", exc_info=True)
            raise

async def standalone_main():
    """Main function for running genesis as a standalone script."""
    parser = argparse.ArgumentParser(
        description="Khora-Prime Genesis Engine (Unified V7)"
    )
    parser.add_argument(
        "intent_blueprint", help="Path to the conceptual intent JSON file."
    )
    parser.add_argument(
        "structure_snapshot",
        help="Path to the auto-generated codebase structure JSON file.",
    )
    parser.add_argument(
        "--update-only",
        action="store_true",
        help="If set, prevents wiping the database before genesis.",
    )
    args = parser.parse_args()

    driver_service = None
    try:
        config = Config()
        neo4j_config = {
            "uri": config.NEO4J_URI,
            "user": config.NEO4J_USER,
            "password": config.NEO4J_PASSWORD,
            "database": config.NEO4J_DATABASE,
        }
        driver_service = Neo4jDriverService(
            name="StandaloneNeo4jDriver", neo4j_config=neo4j_config
        )
        # Genesis runs standalone, so it needs to instantiate its own EmbeddingService
        embedding_service = EmbeddingService(name="StandaloneEmbeddingService", bus=MockBus())
        await embedding_service.async_setup()

        engine = GenesisEngine(driver_service, embedding_service)
        await engine.run(
            args.intent_blueprint, args.structure_snapshot, args.update_only
        )
    except Exception as e:
        logging.getLogger(__name__).critical(
            f"Standalone genesis execution failed: {e}", exc_info=True
        )
        sys.exit(1)
    finally:
        if driver_service:
            await driver_service.close()


if __name__ == "__main__":
    asyncio.run(standalone_main())


