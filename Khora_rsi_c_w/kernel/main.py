# khora_rsi_c_working/kernel/main.py
import asyncio
import logging
import sys
import yaml
import importlib
from pathlib import Path
from dotenv import load_dotenv
import os
import time
from typing import Optional, List, Dict, Any
import inspect
import re

# Core components
from kernel.core.noetic_bus import NoeticBus
from kernel.core.chimera_model_service import ChimeraModelService
from kernel.core.execution_agent import ExecutionAgent

# The new top-level orchestrator
from kernel.orchestrator.dialectical_reasoning_orchestrator import DialecticalReasoningOrchestrator

CATALYST_UI_NAME = "CatalystUI"

class CatalystInterface:
    """
    Encapsulates the state and logic for the interactive user session.
    This provides a robust, object-oriented way to manage session-level state.
    """

    def __init__(
        self,
        bus: NoeticBus,
        orchestrator: DialecticalReasoningOrchestrator,
        journal_path: Path,
        workshop_dir: Path,
        input_queue: asyncio.Queue,
    ):
        self.bus = bus
        self.orchestrator = orchestrator
        self.journal_path = journal_path
        self.workshop_dir = workshop_dir
        self.input_queue = input_queue

    async def run(self):
        """Handles the interactive command-line interface for the Catalyst."""
        logging.info("khora-rsi-c-working Kernel is ready. Entering Catalyst mode.")
        print("\n--- khora-rsi-c-working Catalyst Interface ---")
        print("You are now in conversation with Khora.")
        print("Your input is a direct goal for the Conductor to achieve using its learned skills (Pathways).")
        print("If no skill exists, it will attempt to create one.")
        print("Type '/exit' to shut down the Kernel.")

        try:
            while True:
                user_input = await self.input_queue.get()
                if not user_input.strip():
                    continue
                
                if user_input.lower().strip() in ["/exit", "/quit"]:
                    logging.info("Shutdown command received from Catalyst.")
                    break

                if user_input.lower().strip() == "/loop":
                    logging.info("Autonomous loop command received from Catalyst.")
                    print("[INFO] Initiating the canonical, high-reliability geometric discovery pathway. Khora will now work independently. Check journal.txt for progress.")
                    # ARCHITECTURAL UNIFICATION: The manual /loop command now fires the same, reliable, static pathway
                    # as the automatic turn-based trigger. This resolves the duality of control.
                    asyncio.create_task(
                         self.bus.send_message(
                            sender=CATALYST_UI_NAME,
                            recipient="DialecticalReasoningOrchestrator",
                            message_type="TRIGGER_AUTONOMIC_PATHWAY",
                            payload_data={"pathway_id": "autonomic_pathway_geometric_discovery"}
                        )
                    )
                    continue

                # ARCHITECTURAL INTENT: Create a single, authoritative temporal record for this entire cognitive event.
                # This object will be passed through the entire call chain to ensure all components (memory, logs, etc.)
                # share the same timestamp and turn counts, enabling true sequential metadata analysis.
                reality_stats_response = await self.bus.send_request_and_wait(
                    sender=CATALYST_UI_NAME,
                    recipient="RealityEngine",
                    message_type="INVOKE_REQUEST",
                    payload_data={"operation": "get_stats"},
                    timeout=5
                )
                temporal_data = {
                    "session_turn": reality_stats_response.get("session_turn", 0),
                    "global_turn": reality_stats_response.get("global_turn", 0),
                    "timestamp": time.time(),
                }

                # --- Autonomic System Triggers based on the unified temporal data ---
                # The GraphStewardService now handles periodic maintenance out-of-band.
                # This trigger is now located in the _graph_steward_cycle task.
                
                # ARCHITECTURAL INTENT: This trigger now fires the canonical "Golden Ticket" research pathway.
                # The redundant second block is removed.
                if temporal_data["global_turn"] > 0 and temporal_data["global_turn"] % 50 == 0:
                    logging.info(f"Global turn {temporal_data['global_turn']} reached. Triggering AUTONOMIC GEOMETRIC DISCOVERY pathway.")
                    asyncio.create_task(
                        self.bus.send_message(
                            sender=CATALYST_UI_NAME, recipient="DialecticalReasoningOrchestrator",
                            message_type="TRIGGER_AUTONOMIC_PATHWAY",
                            payload_data={"pathway_id": "autonomic_pathway_geometric_discovery"}
                        )
                    )

                # --- Context Gathering for the current turn ---
                last_turn_context_response = await self.bus.send_request_and_wait(
                    sender=CATALYST_UI_NAME,
                    recipient="ConversationManager",
                    message_type="INVOKE_REQUEST",
                    payload_data={"operation": "get_context"},
                    timeout=5
                )
                previous_turn_context = last_turn_context_response.get("context", "No previous context available.")

                # --- Dispatch to Orchestrator with the unified temporal data ---
                response_from_orchestrator = await self.bus.send_request_and_wait(
                    sender=CATALYST_UI_NAME,
                    recipient="DialecticalReasoningOrchestrator",
                    message_type="CATALYST_INPUT_RECEIVED",
                    payload_data={
                        "user_prompt": user_input,
                        "temporal_data": temporal_data, # Pass the unified object
                        "previous_turn_context": previous_turn_context
                    },
                    timeout=600,
                )

                print("\n--- Khora Responds ---")
                if response_from_orchestrator:
                    response_text = response_from_orchestrator.get("response") or response_from_orchestrator.get("message")
                    print(response_text or "[Khora processed the command without a textual response.]")
                else:
                    print("[ERROR]: No response received from the Orchestrator.")
                print("----------------------")

        finally:
            pass

