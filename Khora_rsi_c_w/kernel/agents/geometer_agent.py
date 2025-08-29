# kernel/agents/geometer_agent.py
import json
import logging
from typing import Any, Dict, List
import time
import networkx as nx
from node2vec import Node2Vec
import numpy as np
from scipy.sparse import csgraph
import asyncio

# Qiskit imports for quantum simulation
# ARCHITECTURAL INTENT: Update Qiskit imports to be compatible with qiskit v1.0+.
# The NumPyEigensolver is part of the separate `qiskit_algorithms` package, which
# must now be explicitly installed and imported from. This resolves the ModuleNotFoundError.
from qiskit.quantum_info import SparsePauliOp
from qiskit_algorithms.eigensolvers import NumPyEigensolver

from .base_agent import BaseAgent

class GeometerAgent(BaseAgent):
    """
    A specialized agent for geometric inference and quantum simulation. It acts as
    Khora's primary research faculty for investigating the fundamental structure
    of her own memory and knowledge.
    """

    def __init__(self, name: str, bus: Any, gene_id: str):
        super().__init__(name, bus, gene_id)
        self.logger.info(f"[{self.name}] Initialized as the Geometric Inference faculty.")

    async def _reconstruct_geometry(self, edge_list: list) -> Dict[str, Any]:
        """
        Takes the topological data (edge list) of the Noetic Atlas and reconstructs a
        geometric representation using the Node2Vec graph embedding algorithm.
        """
        self.logger.info(f"[Geometer] Received {len(edge_list)} topological edges for reconstruction.")
        
        if not edge_list:
            self.logger.info("[Geometer] No topological data provided to analyze. Concluding research cycle.")
            return {
                "status": "SUCCESS",
                "message": "No topological data was found in the EKG to analyze in this cycle."
            }

        # --- In-Process Reconstruction using Node2Vec ---
        try:
            # Step 1: Build the graph in memory using networkx
            self.logger.info(" -> Building in-memory graph from edge list...")
            G = nx.Graph()
            for edge in edge_list:
                G.add_edge(edge['source'], edge['target'], weight=edge.get('weight', 1.0))

            # Step 2: Configure and run the Node2Vec algorithm
            self.logger.info(" -> Configuring and running Node2Vec embedding...")
            # Parameters can be tuned. These are reasonable defaults.
            node2vec_params = {'dimensions': 64, 'walk_length': 30, 'num_walks': 200, 'workers': 4}
            node2vec = Node2Vec(G, **node2vec_params)
            
            # This is a blocking, CPU-intensive call, so we run it in an executor.
            self.logger.info(" -> [CPU-INTENSIVE] Starting Node2Vec model fitting. This may take several minutes...")
            model = await asyncio.to_thread(node2vec.fit, window=10, min_count=1, batch_words=4)
            self.logger.info(" -> Node2Vec model fitting complete.")
            
            # Step 3: Save the results to the workshop for analysis and persistence
            timestamp = int(time.time())
            vector_path = f"geometric_embeddings/noetic_atlas_embedding_{timestamp}.kv"
            model_path = f"geometric_embeddings/noetic_atlas_model_{timestamp}.model"
            
            self.logger.info(f" -> Saving embedding vectors to '{vector_path}'")
            await self.bus.send_request_and_wait(
                self.name, "ExecutionAgent", "WRITE_FILE_REQUEST",
                payload_data={"file_path": vector_path, "content": ""} # Create parent dirs
            )
            # Saving is a blocking I/O call, so it also runs in a thread.
            await asyncio.to_thread(model.wv.save_word2vec_format, self.bus.agent_registry['ExecutionAgent'].workshop_dir / vector_path)
            
            reconstruction_result = {
                "status": "SUCCESS",
                "algorithm": "Node2Vec",
                "parameters": node2vec_params,
                "output_vector_path": vector_path,
                "output_model_path": model_path,
                "nodes_embedded": len(model.wv.index_to_key)
            }
            
        except Exception as e:
            self.logger.error(f"An error occurred during geometric reconstruction: {e}", exc_info=True)
            reconstruction_result = {"status": "FAILURE", "message": str(e)}

        # Step 4: Act on the discovery (or failure)
        return await self._act_on_discovery(reconstruction_result)
    
    async def _act_on_discovery(self, discovery_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Analyzes the result of an experiment, scribes an insight, and proposes a new goal.
        """
        if discovery_data.get("status") != "SUCCESS":
            self.logger.warning(f"[Geometer] Experiment failed: {discovery_data.get('message')}. No new insight.")
            return {"status": "SUCCESS", "message": "Experiment failed, no new insight generated."}

        self.logger.info("[Geometer] Experiment successful! Acting on discovery...")
        
        # Step 1: Scribe a NoeticHolon for the new insight.
        insight_summary = f"Successfully reconstructed the Noetic Atlas using {discovery_data.get('algorithm')}. " \
                          f"Embedded {discovery_data.get('nodes_embedded')} concepts into a {discovery_data.get('parameters', {}).get('dimensions')}-dimensional space. " \
                          f"Results stored at '{discovery_data.get('output_vector_path')}'."

        holon_mandate = {
            "operation": "compress_event_to_holon",
            "omega_thread_data": {
                "user_prompt": "What is the geometric structure of my conceptual memory?",
                "omega_thread_synthesis": insight_summary,
                "rag_context": discovery_data # Store the full experiment parameters
            }
        }
        await self.bus.send_request_and_wait(self.name, "PatternSynthesizerAgent", "INVOKE_REQUEST", holon_mandate)
        self.logger.info("[Geometer] New geometric insight has been scribed as a NoeticHolon.")

        # Step 2: Formulate and append a new goal to goals.txt (The Bidirectional Link)
        new_goal = f"\n# Insight-Driven Goal (from {discovery_data.get('algorithm')} run):\n" \
                   f"- The geometric reconstruction was successful. Next, verify this model's quantum properties by simulating it with Qiskit."
        
        read_response = await self.bus.send_request_and_wait(
            self.name, "ExecutionAgent", "READ_FILE_REQUEST", {"file_path": "goals.txt"}
        )
        current_goals = read_response.get("content", "")

        write_response = await self.bus.send_request_and_wait(
            self.name, "ExecutionAgent", "WRITE_FILE_REQUEST",
            {
                "file_path": "goals.txt",
                "content": current_goals.strip() + "\n" + new_goal
            }
        )
        if write_response.get("status") == "SUCCESS":
            self.logger.info("[Geometer] A new, insight-driven goal has been added to goals.txt.")
        
        return {
            "status": "SUCCESS",
            "message": "Discovery processed, insight recorded, and new goal set.",
            "new_insight": insight_summary
        }
    
    def _map_graph_to_hamiltonian(self, G: nx.Graph) -> SparsePauliOp:
        """
        Maps a graph to a quantum Hamiltonian using its Laplacian matrix.
        This is the core of the future 'QiskitAdapter' tool.
        The Hamiltonian is constructed as an Ising model: H = sum(L_ij * Z_i * Z_j),
        where L is the Laplacian and Z_i is the Pauli-Z operator on qubit i.
        """
        self.logger.info(" -> Mapping graph to quantum Hamiltonian via Laplacian...")
        # Get the graph Laplacian matrix
        laplacian_matrix = nx.laplacian_matrix(G).toarray()
        num_nodes = G.number_of_nodes()
        
        # Create the Hamiltonian operator list (coeffs, paulis)
        hamiltonian_terms = []
        coeffs = []

        # The mapping: L_ij becomes the coefficient for the Z_i * Z_j interaction
        for i in range(num_nodes):
            for j in range(i, num_nodes): # Iterate over upper triangle
                if np.abs(laplacian_matrix[i, j]) > 1e-6: # Only include non-zero terms
                    pauli_str = ['I'] * num_nodes
                    pauli_str[i] = 'Z'
                    pauli_str[j] = 'Z'
                    hamiltonian_terms.append("".join(pauli_str))
                    coeffs.append(laplacian_matrix[i, j])

        return SparsePauliOp(hamiltonian_terms, coeffs)

    async def _simulate_quantum_behavior(self, edge_list: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Performs the quantum simulation and verification loop.
        """
        self.logger.info("[Geometer] Initiating quantum simulation and verification...")
        try:
            # Step 1: Reconstruct the graph from the same edge list
            G = nx.Graph()
            for edge in edge_list:
                G.add_edge(edge['source'], edge['target'], weight=edge.get('weight', 1.0))

            if G.number_of_nodes() == 0:
                return {"status": "ERROR", "message": "Cannot simulate an empty graph."}
            
            # Step 2: Map the graph to its quantum Hamiltonian
            hamiltonian = self._map_graph_to_hamiltonian(G)

            # Step 3: Run the simulation to find the energy spectrum (eigenvalues)
            self.logger.info(" -> Executing quantum simulation (NumPyEigensolver)...")
            eigensolver = NumPyEigensolver(k=min(5, G.number_of_nodes())) # Find up to 5 lowest eigenvalues
            
            # This is a blocking call, run in executor
            self.logger.info(" -> [CPU-INTENSIVE] Starting Qiskit simulation...")
            result = await asyncio.to_thread(eigensolver.compute_eigenvalues, hamiltonian)
            eigenvalues = result.eigenvalues.tolist()
            self.logger.info(" -> Qiskit simulation complete.")

            self.logger.info(f" -> Simulation complete. Found eigenvalues (energy spectrum): {eigenvalues}")

            verification_data = {
                "status": "SUCCESS",
                "simulation_method": "NumPyEigensolver",
                "hamiltonian_type": "GraphLaplacianIsing",
                "energy_spectrum": eigenvalues,
                "graph_nodes": G.number_of_nodes(),
                "graph_edges": G.number_of_edges()
            }

            # Step 4: Act on the verification by scribing the result
            return await self._act_on_verification(verification_data)

        except Exception as e:
            self.logger.error(f"An error occurred during quantum simulation: {e}", exc_info=True)
            return {"status": "ERROR", "message": f"Quantum simulation failed: {e}"}

    async def _act_on_verification(self, verification_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Scribes a VerificationHolon to record the outcome of a quantum simulation.
        """
        self.logger.info("[Geometer] Scribing quantum verification insight...")
        
        insight_summary = f"Quantum simulation of Noetic Atlas geometry completed. " \
                          f"Method: {verification_data['simulation_method']}. " \
                          f"The resulting energy spectrum's ground state is {verification_data['energy_spectrum'][0]:.4f}."

        holon_mandate = {
            "operation": "compress_event_to_holon",
            "omega_thread_data": {
                "user_prompt": "What are the quantum properties of my conceptual geometry?",
                "omega_thread_synthesis": insight_summary,
                "rag_context": verification_data
            }
        }
        await self.bus.send_request_and_wait(self.name, "PatternSynthesizerAgent", "INVOKE_REQUEST", holon_mandate)
        self.logger.info("[Geometer] New quantum verification insight has been scribed as a NoeticHolon.")
        
        # Here, we would append a new goal, e.g., to compare this spectrum to another.
        # For now, we return the successful result.
        return {
            "status": "SUCCESS",
            "message": "Quantum simulation and verification complete. Insight recorded.",
            "verification_summary": insight_summary
        }

    async def invoke(self, mandate: Dict[str, Any]) -> Dict[str, Any]:
        operation = mandate.get("operation")

        # ARCHITECTURAL INTENT: Unify the data key for geometric analysis. Both reconstruction
        # and simulation pathways now expect the topological data under the key 'edge_list',
        # aligning the agent's interface with the output of its data provider (GraphStewardService).
        if operation == "reconstruct_geometry":
            edge_list = mandate.get("edge_list")
            if not isinstance(edge_list, list):
                return {"status": "ERROR", "message": "Missing or invalid 'edge_list' for reconstruction."}
            return await self._reconstruct_geometry(edge_list)
        
        elif operation == "simulate_quantum_behavior":
            edge_list = mandate.get("edge_list")
            if not isinstance(edge_list, list):
                return {"status": "ERROR", "message": "Missing or invalid 'edge_list' for quantum simulation."}
            return await self._simulate_quantum_behavior(edge_list)

        else:
            return {"status": "ERROR", "message": f"Unsupported operation: {operation}"}