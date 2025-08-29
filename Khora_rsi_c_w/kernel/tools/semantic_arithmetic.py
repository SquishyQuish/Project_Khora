# khora_rsi_c_working_c/kernel/tools/semantic_arithmetic.py

import numpy as np
from typing import List


class SemanticArithmetic:
    """
    A stateless tool for performing vector arithmetic operations,
    primarily for semantic analogy calculations (e.g., King - Man + Woman = Queen).
    Now includes functionality for applying learned relational operators.
    MODIFIED: Methods are now synchronous (`def`) as they are CPU-bound numpy operations,
    which is architecturally correct and avoids misuse of `async`.
    """

    @staticmethod
    def find_analogy(
        positive_vectors: List[np.ndarray], negative_vectors: List[np.ndarray]
    ) -> np.ndarray:
        """
        Performs vector addition for positive concepts and vector subtraction for negative concepts
        to find an analogous vector.
        """
        if not positive_vectors:
            raise ValueError(
                "At least one positive vector must be provided for analogy calculation."
            )
        result_vector = positive_vectors[0].copy()
        for vec in positive_vectors[1:]:
            if vec.shape != result_vector.shape:
                raise ValueError(f"Vector shape mismatch: {vec.shape} vs {result_vector.shape} in positive vectors.")
            result_vector += vec
        for vec in negative_vectors:
            if vec.shape != result_vector.shape:
                raise ValueError(f"Vector shape mismatch: {vec.shape} vs {result_vector.shape} in negative vectors.")
            result_vector -= vec
        return result_vector

    @staticmethod
    def apply_operator(
        start_vector: np.ndarray, operator_vector: np.ndarray
    ) -> np.ndarray:
        """
        Applies a relational operator vector to a starting concept vector.
        This is a simple vector addition: start_vector + operator_vector.
        """
        if start_vector.shape != operator_vector.shape:
            raise ValueError(
                f"Vector shape mismatch: start_vector {start_vector.shape} vs operator_vector {operator_vector.shape}. Vectors must have the same dimensions for addition."
            )
        return start_vector + operator_vector
