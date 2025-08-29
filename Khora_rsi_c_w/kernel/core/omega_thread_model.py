# Location: kernel/core/omega_thread_model.py
from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional

class OmegaThread(BaseModel):
    """
    Represents the atomic unit of a cognitive event in the Khora system.
    This is the "Holofractal Omega Thread," a rich data object that encapsulates
    the entire reasoning process, from initial prompt to final reflection.
    """
    # Core Identifiers
    thread_id: str = Field(..., description="A unique identifier for this cognitive event.")
    conversation_node_id: Optional[str] = Field(None, description="The elementId of the associated Conversation node in the EKG.")

    # Inputs & Context
    user_prompt: str = Field(..., description="The initial user prompt that triggered the event.")
    temporal_data: Dict[str, Any] = Field(..., description="Timestamp, global turn, and session turn data.")
    hyper_context_weave: str = Field("", description="The long-term historical context assembled for this turn.")
    rag_context: Dict[str, Any] = Field(default_factory=dict, description="The immediate facts and memories retrieved via RAG.")
    
    # Psycho-Dynamic State
    pdsv_snapshot_start: Dict[str, float] = Field(default_factory=dict, description="The PDSV state at the beginning of the cognitive cycle.")
    pdsv_snapshot_end: Dict[str, float] = Field(default_factory=dict, description="The PDSV state after the cycle, reflecting the event's impact.")
    
    # The Crucible's Work
    alpha_thread_analysis: str = Field("", description="The full analysis from the Veritas Faculty (logic, facts).")
    beta_thread_solution: str = Field("", description="The full solution from the Poiesis Faculty (creativity, novelty).")
    omega_thread_synthesis: str = Field(..., description="The core, synthesized insight from the Nous Faculty.")
    
    # Outputs
    final_agent_response: str = Field(..., description="The final, user-facing conversational response.")
    metacognitive_reflection: str = Field(..., description="The agent's internal monologue/journal entry about the event, generated with full context.")

    # Outcome
    outcome_node_ids: List[str] = Field(default_factory=list, description="A list of EKG elementIds for nodes created as a result of this thread (e.g., LearnedFacts).")