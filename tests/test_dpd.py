import numpy as np
import pytest

from padpd.dpd import ILAPredistorter
from padpd.metrics import aclr, evm_of_signal
from padpd.pa import GMPModel, ReferencePA, nmse_db
from padpd.waveform import OFDMConfig, generate_ofdm


@pytest.fixture(scope="module")
def setup():
    cfg = OFDMConfig(bandwidth_hz=80e6, qam_order=1024, n_symbols=8, seed=33)
    wf = generate_ofdm(cfg)
    pa = ReferencePA()
    dpd = ILAPredistorter(n_iterations=2).fit(pa, wf.x)
    return wf, pa, dpd


def test_dpd_improves_nmse(setup):
    wf, pa, dpd = setup
    g = dpd.target_gain
    e_raw = nmse_db(g * wf.x, pa(wf.x))
    e_dpd = nmse_db(g * wf.x, dpd.linearize(pa, wf.x))
    assert e_dpd < e_raw - 15
    assert e_dpd < -40


def test_dpd_improves_evm(setup):
    wf, pa, dpd = setup
    e_raw = evm_of_signal(pa(wf.x), wf).db
    e_dpd = evm_of_signal(dpd.linearize(pa, wf.x), wf).db
    assert e_dpd < e_raw - 15
    assert e_dpd < -40


def test_dpd_improves_aclr(setup):
    wf, pa, dpd = setup
    fs = wf.sample_rate_hz
    bw = wf.config.bandwidth_hz
    raw = aclr(pa(wf.x), fs, bw)
    lin = aclr(dpd.linearize(pa, wf.x), fs, bw)
    assert lin["lower_dbc"] < raw["lower_dbc"] - 10
    assert lin["upper_dbc"] < raw["upper_dbc"] - 10


def test_dpd_generalizes_to_unseen_signal(setup):
    _, pa, dpd = setup
    cfg = OFDMConfig(bandwidth_hz=80e6, qam_order=1024, n_symbols=8, seed=77)
    wf2 = generate_ofdm(cfg)
    e_raw = evm_of_signal(pa(wf2.x), wf2).db
    e_dpd = evm_of_signal(dpd.linearize(pa, wf2.x), wf2).db
    assert e_dpd < e_raw - 15


def test_fit_measured_linearizes(setup):
    """Single-shot data-driven ILA (OpenDPD protocol) also linearizes."""
    wf, pa, _ = setup
    dpd = ILAPredistorter().fit_measured(wf.x, pa(wf.x))
    e_raw = evm_of_signal(pa(wf.x), wf).db
    e_dpd = evm_of_signal(dpd.linearize(pa, wf.x), wf).db
    assert e_dpd < e_raw - 15


def test_unfitted_dpd_raises():
    with pytest.raises(RuntimeError):
        ILAPredistorter()(np.zeros(8, dtype=complex))


# ------------------------------------------------- iteration divergence
# Issue #4 (mmw60_trx, then reproduced here): a fixed second ILA iteration
# loses the first one's result near saturation. Numbers measured
# 2026-11-11 on 80 MHz 256-QAM, 8 symbols, seed 0, default GMP.

@pytest.fixture(scope="module")
def wf256():
    return generate_ofdm(OFDMConfig(bandwidth_hz=80e6, qam_order=256,
                                    n_symbols=8, seed=0))


def _evm(pa, ila, wf):
    return evm_of_signal(pa(ila(wf.x)), wf).db


def test_near_saturation_the_best_iteration_is_kept(wf256):
    pa = ReferencePA(drive=0.18)
    fixed = ILAPredistorter(n_iterations=2, keep_best=False).fit(pa, wf256.x)
    best = ILAPredistorter(n_iterations=2).fit(pa, wf256.x)
    assert best.best_iteration == 1
    assert _evm(pa, best, wf256) < _evm(pa, fixed, wf256) - 6
    # measured -38.3 vs -28.7 dB


