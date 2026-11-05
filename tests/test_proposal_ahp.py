import pytest

from project_health.analytics.proposal_ahp import (
    DECLARED_WEIGHTS,
    DIMENSIONS,
    JUDGMENT_MATRIX,
    evaluate_proposal_matrix,
)


def test_proposal_matrix_weights_and_consistency() -> None:
    result = evaluate_proposal_matrix()

    for i, row in enumerate(JUDGMENT_MATRIX):
        for j, value in enumerate(row):
            assert value * JUDGMENT_MATRIX[j][i] == pytest.approx(1)
    weights = result["computed_weights"]
    assert list(weights) == list(DIMENSIONS)
    assert sum(weights.values()) == pytest.approx(1)
    assert list(weights.values()) == pytest.approx(
        [0.349762, 0.230757, 0.189653, 0.165103, 0.064725], abs=0.000001
    )
    assert result["consistency_ratio"] == pytest.approx(0.01813637, abs=0.0000001)
    assert tuple(result["declared_weights"].values()) == DECLARED_WEIGHTS
    assert round(weights["RM"], 3) == 0.065
    assert result["declared_weights"]["RM"] == 0.064