async def _read_stdin_async(input_queue: asyncio.Queue):
    loop = asyncio.get_running_loop()
    while True:
        try:
            line = await loop.run_in_executor(None, sys.stdin.readline)
            if line:
                await input_queue.put(line.strip())
            else:
                break
        except asyncio.CancelledError:
            break
        except Exception as e:
            logging.error(f"Error reading from stdin: {e}", exc_info=True)
            break

async def _pdsv_heartbeat(bus: NoeticBus, interval_seconds: int = 5):
    logging.info(f"PDSV Heartbeat started. Ticking every {interval_seconds} seconds.")
    while True:
        try:
            await asyncio.sleep(interval_seconds)
            await bus.send_message(
                sender="SystemHeartbeat",
                recipient="PDSVManager",
                message_type="INVOKE_REQUEST",
                payload_data={"operation": "tick", "dt": interval_seconds}
            )
        except asyncio.CancelledError:
            logging.info("PDSV Heartbeat task stopping.")
            break
        except Exception as e:
            logging.error(f"Error in PDSV Heartbeat: {e}", exc_info=True)

def _get_module_path(class_name: str, component_type: str) -> str:
    """
    Infers the module path from the class name and component type.
    This version explicitly handles known nested subdirectories for robustness.
    """
    s1 = re.sub('(.)([A-Z][a-z]+)', r'\1_\2', class_name)
    snake_case_name = re.sub('([a-z0-9])([A-Z])', r'\1_\2', s1).lower()

    # Explicit mappings for nested subdirectories
    if component_type == "agents":
        if class_name in ["FactProcessor", "MemoryConsolidator", "EventRecorder"]:
            return f"kernel.agents.memory.{snake_case_name}"
    elif component_type == "services":
        if class_name in ["RealityEngine", "ArborSystem", "RewardCalculator"]:
            return f"kernel.services.reality.{snake_case_name}"
        # Add other service subdirectories here if they emerge
    # Default case for components directly under kernel.agents or kernel.services
    # or other top-level component_type directories (like orchestrator, core)
    return f"kernel.{component_type}.{snake_case_name}"

