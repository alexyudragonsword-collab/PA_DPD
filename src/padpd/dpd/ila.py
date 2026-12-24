"""Indirect Learning Architecture (ILA) digital predistortion.

Classic industrial flow:

    1. Drive the PA with u(n) (initially u = x).
    2. Fit a post-inverse model:  y(n)/G  ->  u(n)   (G = target linear gain)
    3. Copy the post-inverse in front of the PA as the predistorter and
       iterate with u = DPD(x).

The predistorter can be any trainable :class:`~padpd.pa.PAModel`
(GMP by default). The ``pa`` argument is a black box callable — the
ReferencePA today, a Cadence/measurement replay tomorrow.

Iterating is not monotone. Near saturation the first predistorter asks
for peaks the PA cannot deliver; the next post-inverse is then fitted
outside the range it was trained on and the error grows with every pass.
GMP-ILA on ReferencePA, 80 MHz 256-QAM, EVM after 1 / 2 / 4 iterations:
drive 0.14 -63.5 / -67.2 / -65.5 dB, but drive 0.18 -38.3 / -28.7 /
-22.6 and drive 0.22 -24.6 / -11.2 / +1.9 (measured 2026-11-11; issue
#4, where mmw60_trx saw the same on a soft-compressing Rapp PA). A fixed
iteration count therefore published a divergence as "this operating
point cannot be linearized" (docs/05 section 2.2). ``fit`` now measures
every predistorter on the PA and stops once an iteration is clearly worse
than the best so far, keeping the last one that was not.

"Clearly" is ``keep_best_tol_db`` (1 dB). The check is the NMSE on the
training signal, and near the floor it does not rank two good iterations
the way the validation EVM does: at 320 MHz / 4096-QAM, 10 symbols,
drive 0.14, iteration 2 read 0.7 dB worse on the check (-57.9 vs -58.6)
but 1.2 dB better in validation EVM (-64.2 vs -63.0). So a later
iteration within the tolerance is kept; one beyond it is a divergence
(at 20 symbols the same setup read 7.8 dB worse, and keeping iteration 1
moves the validation EVM from -50.4 to -58.0 dB).

What the check cannot see (issue #5, reported by array_tx; measured
2026-12-24 on 1360 loops run to 6 iterations - ReferencePA and a Rapp
PA, 80-320 MHz, slow LO phase noise and white noise at -20 to -50 dB,
fixed and redrawn per pass, 5 seeds - and 1500 more for oversampling,
capture length and other predistorter models; "behind" is always against
the best of the six, on the noise-free PA and a held-out waveform;
scripts/run_keep_best_study.py records the loops and prints every share
and count from here on, and tests/test_dpd.py pins the issue's own
case). A check compares readings of observed passes, so a floor in the
observation hides what lies under it: a divergence has to add about a
quarter of the floor's power before the NMSE moves by 1 dB. The first
place it shows is the adjacent channel. ReferencePA at drive 0.14 behind
a fixed slow phase noise of 0.04 rad rms (floor -28 dB), 80 MHz 256-QAM,
20 symbols: four passes read -27.88 / -27.93 / -27.86 / -27.70 dB while
the output's ACLR goes -47.41 / -47.69 / -46.15 / -43.77 dBc. With
``n_iterations=4`` the loop runs to the bound and keeps the worst
spectrum, 3.91 dB behind the best pass (3.4-3.9 dB over five noise
seeds). The floor need not be noise: a predistorter too small to fit the
inverse leaves a residual that pins the NMSE the same way (5-coefficient
memoryless GMP, no noise, drive 0.16-0.20: iteration 2 is kept with
0.8-3.6 dB worse ACLR than iteration 1 and the same EVM).

Where the blind zone is, by drive (the floor is the NMSE the noise alone
sets; 10 runs per cell; slow phase noise, white noise within one 4 dB
step of it):

    drive 0.12   none: nothing diverges, the bound is reached harmlessly
    drive 0.14   floor >= -40 dB, and only with n_iterations > 2
                 (iteration 2 is the best one there)
    drive 0.16   floor >= -28 dB, already at the default bound of 2:
                 under phase noise iteration 2 is kept where 1 has
                 2.5-5.7 dB better ACLR (white noise: 0.8 dB)
    drive 0.17   floor >= -24 dB
    drive 0.18   floor >= -20 dB
    drive 0.20   none under phase noise up to the -20 dB tested; under
                 white noise at -20 dB iteration 2 is kept in 8 runs of
                 10, about 1 dB behind

Do not raise ``n_iterations`` above 2 when the observation is noisy. It
buys nothing - the best of six iterations beat the best of two by 0.01
to 0.15 dB on average - and every step up costs: the kept model was more
than 1 dB behind (EVM or ACLR) in 12 % of the 1308 noisy runs at a bound
of 2, 23 % at 3, 26 % at 4, 28 % at 6. Dropping the check is worse: a
fixed two passes was more than 1 dB behind in 63 %, because it ships the
near-saturation divergence the check exists for.

``keep_best_check="spectrum"`` adds one reading of the same pass: the
power in the worse adjacent channel of the observed output, relative to
the power in the signal band. The NMSE is compared as before, and the
loop also ends when that leakage is more than the tolerance above its
own best. It can therefore only stop sooner. What it does, on the same
runs:

- Phase noise (606 runs): more than 1 dB behind in 17 -> 11 % at a
  bound of 2 and 29 -> 12 % at 4. The noisy output's own ACLR was more
  than 1 dB behind its best pass in 9 % and 25 %, and in none with the
  check (worst 0.9 dB). At a -20 dB floor the phase-noise skirt covers
  the adjacent channel too: at drive 0.14 it stops one pass sooner in 6
  runs of 10 and is still 2-3 dB behind.
- White noise (702 runs): next to nothing, 8.4 -> 8.1 % and 23 -> 22 %.
  White noise fills the adjacent channel as it fills the band, so the
  leakage is pinned with the NMSE.
- All 1308 at a bound of 4: a model more than 1 dB better than the NMSE
  check's in 157 runs, more than 1 dB worse in 6 (five at floors of -45
  / -50 dB, where it stops a pass early and gives up 1.4-3.1 dB of an
  EVM near -60 dB), better on one metric and worse on the other in 11;
  at a bound of 2, 45 / 6 / 14. Still no licence to raise the bound:
  9 % more than 1 dB behind at 2, 17 % at 4.
- No noise, default GMP: the same iteration as the NMSE check in every
  run tried (52 + 8 at 2x and 3x oversampling + 192 short captures), the
  0.7 dB case included. Other predistorter models, no noise (54 runs):
  different in 10, each time because the leakage rose by more than 1 dB.
  At bounds up to 4 the kept model's ACLR is better each time (0.3-3.8
  dB) with the EVM within 0.8 dB; at a bound of 6 one run gives up 1.1
  dB of ACLR for 1.0 dB of EVM. With noise (648 runs, small GMP / MP /
  DDR / a GMP with the wrong tap spacing): 32 -> 18.5 % and 43 -> 25 %;
  more than 1 dB worse than the NMSE check on one metric in 3 and 6
  runs, each of them more than 1 dB better on the other.
- Short captures (4 and 8 symbols, 320 runs): 38 -> 33 % and 44 -> 38 %.

Which reading is added changes the result; this one is a choice, not
"the" fix, and these were weighed against it:

- The error inside the signal band as a third reading. It is what sees
  a little further into white noise (a quarter of it falls in band at 4x
  oversampling): 23 -> 19 % at a bound of 4 where the leakage alone
  gives 22 %. But without noise it disagrees with the NMSE whenever a
  pass trades in-band for out-of-band error, and it ended the loop
  early in 15 of the 54 other-model runs where the leakage alone does
  in 10: at a bound of 2, with DDR predistorters for 1.1-1.7 dB of EVM
  at 0.7-0.8 dB of ACLR, and with a mis-spaced GMP for 2.3-4.6 dB of
  EVM at 3.4-11.3 dB of ACLR. Not read.
- The error outside the band, or the output beyond the adjacent
  channel. Both look better under noise and break the noise-free
  behaviour: they move by more than 1 dB at -60 to -70 dBc while the
  held-out EVM is still improving, changed up to 4 of the 52 noise-free
  runs and lost 0.7 / 1.1 / 2.7 dB of EVM in three. Reading the two
  adjacent channels separately instead of the worse one changed one,
  the 0.7 dB case. Not read.
- The alternate channel. At 8x oversampling the pass with the best ACLR1
  was not the pass with the best ACLR2 in 24 % of 108 noisy runs (one of
  them: ACLR1 -49.4 / -50.2 dBc but ACLR2 -69.2 / -63.0 dBc), a check on
  ACLR1 and a check on ACLR2 kept different passes in 11 %, and the
  ACLR1 check left 1.0 dB of ACLR2 on average (up to 7.7). No single
  pass wins both, so no reading can; this one reads the first.
- A smaller tolerance. On the NMSE, 0.5 dB changes 2 of the 52
  noise-free runs and 0 changes 13, the 0.7 dB case among them; and
  under slow phase noise redrawn per pass the NMSE of one unchanged
  predistorter scatters by up to 0.23 dB rms (1.0 dB peak to peak in
  30 reads), so a tolerance near that turns scatter into decisions. The
  leakage reading is steadier (0.01-0.07 dB rms) and 0.5 dB on it alone
  would give 17 -> 14 % at a bound of 4, but 9.3 -> 8.6 % at 2 and, under
  redrawn phase noise, 17.5 -> 20.0 %. One tolerance, 1 dB, for both.

``fit_measured`` is one shot from a recorded pair: there is no second
pass to compare with, and none of this applies to it.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
from scipy import signal as sig

from ..pa.base import PAModel
from ..pa.gmp import GMPModel

CHECKS = ("nmse", "spectrum")

# The spectrum check's bands, all derived from x (see _bands).
_NPERSEG = 4096          # PSD segment, the same as metrics.aclr
_OCCUPIED = 0.99         # power fraction that defines the occupied band
_GUARD = 0.025           # widen it by this fraction of its width per side
_ROOM = 0.4              # least adjacent channel below Nyquist, per side


def _error_db(y: np.ndarray, ref: np.ndarray) -> float:
    """NMSE of the observed PA output against the linear target, dB."""
    err = np.mean(np.abs(y - ref) ** 2) / np.mean(np.abs(ref) ** 2)
    return float(10 * np.log10(max(err, 1e-300)))


def _psd(v: np.ndarray) -> np.ndarray:
    _, p = sig.welch(v, fs=1.0, nperseg=min(_NPERSEG, len(v)),
                     return_onesided=False, detrend=False)
    return p


def _bands(x: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Where the signal and its two adjacent channels are, from x alone.

    ``fit`` is given a PA and a signal, no sample rate and no bandwidth,
    and a leakage reading has to know where to look. The channels of an
    ACLR are defined relative to the signal's own width, so they can be
    placed on a normalized frequency axis: the occupied band is the
    interval holding 99 % of x's power, widened by 2.5 % of its width
    per side (so it ends in the guard band rather than on the last
    tones), and an adjacent channel is one such width on either side.
    Returns boolean masks on the PSD grid: in-band, lower, upper.

    The alternative is two more arguments, fs and bandwidth. They
    would put the channels on a standard's raster, but every caller
    of ``fit`` (and every vendored copy of it) would have to grow
    them, and a wrong pair fails silently: a band placed inside the
    signal reads nothing and the check quietly decides as the NMSE
    check does (measured with the guard set to 0). Inferring cannot
    be mis-set. On 960 noisy runs behind issue #5 this reading and
    metrics.aclr given the true fs and bandwidth chose the same
    iteration in 98-99 %, and guards of 2.5 / 5 / 10 % decided nearly
    alike (24 / 29 / 29 % of 144 runs more than 1 dB behind at a bound
    of 4, against 42 % for the NMSE check and for a guard of 0).

    The price: the bands follow x's spectrum, not a channel raster; a
    gap inside a multi-carrier x counts as in-band; and x must leave
    room - 0.4 of an adjacent channel below Nyquist on each side,
    which a 2x oversampled OFDM signal just has (0.48-0.49 at 80 to
    320 MHz, 0.51 at 20 MHz). Measured at 2x, 3x, 4x and 8x; at 2x,
    with half a channel to read, it is still ahead of the NMSE check
    but by less (108 noisy runs, bound of 4: more than 1 dB behind in
    19 % against 25 %; at 3x, 16 % against 32 %). Below that it
    refuses rather than read a sliver.
    """
    p = _psd(x)
    f = np.fft.fftfreq(p.size)
    order = np.argsort(f)
    c = np.cumsum(p[order]) / p.sum()
    tail = (1 - _OCCUPIED) / 2
    lo = f[order][min(np.searchsorted(c, tail), p.size - 1)]
    hi = f[order][min(np.searchsorted(c, 1 - tail), p.size - 1)]
    lo, hi = lo - _GUARD * (hi - lo), hi + _GUARD * (hi - lo)
    w = hi - lo
    in_band = (f >= lo) & (f < hi)
    lower = (f >= lo - w) & (f < lo)
    upper = (f >= hi) & (f < hi + w)
    if (w <= 0 or min(lo + 0.5, 0.5 - hi) < _ROOM * w
            or not lower.any() or not upper.any()):
        raise ValueError(
            "keep_best_check='spectrum' reads the adjacent channels, and "
            f"x leaves no room for them: its occupied band is {w:.3f} of "
            "the sample rate. Oversample x 2x or more, or use "
            "keep_best_check='nmse'")
    return in_band, lower, upper


