# khora_rsi_c_working/kernel/core/pathway_models.py
from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional

class PathwayStep(BaseModel):
    """Defines a single step within a Pathway."""
    step_id: int = Field(..., description="The sequential order of the step (e.g., 1, 2, 3).")
    agent: str = Field(..., description="The name of the agent or service to invoke for this step.")
    operation: str = Field(..., description="The specific operation or method to call on the agent.")
    mandate_template: Dict[str, Any] = Field(
        ...,
        description="A template for the payload to be sent. Can include placeholders like {{user_prompt}} or {{step_1_output}}."
    )
    description: str = Field(..., description="A natural language description of what this step achieves.")

class Pathway(BaseModel):
    """
    Represents a learned skill or procedure as a sequence of steps (a Pathway)
    stored within the Experiential Knowledge Graph (EKG).
    """
    pathway_id: str = Field(..., description="A unique, human-readable identifier for the pathway (e.g., 'core_pathway_summarize_file').")
    intent: str = Field(..., description="A concise description of the goal this pathway achieves.")
    steps: List[PathwayStep] = Field(..., description="The ordered sequence of steps to execute the pathway.")
    triggers: List[str] = Field(default_factory=list, description="A list of keywords or phrases that suggest using this pathway.")
    reliability: float = Field(1.0, description="A score from 0.0 to 1.0 indicating the trustworthiness of this pathway.")
    strength: float = Field(1.0, description="A score indicating how frequently this pathway has been used successfully, affecting its selection priority.")
    embedding: Optional[List[float]] = Field(None, description="A vector embedding of the pathway's intent for semantic retrieval.")
    is_internal_only: bool = Field(False, description="If True, this pathway can only be triggered by other system components, not by user prompts.")
    required_context: Optional[List[str]] = Field(None, description="A list of keys that must be present in the initial context for this pathway to be executable.")
    transactional: bool = Field(False, description="If True, the Orchestrator will execute this pathway within a single, atomic EKG transaction.")