async def _instantiate_from_config(config: Dict[str, Any], bus: NoeticBus, dependencies: Dict[str, Any]) -> Any:
    """Dynamically imports and instantiates a component from its config, matching constructor arguments."""
    class_name = config["class"]
    component_type = dependencies["component_type"]
    module_path = _get_module_path(class_name, component_type)

    try:
        module = importlib.import_module(module_path)
        component_class = getattr(module, class_name)
    except (ImportError, AttributeError) as e:
        logging.critical(f"Could not load component '{class_name}' from '{module_path}': {e}", exc_info=True)
        raise

    # NEW LOGIC: Dynamically inspect the constructor signature
    sig = inspect.signature(component_class.__init__)
    constructor_args = {}

    for param_name, param in sig.parameters.items():
        if param_name == 'self':
            continue # Skip 'self' parameter

        # Prioritize direct matches from dependencies or config
        if param_name in dependencies:
            constructor_args[param_name] = dependencies[param_name]
        elif param_name == 'name' and 'name' in config:
            constructor_args['name'] = config['name']
        elif param_name == 'gene_id' and 'gene_id' in config:
            constructor_args['gene_id'] = config['gene_id']
        elif param_name == 'bus': # 'bus' is a core dependency for almost all components
            constructor_args['bus'] = bus
        # Handle specific cases that might not be in generic dependencies or config
        elif param_name == 'embedding_service': # NEW: Inject EmbeddingService
            constructor_args['embedding_service'] = dependencies['embedding_service']
        elif class_name == "KhoraPersonaAgent" and param_name == "workshop_dir":
            constructor_args["workshop_dir"] = dependencies["workshop_dir"]
        elif class_name == "EKGInteractionService" and param_name == "neo4j_driver_service":
            constructor_args["neo4j_driver_service"] = dependencies["neo4j_driver_service"]
        elif class_name == "RealityEngine" and param_name == "reward_calculator":
            constructor_args["reward_calculator"] = dependencies["reward_calculator"]
        elif class_name == "ExecutionAgent" and param_name == "kernel_dir":
            constructor_args["kernel_dir"] = dependencies["kernel_dir"]
        elif class_name == "ExecutionAgent" and param_name == "workshop_dir":
            constructor_args["workshop_dir"] = dependencies["workshop_dir"]
        elif class_name == "DialecticalReasoningOrchestrator" and param_name == "kernel_dir":
            constructor_args["kernel_dir"] = dependencies["kernel_dir"]
        elif class_name == "DialecticalReasoningOrchestrator" and param_name == "workshop_dir":
            constructor_args["workshop_dir"] = dependencies["workshop_dir"]
        # Add more specific dependency injections here if needed for other classes

        elif param.default is inspect.Parameter.empty:
            # If a parameter is still missing and has no default value, it's a critical error
            logging.critical(f"Missing required argument '{param_name}' for {class_name} constructor. Available: {list(constructor_args.keys())}, Dependencies: {list(dependencies.keys())}")
            raise ValueError(f"Missing required argument '{param_name}' for {class_name} constructor.")

    instance = component_class(**constructor_args)
    if hasattr(instance, "async_setup"):
        await instance.async_setup()
    
    return instance

