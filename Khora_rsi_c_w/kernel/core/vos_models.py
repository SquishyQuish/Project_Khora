# khora_rsi_c_working_current/kernel/core/vos_models.py

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class VOS_Token(BaseModel):
    """
    Represents a Verifiable Operation Segment (VOS) Token, a cryptographic receipt
    for a single, auditable computational step.
    """

    token_id: str
    operation_id: str
    timestamp: float
    input_hash: str
    output_hash: str
    integrity_prooflet: str
    parameters_hash: Optional[str] = None
    predecessor_ids: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    provenance_tracked_at: Optional[float] = None
    input_state_hash_calculated: Optional[str] = None
    output_state_hash_calculated: Optional[str] = None
    embedding: Optional[List[float]] = None  # Added for EKG embedding


class VOS_Token_DAG(BaseModel):
    """
    Represents a Directed Acyclic Graph (DAG) of VOS Tokens,
    providing a verifiable trace of a complex computation.
    """

    dag_id: str
    root_token_ids: List[str] = Field(default_factory=list)
    leaf_token_ids: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    timestamp: float
    tokens: Dict[str, VOS_Token] = Field(default_factory=dict)  # Store tokens by ID

    def add_token(self, token: VOS_Token):
        self.tokens[token.token_id] = token

    def get_token(self, token_id: str) -> Optional[VOS_Token]:
        return self.tokens.get(token_id)

    def get_all_tokens(self) -> List[VOS_Token]:
        return list(self.tokens.values())
