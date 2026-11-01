import itertools

import numpy as np
import pytest
from scipy.optimize import linprog

from backend.solvers.river import RiverCFR, RiverGame


def independent_normal_form():
    # One bet size. Two private types each. Type0 of P0 beats all holdings,
    # type1 loses to all. P1 cannot see P0's type. Four behavioral decisions
    # per player across the two private cards: 16 pure information-set policies.
    strategies = list(itertools.product((0, 1), repeat=4))
    matrix = np.zeros((16, 16))
    for i, a in enumerate(strategies):
        for j, b in enumerate(strategies):
            for own in range(2):
                for other in range(2):
                    sign = 1 if own == 0 else -1
                    if a[own * 2]:  # P0 bets; P1 fold/call
                        u = 5 if not b[other * 2] else sign * 10
                    elif b[other * 2 + 1]:  # checked to P1, who bets
                        u = -5 if not a[own * 2 + 1] else sign * 10
                    else:
                        u = sign * 5
                    matrix[i, j] += u / 4
    # Maximise v subject to x^T A >= v and sum(x)=1.
    solution = linprog(
        np.r_[np.zeros(16), -1],
        A_ub=np.c_[-matrix.T, np.ones(16)],
        b_ub=np.zeros(16),
        A_eq=np.array([[*np.ones(16), 0]]),
        b_eq=[1],
        bounds=[(0, None)] * 16 + [(None, None)],
        method="highs",
    )
    assert solution.success
    return solution.x[-1]


def test_cfr_matches_independent_normal_form_linear_program():
    game = RiverGame(("2c", "3d", "4h", "8s", "9c"), 10, 20, (5,))
    solver = RiverCFR(game, ({"AsAh": 1, "6s5h": 1}, {"KsKh": 1, "QsQh": 1}))
    # 65 is a straight on 23489? No: six/five gives 23456, which BEATS AA.
    # Use low unpaired holdings instead for the losing private type.
    solver = RiverCFR(game, ({"AsAh": 1, "Ts7h": 1}, {"KsKh": 1, "QsQh": 1})).train(
        5000, deadline_ms=10000
    )
    expected = independent_normal_form()
    assert solver.value() == pytest.approx(expected, abs=0.02)
    assert solver.report()["exploitability"] < 0.015


def test_private_information_cannot_be_conditioned_on_hidden_opponent():
    g = RiverGame(("2c", "3d", "4h", "8s", "9c"), 10, 20, (5, 10))
    s = RiverCFR(g, ({"AsAh": 1, "Ts7h": 1}, {"KsKh": 1, "QsQh": 1})).train(1000)
    query = s.query(["As", "Ah"])
    assert sum(query.values()) == pytest.approx(1)
    assert all(p >= 0 for p in query.values())
    assert len(s.hands[0]) == 2 and len(s.hands[1]) == 2
    assert set(s.regrets) == {
        (),
        ("check",),
        ("bet:5",),
        ("bet:10",),
        ("check", "bet:5"),
        ("check", "bet:10"),
    }
    with pytest.raises(ValueError, match="public-prior"):
        s.query(["As", "Ks"])


def test_blockers_joint_weights_invalid_and_exact_nuts():
    g = RiverGame(("2c", "3d", "4h", "8s", "9c"), 10, 20, (5,))
    with pytest.raises(ValueError, match="compatible"):
        RiverCFR(g, ({"AsAh": 1}, {"AsKh": 1}))
    s = RiverCFR(g, ({"AsAh": 1}, {"KsKh": 1})).train(500)
    assert s.value() == pytest.approx(5, abs=0.01)
    assert s.report()["exploitability"] < 0.02
    for sizes in [(), (0,), (21,), (5, 5)]:
        with pytest.raises(ValueError):
            RiverGame(g.board, 10, 20, sizes)


def test_reproducible_fixed_iterations():
    g = RiverGame(("2c", "3d", "4h", "8s", "9c"), 10, 20, (5,))
    inputs = ({"AsAh": 1, "Ts7h": 1}, {"KsKh": 1, "QsQh": 1})
    a, b = RiverCFR(g, inputs).train(100), RiverCFR(g, inputs).train(100)
    assert a.report() == b.report()


def test_checkpoint_resumes_and_rejects_invalid_values(tmp_path):
    import json

    g = RiverGame(("2c", "3d", "4h", "8s", "9c"), 10, 20, (5,))
    ranges = ({"AsAh": 1, "Ts7h": 1}, {"KsKh": 1, "QsQh": 1})
    expected = RiverCFR(g, ranges).train(100)
    first = RiverCFR(g, ranges).train(50)
    path = tmp_path / "river.json"
    first.save(path)
    resumed = RiverCFR.load(path).train(50)
    assert resumed.report() == expected.report()
    bad = json.loads(path.read_text())
    bad["regrets"]["[]"][0][0] = -1
    path.write_text(json.dumps(bad))
    with pytest.raises(ValueError):
        RiverCFR.load(path)