async def main():
    # --- Logging Setup ---
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    log_file_path = Path("workshop/kernel.log")
    log_file_path.parent.mkdir(exist_ok=True)
    file_handler = logging.FileHandler(log_file_path, mode='w', encoding='utf-8')
    file_formatter = logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    file_handler.setFormatter(file_formatter)
    root_logger.addHandler(file_handler)
    console_handler = logging.StreamHandler(sys.stdout)
    console_formatter = logging.Formatter("[%(levelname)s] %(message)s")
    console_handler.setFormatter(console_formatter)
    console_handler.setLevel(logging.WARNING)
    root_logger.addHandler(console_handler)
    logging.getLogger("neo4j").setLevel(logging.WARNING)
    # CRITICAL FIX: Suppress the noisy progress bar from the sentence-transformers library
    logging.getLogger("sentence_transformers").setLevel(logging.WARNING)
    
    load_dotenv()

    project_root = Path(__file__).resolve().parents[1]
    kernel_dir = project_root / "kernel"
    workshop_dir = project_root / "workshop"
    config_path = kernel_dir / "config.yaml"

    workshop_dir.mkdir(exist_ok=True)
    
    bus = None
    neo4j_driver_service = None
    stdin_reader_task = None
    pdsv_heartbeat_task = None
    
    try:
        # --- Load Configuration ---
        with open(config_path, 'r', encoding='utf-8') as f:
            system_config = yaml.safe_load(f)

        # --- Core Infrastructure ---
        bus = NoeticBus()
        bus.start()
        
        # ARCHITECTURAL INTENT: Initialize the component map BEFORE adding any components to it.
        # This resolves the critical UnboundLocalError on startup.
        all_components_map = {}

        from kernel.services.graph_steward_service import GraphStewardService
        graph_steward = GraphStewardService(name="GraphStewardService", bus=bus)
        all_components_map["GraphStewardService"] = graph_steward

        from kernel.core.arithmetic_kernel import set_kernel_bus
        set_kernel_bus(bus)
        
        # Manually instantiate non-configurable core components
        from kernel.services.neo4j_driver_service import Neo4jDriverService
        neo4j_config = {"uri": os.environ.get("NEO4J_URI"), "user": os.environ.get("NEO4J_USER"), "password": os.environ.get("NEO4J_PASSWORD"), "database": os.environ.get("NEO4J_DATABASE", "neo4j")}
        neo4j_driver_service = Neo4jDriverService(name="Neo4jDriverService", neo4j_config=neo4j_config)
        await neo4j_driver_service.connect()
        
        chimera_service = ChimeraModelService(bus=bus)
        execution_agent = ExecutionAgent(name="ExecutionAgent", bus=bus, kernel_dir=kernel_dir, workshop_dir=workshop_dir)
        
        # --- Dynamic Component Loading from Config ---
        all_components_map = {
            "ChimeraModelService": chimera_service,
            "ExecutionAgent": execution_agent
        }
        
        # Manually instantiate core services that are not in config.yaml and add to the map
        from kernel.services.graph_steward_service import GraphStewardService
        graph_steward = GraphStewardService(name="GraphStewardService", bus=bus)
        all_components_map["GraphStewardService"] = graph_steward

        # Prepare the master dependency dictionary for dynamic instantiation
        dependencies = {
            "bus": bus,
            "workshop_dir": workshop_dir,
            "kernel_dir": kernel_dir,
            "neo4j_driver_service": neo4j_driver_service,
            # Add all manually instantiated components to dependencies for others to use
            "ChimeraModelService": chimera_service,
            "ExecutionAgent": execution_agent,
            "GraphStewardService": graph_steward
        }
        
        logging.info("--- Dynamically loading SERVICES from config.yaml ---")
        dependencies["component_type"] = "services"
        for service_config in system_config.get("services", []):
            if service_config['class'] == 'RewardCalculator': # Handle dependency
                from kernel.services.reality.reward_calculator import RewardCalculator
                reward_calc_instance = RewardCalculator(name="RewardCalculator", bus=bus)
                all_components_map["RewardCalculator"] = reward_calc_instance
                dependencies["reward_calculator"] = reward_calc_instance
                continue
            
            # Skip services that are manually instantiated
            if service_config['class'] in ["ChimeraModelService", "ExecutionAgent", "Neo4jDriverService"]:
                continue

            instance = await _instantiate_from_config(service_config, bus, dependencies)
            all_components_map[service_config["name"]] = instance
            
            # CRITICAL FIX: Add the newly created service to the dependencies dictionary
            # This makes it available for other components (like agents) to use.
            if service_config['class'] == 'EmbeddingService':
                dependencies['embedding_service'] = instance

        logging.info("--- Dynamically loading AGENTS from config.yaml ---")
        dependencies["component_type"] = "agents"
        for agent_config in system_config.get("agents", []):
            instance = await _instantiate_from_config(agent_config, bus, dependencies)
            all_components_map[agent_config["name"]] = instance

        # --- Top-Level Orchestrator ---
        orchestrator = DialecticalReasoningOrchestrator(
            name="DialecticalReasoningOrchestrator", bus=bus, kernel_dir=kernel_dir, workshop_dir=workshop_dir,
            embedding_service=all_components_map["EmbeddingService"] # Inject dependency
        )
        all_components_map["DialecticalReasoningOrchestrator"] = orchestrator # Add orchestrator to map
        orchestrator.set_agent_references({"EKGInteractionService": all_components_map["EKGInteractionService"]})
        
        # --- State Synchronization ---
        logging.info("--- Centralized State Synchronization: Loading core state from EKG ---")
        await asyncio.gather(
            all_components_map["RealityEngine"].sync_from_ekg(),
            all_components_map["PersonaManager"].sync_from_ekg(),
            all_components_map["ArborSystem"].sync_from_ekg(),
            all_components_map["PDSVManager"].sync_from_ekg()
        )
        logging.info("--- Centralized State Synchronization Complete ---")

        # --- Start Catalyst Interface & Background Tasks ---
        input_queue = asyncio.Queue()
        stdin_reader_task = asyncio.create_task(_read_stdin_async(input_queue))
        pdsv_heartbeat_task = asyncio.create_task(_pdsv_heartbeat(bus, interval_seconds=5))
        
        catalyst_interface = CatalystInterface(
            bus=bus, orchestrator=orchestrator, journal_path=workshop_dir / "journal.txt",
            workshop_dir=workshop_dir, input_queue=input_queue
        )
        
        logging.info("All Kernel components instantiated and NoeticBus started.")
        await catalyst_interface.run()

    except Exception as e:
        logging.critical(f"A critical error occurred during Kernel initialization: {e}", exc_info=True)
        sys.exit(1)
    finally:
        logging.info("Initiating graceful shutdown...")
        if stdin_reader_task: stdin_reader_task.cancel()
        if pdsv_heartbeat_task: pdsv_heartbeat_task.cancel()
        if neo4j_driver_service: await neo4j_driver_service.close()
        if bus: await bus.stop()
        await asyncio.sleep(0.1)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logging.info("Application terminated by user.")

