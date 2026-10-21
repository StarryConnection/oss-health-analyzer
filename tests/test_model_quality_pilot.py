"""No-network budget and identity tests for the controlled public pilot."""
import pytest

from scripts.collect_model_quality_pilot import Budget, PilotLimit, _assert_public_identity


def test_long_rate_wait_is_rejected_without_sleep_or_budget_extension():
    slept = []
    budget = Budget(900, clock=lambda: 0, sleep=slept.append)
    with pytest.raises(PilotLimit):
        budget.bounded_sleep(3600)
    assert slept == []
    assert budget.limit_reached is True


def test_remaining_budget_is_respected():
    now = [0]
    budget = Budget(10, clock=lambda: now[0], sleep=lambda seconds: now.__setitem__(0, now[0] + seconds))
    budget.bounded_sleep(2)
    assert now[0] == 2
    with pytest.raises(PilotLimit):
        budget.bounded_sleep(9)
    assert now[0] == 2


def test_expired_deadline_never_starts_another_request():
    now = [0]
    budget = Budget(10, clock=lambda: now[0])
    now[0] = 10
    with pytest.raises(PilotLimit):
        budget.check()


def test_pilot_cannot_increase_approved_limit():
    with pytest.raises(ValueError):
        Budget(901)


@pytest.mark.parametrize("change", [{"private": True}, {"visibility": "internal"}, {"id": 999}, {"fork": True}, {"full_name": "unapproved/repo"}])
def test_public_identity_cannot_change_or_become_private(change):
    expected = {"remote_id": "123", "path": "approved/project"}
    meta = {"id": 123, "full_name": "approved/project", "private": False, "visibility": "public", "fork": False, **change}
    with pytest.raises(ValueError):
        _assert_public_identity(meta, expected)


def test_current_public_metadata_matches_frozen_stable_identity():
    _assert_public_identity({"id": 123, "full_name": "Approved/Project", "private": False, "visibility": "public", "fork": False},
                            {"remote_id": "123", "path": "approved/project"})
