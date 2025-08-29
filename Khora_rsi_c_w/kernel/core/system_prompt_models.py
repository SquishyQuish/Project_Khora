# khora_rsi_c_working_c/kernel/core/system_prompt_models.py
from pydantic import BaseModel, Field


class SystemPromptExecutionParameters(BaseModel):
    """Defines the execution parameters for an agent's LLM calls."""

    # RENAMED: 'model_tier' to 'tier_selection' to avoid Pydantic V2 namespace conflict.
    tier_selection: str = Field(
        "flash", description="The model tier to use, e.g., 'flash' or 'pro'."
    )
    response_type: str = "text"


class SystemPrompt(BaseModel):
    """
    A structured, verifiable model for an agent's core identity and directives.
    This object is fetched once upon agent initialization and provides a persistent
    cognitive foundation, moving beyond ephemeral, per-task instructions.
    """

    persona: str = Field(
        ..., description="A concise declaration of the agent's identity and purpose."
    )
    reasoning_protocol: str = Field(
        ..., description="A clear, step-by-step protocol the agent must follow."
    )
    cognitive_architecture: str = Field(
        ...,
        description="A description of the agent's thinking style and core principles.",
    )
    execution_parameters: SystemPromptExecutionParameters = Field(
        default_factory=SystemPromptExecutionParameters
    )
