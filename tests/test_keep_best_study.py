"""scripts/run_keep_best_study.py: the offline keep-best is the shipped one.

The study behind issue #5 never calls ``ILAPredistorter.fit``. It runs
the loop to its full length once, records what every pass read, and
applies each candidate check to the record afterwards, which is what
makes its comparisons paired. Every number it backs in ``ila.py``
therefore rests on one claim: that its loop and its ``kept`` decide as
``fit`` decides. This pins that claim on the issue's own cell.
"""

import importlib.util
from pathlib import Path

import numpy as np
import pytest

from padpd.dpd import ILAPredistorter

SCRIPT = (Path(__file__).resolve().parent.parent / "scripts"
          / "run_keep_best_study.py")


@pytest.fixture(scope="module")
def study():
    spec = importlib.util.spec_from_file_location("keep_best_study", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_sets_are_the_ones_the_docstring_counts(study):
    sizes = {name: len(jobs) for name, jobs in study._sets().items()}
    assert sizes == {"grid": 1360, "os8": 112, "masks": 144, "short": 320,
                     "lowos": 224, "models": 702, "scatter": 16}
    noisy = [j for j in study._sets()["grid"] if j["kind"] != "none"]
    assert len(noisy) == 1308              # "the 1308 noisy runs" in ila.py


def test_the_offline_check_decides_as_fit_does(study):
    """Issue #5's cell: ReferencePA at drive 0.14 behind a fixed slow
    phase noise with a -28 dB floor, 80 MHz 256-QAM, 20 symbols."""
    job = study._job("grid", 0.14, "pn_slow", study.FIXED, -28, 7, n_max=4)
    t = study.trajectory(job)
    assert study.kept(t, study.NMSE, 4) == (4, 5)        # runs to the bound
    assert study.kept(t, study.SPECTRUM, 4) == (2, 4)    # one pass sooner
    assert study.kept(t, study.NMSE, 2) == (2, 3)

    wf, _ = study._waves(job)
    for check, keys in (("nmse", study.NMSE),
                        ("spectrum", study.SPECTRUM)):
        device = study._device(job, wf.x, wf.sample_rate_hz)
        ila = ILAPredistorter(n_iterations=4, keep_best_check=check)
        ila.fit(device, wf.x)
        k, passes = study.kept(t, keys, 4)
        assert ila.best_iteration == k
        assert len(ila.check_history) == passes
        np.testing.assert_allclose(
            ila.check_history,
            [[r[key] for key in keys] for r in t["rd"][:passes]],
            atol=1e-9)

    # what the truth says about the two choices: the NMSE check's model
    # is behind on both metrics, the spectrum check's is the best of the
    # four (noise-free PA, held-out waveform; measured 2026-12-24)
    evm, adj = study.regret(t, 4)
    assert evm > 8.0 and adj > 4.0          # measured 12.3 and 5.8 dB
    assert max(study.regret(t, 2)) < 0.5    # measured 0.0 and 0.0 dB