def _spectrum_reader(x: np.ndarray):
    """The two readings of the spectrum check, each in dB: the NMSE, and
    the power in the worse adjacent channel of the observed output
    relative to the power in the signal band."""
    in_band, lower, upper = _bands(x)

    def read(y: np.ndarray, ref: np.ndarray) -> tuple[float, ...]:
        py = _psd(y)
        leak = max(py[lower].sum(), py[upper].sum()) / py[in_band].sum()
        return (_error_db(y, ref),
                float(10 * np.log10(max(leak, 1e-300))))

    return read


def _nmse_reader(y: np.ndarray, ref: np.ndarray) -> tuple[float, ...]:
    return (_error_db(y, ref),)


class ILAPredistorter:
    def __init__(self, model_factory: Callable[[], PAModel] | None = None,
                 n_iterations: int = 2,
                 target_gain: complex | None = None,
                 fit_kwargs: dict | None = None,
                 keep_best: bool = True,
                 keep_best_tol_db: float = 1.0,
                 keep_best_check: str = "nmse"):
        """``target_gain`` fixes the linearization target G in y ≈ G*x.

        By default G is estimated as the least-squares scalar gain of the
        first PA pass. Pass an explicit value to use another convention
        (e.g. OpenDPD's peak-amplitude ratio, ``target_gain_opendpd``).

        ``fit_kwargs`` are forwarded to the post-inverse model's ``fit``
        (e.g. ``{"regularization": 1e-9}`` for ridge-stabilized LS on
        ill-conditioned measured data).

        ``keep_best`` (default) measures each predistorter on the PA -
        the NMSE of pa(dpd(x)) against G*x on the training signal. A
        model more than ``keep_best_tol_db`` worse than the best so far
        ends the loop and the previous kept model stays; otherwise the
        newest model is kept (the module docstring says why not the
        minimum). That costs one PA pass more than ``n_iterations``
        (the last model's own check); the other checks are the next
        iteration's pass anyway. ``n_iterations`` becomes an upper
        bound. ``False`` restores the fixed-count loop exactly: the
        last model, no extra pass. After ``fit``, ``history`` holds the
        observed error per pass (``history[0]`` is without DPD) and
        ``best_iteration`` the 1-based iteration whose model was kept.

        ``keep_best_check`` chooses what "worse" is measured on.
        ``"nmse"`` (default) is that single number. ``"spectrum"`` adds
        one reading taken from the same pass - the worse adjacent
        channel's power in the observed output - and ends the loop when
        either is more than ``keep_best_tol_db`` above its own best so
        far. It therefore never runs longer than ``"nmse"``. Use it
        when the observation carries a floor the NMSE cannot see under
        (in-band noise such as LO phase noise, or a predistorter too
        small for the PA), and see the module docstring for what
        neither check can see. The channels are placed from x's own
        spectrum (:func:`_bands`), so x must be oversampled 2x or more;
        ``fit`` raises ``ValueError`` when it is not.
        ``check_history`` holds the compared readings per pass:
        ``(nmse,)`` or ``(nmse, adjacent leakage)``.
        """
        if keep_best_check not in CHECKS:
            raise ValueError(f"keep_best_check must be one of {CHECKS}, "
                             f"got {keep_best_check!r}")
        self.model_factory = model_factory or GMPModel
        self.n_iterations = n_iterations
        self.keep_best = keep_best
        self.keep_best_tol_db = float(keep_best_tol_db)
        self.keep_best_check = keep_best_check
        self.history: list[float] = []
        self.check_history: list[tuple[float, ...]] = []
        self.best_iteration: int | None = None
        self.dpd_model: PAModel | None = None
        self.target_gain: complex | None = target_gain
        self.fit_kwargs = fit_kwargs or {}

    def fit(self, pa: Callable[[np.ndarray], np.ndarray],
            x: np.ndarray) -> ILAPredistorter:
        """Learn the predistorter against a black-box PA on signal ``x``."""
        if not self.keep_best:
            return self._fit_fixed(pa, x)
        read = (_spectrum_reader(x) if self.keep_best_check == "spectrum"
                else _nmse_reader)
        tol = self.keep_best_tol_db
        u = x
        self.history = []
        self.check_history = []
        best = None                      # per reading: lowest so far, dB
        kept = None                      # (model, iteration)
        for it in range(self.n_iterations + 1):
            y = pa(u)
            if it == 0 and self.target_gain is None:
                # Target linear gain: least-squares scalar of the first pass.
                self.target_gain = complex(np.vdot(x, y) / np.vdot(x, x))
            err = read(y, self.target_gain * x)
            self.history.append(err[0])
            self.check_history.append(err)
            if it > 0:                   # this pass measured model `it`
                if best is not None and any(
                        e > b + tol for e, b in zip(err, best, strict=True)):
                    break                # diverging: later passes only worsen
                best = err if best is None else tuple(
                    min(b, e) for e, b in zip(err, best, strict=True))
                kept = (self.dpd_model, it)
            if it == self.n_iterations:
                break
            model = self.model_factory()
            model.fit(y / self.target_gain, u, **self.fit_kwargs)
            self.dpd_model = model
            u = model(x)
        self.dpd_model, self.best_iteration = kept
        return self

    def _fit_fixed(self, pa, x) -> ILAPredistorter:
        """The fixed-count loop: keep the last model, never measure it."""
        u = x
        self.history = []
        self.check_history = []
        for it in range(self.n_iterations):
            y = pa(u)
            if it == 0 and self.target_gain is None:
                self.target_gain = complex(np.vdot(x, y) / np.vdot(x, x))
            self.history.append(_error_db(y, self.target_gain * x))
            model = self.model_factory()
            model.fit(y / self.target_gain, u, **self.fit_kwargs)
            self.dpd_model = model
            if it < self.n_iterations - 1:   # final pass's u is never used
                u = model(x)
        self.best_iteration = self.n_iterations
        return self

    def fit_measured(self, x: np.ndarray, y: np.ndarray) -> ILAPredistorter:
        """Single-shot ILA from a measured input/output pair.

        Fits the post-inverse directly on measured data (y/G -> x) without
        running any PA model in the loop — the protocol used by OpenDPD's
        classical benchmark. Use this when you have a captured dataset but
        no executable PA; use :meth:`fit` when a PA (model or testbench)
        can be driven iteratively.
        """
        if self.target_gain is None:
            self.target_gain = complex(np.vdot(x, y) / np.vdot(x, x))
        model = self.model_factory()
        model.fit(y / self.target_gain, x, **self.fit_kwargs)
        self.dpd_model = model
        return self

    def __call__(self, x: np.ndarray) -> np.ndarray:
        """Predistort a signal."""
        if self.dpd_model is None:
            raise RuntimeError("predistorter is not fitted; call fit() first")
        return self.dpd_model(x)

    def linearize(self, pa: Callable[[np.ndarray], np.ndarray],
                  x: np.ndarray) -> np.ndarray:
        """Convenience: PA output with DPD applied, i.e. pa(dpd(x))."""
        return pa(self(x))

    def save(self, path: str) -> None:
        """Persist the fitted predistorter (model + target gain) as .npz.

        Only linear-in-parameters models (coeffs + get_config) persist
        here; a neural predistorter saves through its own ``save()``.
        """
        if self.dpd_model is None:
            raise RuntimeError("predistorter is not fitted; nothing to save")
        if getattr(self.dpd_model, "coeffs", None) is None:
            raise TypeError(
                f"{type(self.dpd_model).__name__} is not a coefficients "
                "model; persist it with its own save() instead")
        np.savez(path,
                 class_name=type(self.dpd_model).__name__,
                 config=repr(self.dpd_model.get_config()),
                 coeffs=self.dpd_model.coeffs,
                 target_gain=np.complex128(self.target_gain),
                 n_iterations=self.n_iterations,
                 keep_best_check=self.keep_best_check)

    @classmethod
    def load(cls, path: str) -> ILAPredistorter:
        """Load a predistorter saved with :meth:`save`.

        Restores the model factory (same class/config as the saved
        model), iteration count and keep-best check, so a later
        ``fit()`` refits the same structure instead of silently falling
        back to the defaults. (A file saved before the check was
        selectable has none stored and loads as ``"nmse"``, which is
        what it was fitted with.)
        """
        from ..pa import load_model
        model = load_model(path)
        d = np.load(path, allow_pickle=False)
        dpd = cls(model_factory=lambda m=model: type(m)(**m.get_config()),
                  n_iterations=(int(d["n_iterations"])
                                if "n_iterations" in d else 2),
                  keep_best_check=(str(d["keep_best_check"])
                                   if "keep_best_check" in d else "nmse"))
        dpd.dpd_model = model
        dpd.target_gain = complex(d["target_gain"])
        return dpd