def test_at_the_default_drive_the_result_is_unchanged(wf256):
    """Iterating still helps away from saturation; keeping the best must
    then keep the last, i.e. the same model as the fixed loop."""
    pa = ReferencePA()                                   # drive 0.14
    fixed = ILAPredistorter(n_iterations=2, keep_best=False).fit(pa, wf256.x)
    best = ILAPredistorter(n_iterations=2).fit(pa, wf256.x)
    assert best.best_iteration == 2
    np.testing.assert_array_equal(best(wf256.x), fixed(wf256.x))  # -67.2


def test_diverging_iterations_stop_early(wf256):
    calls = []

    def pa(u):
        calls.append(1)
        return ReferencePA(drive=0.22)(u)

    ila = ILAPredistorter(n_iterations=4).fit(pa, wf256.x)
    # pass 0 (no DPD), pass 1 checks model 1, pass 2 finds model 2 worse
    assert len(calls) == 3 and len(ila.history) == 3
    assert ila.best_iteration == 1
    assert ila.history[2] > ila.history[1]               # -9.8 vs -22.0


def test_keep_best_off_is_the_fixed_loop(wf256):
    calls = []

    def pa(u):
        calls.append(1)
        return ReferencePA()(u)

    ila = ILAPredistorter(n_iterations=3, keep_best=False).fit(pa, wf256.x)
    assert len(calls) == 3                               # no extra check pass
    assert ila.best_iteration == 3 and len(ila.history) == 3


def test_a_close_later_iteration_is_not_thrown_away():
    """The check is training-signal NMSE; within 1 dB it does not rank two
    good iterations the way validation EVM does. Measured 2026-11-11 at
    320 MHz / 4096-QAM, 10 symbols, drive 0.14: iteration 2 checks 0.7 dB
    worse (-57.9 vs -58.6) but validates 1.2 dB better (-64.2 vs -63.0)."""
    def wf(seed):
        return generate_ofdm(OFDMConfig(bandwidth_hz=320e6, qam_order=4096,
                                        n_symbols=10, seed=seed))
    train, val = wf(0), wf(1)
    pa = ReferencePA()
    ila = ILAPredistorter(n_iterations=2).fit(pa, train.x)
    assert ila.history[2] > ila.history[1]              # checks worse ...
    assert ila.best_iteration == 2                      # ... and is kept
    assert evm_of_signal(pa(ila(val.x)), val).db < -63.5   # measured -64.2
    strict = ILAPredistorter(n_iterations=2, keep_best_tol_db=0.0)
    strict.fit(pa, train.x)
    assert strict.best_iteration == 1


# ---------------------------------------------- noise floor in the check
# Issue #5 (array_tx): the check compares what it observes, so a noise
# floor above the distortion pins the NMSE and the divergence shows in
# the adjacent channel first. The setup below is the issue's script:
# ReferencePA behind a fixed slow LO phase noise of 0.04 rad rms, 80 MHz
# 256-QAM, 20 symbols, seed 0, default GMP. Numbers measured 2026-12-24
# (numpy 2.5.3, scipy 1.18.1); they match the issue's to 0.01 dB.

@pytest.fixture(scope="module")
def issue5():
    from scipy import signal as sig
    wf = generate_ofdm(OFDMConfig(bandwidth_hz=80e6, qam_order=256,
                                  n_symbols=20, seed=0))
    fs, bw = wf.sample_rate_hz, 80e6
    pole = np.exp(-2 * np.pi * (bw / 200) / fs)       # corner at BW/200
    ph = sig.lfilter([1.0], [1.0, -pole],
                     np.random.default_rng(7).standard_normal(wf.x.size))
    rot = np.exp(1j * 0.04 * ph / ph.std())

    def device(drive):
        pa = ReferencePA(drive=drive)
        return lambda u: pa(u) * rot

    def worst_aclr(y):
        a = aclr(y, fs, bw)
        return max(a["lower_dbc"], a["upper_dbc"])

    return wf, device, worst_aclr