# Add this new function at the top level of main.py
async def _graph_steward_cycle(bus: NoeticBus, interval_seconds: int = 300):
    """Triggers the GraphStewardService to perform its maintenance tasks."""
    # Wait a bit on startup before the first run
    await asyncio.sleep(60)
    logging.info(f"Graph Steward cycle started. Running every {interval_seconds} seconds.")
    while True:
        try:
            await asyncio.sleep(interval_seconds)
            logging.info("Triggering GraphStewardService maintenance cycle.")
            await bus.send_message(
                sender="SystemClock",
                recipient="GraphStewardService",
                message_type="INVOKE_REQUEST",
                payload_data={"operation": "perform_maintenance"}
            )
        except asyncio.CancelledError:
            logging.info("Graph Steward cycle stopping.")
            break
        except Exception as e:
            logging.error(f"Error in Graph Steward cycle: {e}", exc_info=True)

# Inside the main() function's try block, before the CatalystInterface is run:
        pdsv_heartbeat_task = asyncio.create_task(_pdsv_heartbeat(bus, interval_seconds=5))
        graph_steward_task = asyncio.create_task(_graph_steward_cycle(bus, interval_seconds=300)) # 5 minutes

# Inside the main() function's finally block:
        if pdsv_heartbeat_task: pdsv_heartbeat_task.cancel()
        if graph_steward_task: graph_steward_task.cancel()