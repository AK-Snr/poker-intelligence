import pytest

from backend.decisions.policy import decide
from backend.game.models import AnalysisRequest
from backend.strategy.metrics import draw_outcomes, payoff_sensitivity, range_comparison


def test_public_ranges_joint_card_removal_and_nuts():
    r = range_comparison(["2c", "3d", "4h", "8s", "9c"], {"AsAh": 1}, {"KsKh": 1})
    assert r["hero_made_hand_share"] == 1
    assert r["range_advantage"] == 1
    assert r["hero_nut_mass"] == 0  # overpair is not the board's absolute nuts
    tied = range_comparison(["Tc", "Jc", "Qc", "Kc", "Ac"], {"2s2h": 1}, {"3s3h": 1})
    assert tied["hero_made_hand_share"] == 0.5
    assert tied["hero_nut_mass"] == tied["opponent_nut_mass"] == 1
    blocked = range_comparison(
        ["2c", "3d", "4h", "8s", "9c"], {"AsAh": 1, "KsKh": 1}, {"AsKd": 1, "QsQh": 1}
    )
    assert blocked["compatible_joint_holdings"] == 3
    with pytest.raises(ValueError, match="no compatible joint"):
        range_comparison(["2c", "3d", "4h"], {"AsAh": 1}, {"AsKd": 1})


def test_exact_draws_match_nine_out_flush_on_turn():
    d = draw_outcomes(["As", "Ks"], ["2s", "7s", "Jd", "Qc"])
    assert d["runouts"] == 46
    assert len(d["next_card_category_improvement"]["Flush"]) == 9
    assert d["river_category_probability"]["Flush"] == pytest.approx(9 / 46)
    assert sum(d["river_category_probability"].values()) == pytest.approx(1)
    done = draw_outcomes(["As", "Ks"], ["2s", "7s", "Jd", "Qc", "3s"])
    assert done["runouts"] == 1 and done["river_category_probability"]["Flush"] == 1


def test_payoff_scenarios_and_implied_reverse_implied_odds():
    baseline = payoff_sensitivity(0.25, 100, 30)
    assert baseline["scenario_ev"] == -5
    assert baseline["future_win_needed_to_break_even"] == 20
    assert payoff_sensitivity(0.25, 100, 30, future_win=20)["scenario_ev"] == 0
    assert payoff_sensitivity(0.25, 100, 30, future_win=20, future_loss=10)["scenario_ev"] == -7.5
    assert payoff_sensitivity(0.25, 100, 30, realisation=0.8)["scenario_ev"] == -10
    assert payoff_sensitivity(0, 100, 30)["future_win_needed_to_break_even"] is None
    for args in ((float("nan"), 100, 1), (0.5, 1, 2), (2, 100, 1)):
        with pytest.raises(ValueError):
            payoff_sensitivity(*args)


def test_strict_full_gto_never_silently_substitutes_heuristics():
    for solver in ("heuristic", "river_cfr"):
        with pytest.raises(ValueError, match="not certified"):
            decide({}, AnalysisRequest(revision=0, solver=solver, strategy_requirement="full_gto"))