def test_a_noise_floor_hides_the_divergence_from_the_nmse_check(issue5):
    """The blind spot, pinned so it cannot be "fixed" by accident: with
    a bound of 4 the default check sees four passes within 0.23 dB of
    each other and keeps the last, whose spectrum is the worst."""
    wf, device, worst_aclr = issue5
    pa = device(0.14)
    two = ILAPredistorter(n_iterations=2).fit(pa, wf.x)
    four = ILAPredistorter(n_iterations=4).fit(pa, wf.x)
    assert two.best_iteration == 2 and four.best_iteration == 4
    np.testing.assert_allclose(
        four.history, [-18.00, -27.88, -27.93, -27.86, -27.70], atol=0.02)
    a2, a4 = worst_aclr(pa(two(wf.x))), worst_aclr(pa(four(wf.x)))
    assert a2 < -47.4                                 # measured -47.69
    assert a4 > a2 + 3.5                              # measured -43.77
    assert four.check_history == [(e,) for e in four.history]


def test_the_spectrum_check_stops_where_the_spectrum_turns(issue5):
    wf, device, worst_aclr = issue5
    calls = []
    inner = device(0.14)

    def pa(u):
        calls.append(1)
        return inner(u)

    two = ILAPredistorter(n_iterations=2).fit(inner, wf.x)
    ila = ILAPredistorter(n_iterations=4, keep_best_check="spectrum")
    ila.fit(pa, wf.x)
    # pass 3 measures model 3: NMSE 0.07 dB worse, adjacent leakage
    # 2.14 dB worse (-49.54 -> -47.40), so the loop ends one pass
    # before the NMSE check's and model 2 stays
    assert ila.best_iteration == 2 and len(calls) == 4
    nmse, leak = zip(*ila.check_history, strict=True)
    assert nmse == tuple(ila.history)
    assert abs(nmse[3] - nmse[2]) < 0.2               # measured 0.07
    assert leak[3] > leak[2] + 1.5                    # measured 2.14
    np.testing.assert_array_equal(ila(wf.x), two(wf.x))
    assert worst_aclr(inner(ila(wf.x))) < -47.4       # measured -47.69


def test_the_blind_spot_reaches_the_default_bound_at_higher_drive(issue5):
    """At drive 0.16 it does not take a raised bound: iteration 2 reads
    0.63 dB worse on the NMSE (inside the tolerance) and 6.35 dB worse
    in the adjacent channel. The default keeps it."""
    wf, device, worst_aclr = issue5
    pa = device(0.16)
    nmse = ILAPredistorter().fit(pa, wf.x)
    spec = ILAPredistorter(keep_best_check="spectrum").fit(pa, wf.x)
    assert nmse.best_iteration == 2 and spec.best_iteration == 1
    assert nmse.history[2] - nmse.history[1] < 1.0    # measured 0.63
    a_nmse = worst_aclr(pa(nmse(wf.x)))               # measured -39.31
    a_spec = worst_aclr(pa(spec(wf.x)))               # measured -45.31
    assert a_spec < a_nmse - 5.0
    clean = ReferencePA(drive=0.16)       # the PA itself, noise removed
    assert (evm_of_signal(clean(spec(wf.x)), wf).db   # measured -40.61
            < evm_of_signal(clean(nmse(wf.x)), wf).db - 2.0)     # -37.66


def test_a_small_predistorter_leaves_the_same_blind_spot_without_noise(
        issue5):
    """The floor need not be noise. A memoryless 5-coefficient GMP
    cannot fit this PA's inverse; its residual pins the NMSE at -20 dB
    exactly as a noise floor would, and at drive 0.18 the second
    iteration's 3.5 dB of extra leakage costs the NMSE 0.19 dB."""
    wf, _, worst_aclr = issue5
    pa = ReferencePA(drive=0.18)

    def small():
        return GMPModel(order=5, memory_depth=1, lag_memory=0,
                        lead_memory=0)

    nmse = ILAPredistorter(model_factory=small).fit(pa, wf.x)
    spec = ILAPredistorter(model_factory=small,
                           keep_best_check="spectrum").fit(pa, wf.x)
    assert nmse.best_iteration == 2 and spec.best_iteration == 1
    assert nmse.history[2] - nmse.history[1] < 0.5    # measured 0.19
    a_nmse = worst_aclr(pa(nmse(wf.x)))               # measured -37.36
    a_spec = worst_aclr(pa(spec(wf.x)))               # measured -40.69
    assert a_spec < a_nmse - 2.5
    assert (abs(evm_of_signal(pa(spec(wf.x)), wf).db
                - evm_of_signal(pa(nmse(wf.x)), wf).db) < 0.5)
    # measured -20.22 vs -20.11


