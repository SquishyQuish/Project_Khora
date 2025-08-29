# khora_rsi_working/kernel/core/message_models.py
import uuid
import time
from typing import Any, Dict, Optional, List, Union

from pydantic import BaseModel, Field


class Message(BaseModel):
    """
    The standardized, immutable data packet for all communications on the NoeticBus,
    updated for the KASA v1.0 architecture.
    This model supports a pass-by-reference paradigm for large data objects by
    using 'payload_ref' to point to EKG nodes, while retaining 'payload_data' for
    small, ephemeral data packets.
    """

    sender: str = Field(
        ..., description="The unique name of the sending agent or service."
    )
    recipient: str = Field(
        ..., description="The unique name of the target agent or service."
    )
    message_type: str = Field(
        ...,
        description="A string identifier for the type of message (e.g., 'INVOKE_REQUEST').",
    )
    payload_ref: Optional[Union[str, List[str]]] = Field(
        None, description="The EKG elementId(s) of the relevant data node(s) for large objects."
    )
    payload_data: Dict[str, Any] = Field(
        default_factory=dict, description="Small, ephemeral data packets (e.g., operational parameters, status flags) that do not warrant EKG persistence."
    )
    correlation_id: str = Field(
        default_factory=lambda: str(uuid.uuid4()),
        description="A unique ID for this specific message instance.",
    )
    response_to_correlation_id: Optional[str] = Field(
        None,
        description="If this is a response, the correlation_id of the original request.",
    )
    timestamp: float = Field(
        default_factory=time.time,
        description="The UTC timestamp when the message was created.",
    )
    direct_send: bool = Field(
        False,
        description="If True, bypasses a future QoSGovernorService for critical, direct communication.",
    )
