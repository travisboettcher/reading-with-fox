import math

import numpy as np
import pytest

from listening import scoring


def test_ctc_adds_up_every_way_of_saying_the_sounds():
    # Two frames, classes blank/A/B. "A" can be A-, -A or AA.
    p = np.array([[0.5, 0.3, 0.2], [0.6, 0.1, 0.3]])
    assert math.exp(scoring.ctc_log_prob(np.log(p), [1])) == pytest.approx(0.3 * 0.6 + 0.5 * 0.1 + 0.3 * 0.1)
    assert math.exp(scoring.ctc_log_prob(np.log(p), [1, 2])) == pytest.approx(0.3 * 0.3)


def test_ctc_needs_a_blank_between_repeated_sounds():
    p = np.full((2, 2), 0.5)
    assert scoring.ctc_log_prob(np.log(p), [1, 1]) == -math.inf
    p = np.full((3, 2), 0.5)
    assert math.exp(scoring.ctc_log_prob(np.log(p), [1, 1])) == pytest.approx(0.125)


def test_ctc_matches_torch():
    torch = pytest.importorskip("torch")
    rng = np.random.default_rng(1)
    logp = np.log(rng.dirichlet(np.ones(6), size=20))
    want = -torch.nn.functional.ctc_loss(
        torch.tensor(logp)[:, None], torch.tensor([[1, 2, 2, 5]]), [20], [4], reduction="sum"
    ).item()
    assert scoring.ctc_log_prob(logp, [1, 2, 2, 5]) == pytest.approx(want)


def test_best_path_collapses_repeats_and_blanks():
    frames = np.eye(3)[[0, 1, 1, 0, 1, 2, 0]]
    assert scoring.best_path(frames) == (1, 1, 2)


def test_match_score_is_high_when_the_target_beats_its_rivals():
    assert scoring.match_score([-1.0], [-9.0, -9.0]) == pytest.approx(8 - math.log(2))
    assert scoring.match_score([-9.0, -2.0], [-1.0]) == pytest.approx(-1.0, abs=0.01)
    assert scoring.match_score([-math.inf], [-1.0]) == -math.inf
