# khora_rsi_c_working/kernel/core/arithmetic_kernel.py
import asyncio
import functools
import logging
from typing import Any, Callable, List
import numpy as np

from ..core.noetic_bus import NoeticBus

# --- Global Bus Singleton ---
# This is a necessary pattern to allow a decorator on a pure function to access
# the system's bus for dispatching audit messages. It must be set at startup.
_GLOBAL_BUS: NoeticBus | None = None
_VOS_AUDITOR_AGENT_NAME = "VOSAuditorAgent"
_DECORATOR_SENDER_NAME = "ArithmeticKernel_VOS"

logger = logging.getLogger(__name__)

def set_kernel_bus(bus: NoeticBus):
    """Initializes the global bus for the VOS decorator."""
    global _GLOBAL_BUS
    _GLOBAL_BUS = bus
    logger.info("Global bus instance has been set for the ArithmeticKernel.")

# --- VOS Audit Decorator ---
def vos_audited(func: Callable) -> Callable:
    """
    A decorator that automatically invokes the VOSAuditorAgent for any function call.
    It packages the function's identity, arguments, and return value, and sends a
    fire-and-forget message to the auditor to create a VOS_Token.
    """
    @functools.wraps(func)
    def wrapper(*args, **kwargs) -> Any:
        if _GLOBAL_BUS is None:
            logger.error(f"VOS Audit for '{func.__name__}' skipped: Global bus not set.")
            return func(*args, **kwargs)

        # Execute the actual function first to get the result
        start_time = asyncio.get_event_loop().time()
        result = func(*args, **kwargs)
        
        # Package the mandate for the VOSAuditorAgent
        # Note: We must convert numpy arrays to lists for JSON serialization
        serializable_args = [arg.tolist() if isinstance(arg, np.ndarray) else arg for arg in args]
        serializable_kwargs = {k: v.tolist() if isinstance(v, np.ndarray) else v for k, v in kwargs.items()}
        serializable_result = result.tolist() if isinstance(result, np.ndarray) else result

        mandate = {
            "operation_name": f"AKI.{func.__name__}",
            "input_data": {"args": serializable_args, "kwargs": serializable_kwargs},
            "actual_output": serializable_result,
            "proof_summary": {"source_code_location": f"kernel.core.arithmetic_kernel.{func.__name__}"},
            "timestamp": start_time
        }

        # Fire-and-forget the audit request to the VOSAuditorAgent
        asyncio.create_task(
            _GLOBAL_BUS.send_message(
                sender=_DECORATOR_SENDER_NAME,
                recipient=_VOS_AUDITOR_AGENT_NAME,
                message_type="INVOKE_REQUEST",
                payload_data={"mandate": mandate}
            )
        )
        
        return result
    return wrapper

# --- AKI Library ---
class SemanticArithmetic:
    """
    A stateless tool for performing vector arithmetic operations, now integrated
    into the VOS-audited Arithmetic Kernel.
    """
    @staticmethod
    @vos_audited
    def find_analogy(
        positive_vectors: List[np.ndarray], negative_vectors: List[np.ndarray]
    ) -> np.ndarray:
        """
        Performs vector addition and subtraction to find an analogous vector.
        e.g., (King - Man + Woman) -> Queen
        """
        if not positive_vectors:
            raise ValueError("At least one positive vector is required.")
        
        result_vector = np.sum(positive_vectors, axis=0)
        if negative_vectors:
            result_vector -= np.sum(negative_vectors, axis=0)
            
        return result_vector

    @staticmethod
    @vos_audited
    def apply_operator(
        start_vector: np.ndarray, operator_vector: np.ndarray
    ) -> np.ndarray:
        """
        Applies a learned relational operator vector to a starting concept vector.
        """
        if start_vector.shape != operator_vector.shape:
            raise ValueError("Start vector and operator vector must have the same shape.")
        return start_vector + operator_vector