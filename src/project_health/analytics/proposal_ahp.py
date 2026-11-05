"""Recalculate the five-dimension AHP matrix in the revised proposal."""

from __future__ import annotations

import json
import math


DIMENSIONS = ("DA", "IM", "PR", "CA", "RM")
JUDGMENT_MATRIX = (
    (1, 2, 2, 2, 4),
    (1 / 2, 1, 1, 2, 4),
    (1 / 2, 1, 1, 1, 3),
    (1 / 2, 1 / 2, 1, 1, 3),
    (1 / 4, 1 / 4, 1 / 3, 1 / 3, 1),
)
DECLARED_WEIGHTS = (0.350, 0.231, 0.190, 0.165, 0.064)
RANDOM_INDEX = 1.12  # Five-dimensional matrix.


def evaluate_proposal_matrix() -> dict:
    """Return geometric-mean weights and the proposal matrix's consistency ratio.

    Declared weights are retained separately: the proposal's final entry is
    not the three-decimal rounding of its own matrix's computed weight.
    """
    count = len(DIMENSIONS)
    geometric_means = [math.prod(row) ** (1 / count) for row in JUDGMENT_MATRIX]
    total = sum(geometric_means)
    weights = [value / total for value in geometric_means]
    lambda_max = sum(
        sum(value * weights[column] for column, value in enumerate(row)) / weights[index]
        for index, row in enumerate(JUDGMENT_MATRIX)
    ) / count
    consistency_index = (lambda_max - count) / (count - 1)
    return {
        "dimensions": list(DIMENSIONS),
        "matrix": [list(row) for row in JUDGMENT_MATRIX],
        "computed_weights": dict(zip(DIMENSIONS, weights)),
        "declared_weights": dict(zip(DIMENSIONS, DECLARED_WEIGHTS)),
        "lambda_max": lambda_max,
        "consistency_index": consistency_index,
        "random_index": RANDOM_INDEX,
        "consistency_ratio": consistency_index / RANDOM_INDEX,
    }


if __name__ == "__main__":
    print(json.dumps(evaluate_proposal_matrix(), ensure_ascii=False, indent=2))