@pytest.mark.parametrize("drive", [0.14, 0.18, 0.22])
def test_without_noise_the_spectrum_check_changes_nothing(wf256, drive):
    """It reads more of the same pass, and with nothing hiding the NMSE
    the extra reading must not speak first: same passes, same model, at
    the default drive, where iterating helps, and where it diverges."""
    pa = ReferencePA(drive=drive)
    for bound in (2, 4):
        nmse = ILAPredistorter(n_iterations=bound).fit(pa, wf256.x)
        spec = ILAPredistorter(n_iterations=bound,
                               keep_best_check="spectrum").fit(pa, wf256.x)
        assert spec.best_iteration == nmse.best_iteration
        assert spec.history == nmse.history
        np.testing.assert_array_equal(spec(wf256.x), nmse(wf256.x))


def test_the_spectrum_check_keeps_the_close_later_iteration_too():
    """The 0.7 dB case above (320 MHz / 4096-QAM, 10 symbols): the
    added reading moves by +0.09 dB there, so iteration 2 is kept. A
    reading of the error outside the band would not do: it is 1.7 dB
    worse at iteration 2, and stops on the better model."""
    train = generate_ofdm(OFDMConfig(bandwidth_hz=320e6, qam_order=4096,
                                     n_symbols=10, seed=0))
    ila = ILAPredistorter(keep_best_check="spectrum")
    ila.fit(ReferencePA(), train.x)
    assert ila.best_iteration == 2
    _, leak = zip(*ila.check_history, strict=True)
    assert leak[2] - leak[1] < 0.5            # measured -63.95 vs -64.04


def test_white_noise_blinds_both_checks(issue5):
    """What the spectrum check does not fix. White noise fills the
    adjacent channel as it fills the band, so at a -28 dB floor every
    reading is pinned and both checks run to the bound - on the
    noise-free PA, 2.3 dB of ACLR behind where a bound of 2 stops."""
    wf, _, worst_aclr = issue5
    clean = ReferencePA(drive=0.14)

    def fit(bound, check):
        rng = np.random.default_rng(7)

        def pa(u):
            y = clean(u)
            s = np.sqrt(np.mean(np.abs(y) ** 2) * 10 ** (-28 / 10) / 2)
            return y + s * (rng.standard_normal(y.size)
                            + 1j * rng.standard_normal(y.size))

        ila = ILAPredistorter(n_iterations=bound, keep_best_check=check)
        return ila.fit(pa, wf.x)

    nmse, spec = fit(4, "nmse"), fit(4, "spectrum")
    assert nmse.best_iteration == 4 and spec.best_iteration == 4
    spread = np.ptp(np.array(spec.check_history[1:]), axis=0)
    assert spread.max() < 0.5                     # measured 0.21 / 0.31
    a4 = worst_aclr(clean(spec(wf.x)))                # measured -43.16
    a2 = worst_aclr(clean(fit(2, "spectrum")(wf.x)))  # measured -45.49
    assert a4 > a2 + 1.5


def test_the_spectrum_check_needs_room_for_the_adjacent_channels():
    """fit gets no sample rate, so the bands come from x's own spectrum;
    an x that fills its Nyquist band has no adjacent channel to read,
    and the check says so instead of reading noise."""
    def x(oversampling):
        return generate_ofdm(OFDMConfig(
            bandwidth_hz=80e6, qam_order=256, n_symbols=4, seed=0,
            oversampling=oversampling)).x
    ila = ILAPredistorter(keep_best_check="spectrum")
    with pytest.raises(ValueError, match="no room"):
        ila.fit(ReferencePA(), x(1))
    assert ila.fit(ReferencePA(), x(2)).best_iteration == 2
    ILAPredistorter().fit(ReferencePA(), x(1))        # default: no demand


def test_an_unknown_check_is_rejected():
    with pytest.raises(ValueError, match="keep_best_check"):
        ILAPredistorter(keep_best_check="aclr")
