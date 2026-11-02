import pytest

from backend.ranges.bayesian import JointRangeBelief


def test_exact_action_likelihood_update_and_private_public_separation():
    belief = JointRangeBelief([{"AsAh": 1, "KsKh": 1}, {"QsQh": 1, "JsJh": 1}])
    before = belief.marginal(0)
    evidence = belief.observe_action(
        0, {"AsAh": 0.9, "KsKh": 0.1}, model="explicit-test-likelihood-v1"
    )
    assert evidence == pytest.approx(0.5)
    assert belief.marginal(0)["AhAs"] == pytest.approx(0.9)
    assert belief.marginal(1) == {"QhQs": 0.5, "JhJs": 0.5}
    assert belief.conditional_opponent(1, ["Qs", "Qh"]) == pytest.approx({"AhAs": 0.9, "KhKs": 0.1})
    assert before == {"AhAs": 0.5, "KhKs": 0.5}
    saved = belief.marginal(0)
    with pytest.raises(ValueError):
        belief.observe_action(0, {"2c2d": 1}, model="impossible")
    assert belief.marginal(0) == saved


def test_joint_card_removal_and_public_board_evidence():
    belief = JointRangeBelief([{"AsAh": 1, "KsKh": 1}, {"AsQh": 1, "JsJh": 1}])
    assert belief.marginal(0)["AhAs"] == pytest.approx(1 / 3)
    assert belief.conditional_opponent(0, ["As", "Ah"]) == {"JhJs": 1}
    probability = belief.reveal_public(["Ks"])
    assert probability == pytest.approx(1 / 3)
    assert belief.marginal(0) == {"AhAs": 1}
    assert belief.marginal(1) == {"JhJs": 1}
    with pytest.raises(ValueError):
        belief.reveal_public(["As"])
    assert belief.marginal(0) == {"AhAs": 1}


def test_uniform_prior_uses_same_canonical_keys_as_explicit_likelihoods():
    belief = JointRangeBelief([None, {"QsQh": 1}], public=["2c", "3d", "4h"])
    assert belief.observe_action(0, {"AsKs": 1}, model="known-positive-likelihood") > 0
    assert belief.marginal(0) == {"AsKs": 1}
    assert belief.conditional_opponent(0, ["Ks", "As"]) == {"QhQs": 1}
