"""Which keep-best check sees an ILA divergence under a noisy observation.

The study behind issue #5 and behind every number in the "What the check
cannot see" part of ``padpd/dpd/ila.py``. ``ILAPredistorter.fit`` decides
which iteration to keep from readings of the observed PA output, so a
floor in the observation hides a divergence from it. This script
measures where, and compares the candidate readings.

One *trajectory* is the ILA loop run to a fixed length with nothing
stopped. Every pass records each reading a check could use, and every
iteration's model is scored on the noise-free PA with a held-out
waveform (EVM and ACLR: the truth). A check is then applied offline to
the recorded readings. Stopping never changes the earlier iterations,
so a check's result is a prefix of the trajectory, and every comparison
between two checks is paired: same device, same noise, same models.
"Behind" is the kept model's distance from the best iteration recorded.

Sets (2862 trajectories; 66 min on 4 cores when measured):

    grid    1360  ReferencePA and a Rapp PA, 80-320 MHz, slow phase
                  noise / white noise / white phase noise, floors of
                  -20 to -50 dB, fixed and redrawn per pass, 5 seeds
    os8      112  8x oversampling: the alternate channel exists
    masks    144  where the bands are put (occupied fraction, guard)
    short    320  4 and 8 symbol captures, noise redrawn per pass
    lowos    224  2x and 3x oversampling
    models   702  other predistorters than the default GMP
    scatter   16  one unchanged predistorter read 30 times

Usage:

    python scripts/run_keep_best_study.py run [--sets grid,os8] [--jobs 4]
    python scripts/run_keep_best_study.py report
    python scripts/run_keep_best_study.py shipped

``run`` writes one JSON line per trajectory under results/keep_best_study
(git-ignored) and skips a set that is already complete. ``report``
prints the tables; each heading names what it backs. ``shipped`` runs the
real ``fit`` with both checks on 192 noise-free captures, the one claim
that is about the shipped code path rather than the recorded readings.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter
from contextlib import contextmanager
from multiprocessing import Pool
from pathlib import Path

# The pool is the parallelism. Left alone, every worker's BLAS would
# start one thread per core and the least-squares fits would fight.
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import numpy as np
from scipy import signal as sig

from padpd.dpd import ILAPredistorter
from padpd.dpd import ila as shipped
from padpd.metrics import aclr, evm_of_signal
from padpd.pa import (
    DDRVolterraModel,
    GMPModel,
    MemoryPolynomialModel,
    ReferencePA,
)
from padpd.waveform import OFDMConfig, generate_ofdm

OUT = Path("results/keep_best_study")
LEVELS = (-20, -24, -28, -32, -36, -40, -45, -50)
DRIVES = (0.12, 0.14, 0.16, 0.17, 0.18, 0.20)
MAIN = (80e6, 256, 20, 0)             # bandwidth, QAM, symbols, seed
PLACEMENTS = tuple((f, g) for f in (0.99, 0.999)
                   for g in (0.0, 0.025, 0.05, 0.10))
SCATTER_READS = 30
ORDER = ("part", "pa", "model", "bw", "nsym", "wseed", "os", "kind",
         "fresh", "drive", "level", "seed")


# ------------------------------------------------------------- devices
class RappPA:
    """Soft-compressing Rapp AM-AM (p = 2) with a mild AM-PM between two
    short FIRs. A second device shape for the study only: issue #4 saw
    the ILA divergence on a Rapp PA too."""

    def __init__(self, drive):
        self.drive = drive
        self.fi = np.array([1.0, 0.12 - 0.05j, 0.04 + 0.03j])
        self.fo = np.array([1.0, 0.06 + 0.025j])

    def __call__(self, x):
        u = self.drive * np.convolve(x, self.fi)[: len(x)]
        r = np.abs(u)
        v = (u / (1.0 + r ** 4) ** 0.25
             * np.exp(1j * 0.35 * r ** 2 / (1 + r ** 2)))
        return np.convolve(v, self.fo)[: len(x)] / self.drive


def _slow(rng, n, bw, fs, sample_norm):
    """Unit-rms one-pole low-pass noise, corner at BW/200 (issue #5's).

    ``sample_norm`` scales by this realization's own std, as the issue's
    fixed device does. Without it the scale is the process rms, so the
    realized power varies from call to call as a real slow process does
    - which is what "redrawn" has to mean for a reading's scatter."""
    a = np.exp(-2 * np.pi * (bw / 200) / fs)
    if sample_norm:
        phi = sig.lfilter([1.0], [1.0, -a], rng.standard_normal(n))
        return phi / max(phi.std(), 1e-300)
    burn = int(20 / (1 - a))
    phi = sig.lfilter([1.0], [1.0, -a], rng.standard_normal(n + burn))
    return phi[burn:] * np.sqrt(1 - a * a)


class Observed:
    """A PA followed by a noise source: what ``fit`` is handed.

    kind   'none', 'pn_slow' (slow LO phase noise, lands in band),
           'awgn' (additive white, all of fs) or 'pn_white' (white phase
           noise, in and out of band alike).
    level  the NMSE floor the noise alone sets, dB.
    fresh  False: the same realization on every call, a chain run with a
           fixed seed as in the issue. True: redrawn on every call.
    """

    def __init__(self, pa, kind, level, seed, fresh, x, fs, bw):
        self.pa, self.kind, self.fresh, self.seed = pa, kind, fresh, seed
        self.fs, self.bw = fs, bw
        self.amp = 10 ** (level / 20) if kind != "none" else 0.0
        self.p_out = float(np.mean(np.abs(pa(x)) ** 2))
        self.rng = np.random.default_rng(seed)

    def clean(self, u):
        return self.pa(u)

    def __call__(self, u):
        y = self.pa(u)
        if self.kind == "none":
            return y
        rng = self.rng if self.fresh else np.random.default_rng(self.seed)
        if self.kind == "pn_slow":
            return y * np.exp(1j * self.amp * _slow(
                rng, y.size, self.bw, self.fs, not self.fresh))
        if self.kind == "pn_white":
            return y * np.exp(1j * self.amp * rng.standard_normal(y.size))
        w = rng.standard_normal(y.size) + 1j * rng.standard_normal(y.size)
        return y + self.amp * np.sqrt(self.p_out / 2) * w


# name -> (factory, fit kwargs, the PA's memory on its own 80 MHz clock)
MODELS = {
    "gmp": (GMPModel, {}, False),
    "gmp_5": (lambda: GMPModel(order=5, memory_depth=1, lag_memory=0,
                               lead_memory=0), {}, False),
    "gmp_15": (lambda: GMPModel(order=5, memory_depth=3, lag_memory=0,
                                lead_memory=0), {}, False),
    "mp_7x4": (lambda: MemoryPolynomialModel(order=7, memory_depth=4),
               {}, False),
    "ddr_2": (lambda: DDRVolterraModel(order=5, memory_depth=2,
                                       dynamic_order=1),
              {"regularization": 1e-9}, False),
    "ddr_8": (lambda: DDRVolterraModel(order=5, memory_depth=8,
                                       dynamic_order=1),
              {"regularization": 1e-9}, False),
    "ddr_16": (lambda: DDRVolterraModel(order=5, memory_depth=16,
                                        dynamic_order=1),
               {"regularization": 1e-9}, False),
    # A PA whose memory is in seconds, read by taps counted in samples:
    # at 4x the default spacing of 1 spans a quarter of it.
    "clock_mismatch": (lambda: GMPModel(tap_spacing=1), {}, True),
    "clock_matched": (lambda: GMPModel(tap_spacing=4), {}, True),
}


# ------------------------------------------------------------ readings
def _db(v):
    return float(10 * np.log10(max(v, 1e-300)))


@contextmanager
def _placement(occupied, guard):
    """The shipped band placement with other constants, so the masks set
    varies the real code rather than a copy of it."""
    old = shipped._OCCUPIED, shipped._GUARD
    shipped._OCCUPIED, shipped._GUARD = occupied, guard
    try:
        yield
    finally:
        shipped._OCCUPIED, shipped._GUARD = old


def _channel(y, fs, bw, k):
    """Worse side of the k-th adjacent channel, dBc."""
    f, p = sig.welch(y, fs=fs, nperseg=min(4096, len(y)),
                     return_onesided=False, detrend=False)
    main = p[(f >= -bw / 2) & (f < bw / 2)].sum()
    lo = p[(f >= -(k + .5) * bw) & (f < -(k - .5) * bw)].sum()
    hi = p[(f >= (k - .5) * bw) & (f < (k + .5) * bw)].sum()
    return _db(max(lo, hi) / main)


def _adjacent(y, fs, bw, os_):
    """Worse adjacent channel given the true fs and bandwidth. Below 4x
    the channel does not fit under Nyquist, and what there is of it -
    everything outside the signal on that side - stands in."""
    if os_ >= 4:
        a = aclr(y, fs, bw)
        return float(max(a["lower_dbc"], a["upper_dbc"]))
    f, p = sig.welch(y, fs=fs, nperseg=min(4096, len(y)),
                     return_onesided=False, detrend=False)
    main = p[(f >= -bw / 2) & (f < bw / 2)].sum()
    return _db(max(p[f < -bw / 2].sum(), p[f >= bw / 2].sum()) / main)


def _readings(y, ref, bands, fs, bw, os_):
    """Everything a check could read from one observed pass, in dB."""
    in_band, lower, upper = bands
    far = ~(in_band | lower | upper)
    pe, pr, py = (shipped._psd(v) for v in (y - ref, ref, y))
    ref_in, sig_in = pr[in_band].sum(), py[in_band].sum()
    r = {
        "nmse": shipped._error_db(y, ref),
        # the error by band, relative to the in-band reference
        "e_in": _db(pe[in_band].sum() / ref_in),
        "e_oob": _db(pe[~in_band].sum() / ref_in),
        # the output by band, relative to its own in-band power
        "leak_lo": _db(py[lower].sum() / sig_in),
        "leak_hi": _db(py[upper].sum() / sig_in),
        "y_far": _db(py[far].sum() / sig_in),
    }
    r["leak"] = max(r["leak_lo"], r["leak_hi"])   # the shipped reading
    if os_ >= 4:
        r["aclr"] = _adjacent(y, fs, bw, os_)
    if os_ >= 8:
        r["a1"], r["a2"] = (_channel(y, fs, bw, k) for k in (1, 2))
    return r


_WAVES = {}


def _waves(job):
    """Training waveform and the held-out one the truth is scored on."""
    key = tuple(job[k] for k in ("bw", "qam", "nsym", "wseed", "os"))
    if key not in _WAVES:
        bw, qam, nsym, seed, os_ = key
        held_out = 1 if bw == 320e6 else seed + 100
        _WAVES[key] = tuple(
            generate_ofdm(OFDMConfig(bandwidth_hz=bw, qam_order=qam,
                                     n_symbols=nsym, oversampling=os_,
                                     seed=s)) for s in (seed, held_out))
    return _WAVES[key]


def _device(job, x, fs):
    clocked = MODELS[job["model"]][2]
    if job["pa"] == "rapp":
        pa = RappPA(job["drive"])
    elif clocked:
        pa = ReferencePA(drive=job["drive"], fs=fs, fir_fs=80e6)
    else:
        pa = ReferencePA(drive=job["drive"])
    return Observed(pa, job["kind"], job["level"], job["seed"],
                    job["fresh"], x, fs, job["bw"])


def trajectory(job):
    """The loop of ``ILAPredistorter.fit`` run to n_max, nothing stopped.

    rd[0] is the pass without a predistorter; rd[k] measures model k on
    the device, the very pass ``fit`` uses as model k's check. tr[k-1]
    is model k on the noise-free PA and the held-out waveform."""
    wf, held = _waves(job)
    x, fs, bw, os_ = wf.x, wf.sample_rate_hz, job["bw"], job["os"]
    factory, fit_kw, _ = MODELS[job["model"]]
    dev = _device(job, x, fs)
    bands = shipped._bands(x)
    variants = {}
    for occupied, guard in job.get("placements", ()):
        with _placement(occupied, guard):
            variants[f"{occupied}/{guard}"] = shipped._bands(x)
    u, gain, rd, tr = x, None, [], []
    for it in range(job["n_max"] + 1):
        y = dev(u)
        if it == 0:
            gain = complex(np.vdot(x, y) / np.vdot(x, x))
        r = _readings(y, gain * x, bands, fs, bw, os_)
        for name, b in variants.items():
            r[f"leak@{name}"] = _readings(y, gain * x, b, fs, bw,
                                          os_)["leak"]
        rd.append(r)
        if it == job["n_max"]:
            break
        model = factory()
        model.fit(y / gain, u, **fit_kw)
        yv = dev.clean(model(held.x))
        t = {"evm": float(evm_of_signal(yv, held).db),
             "aclr": _adjacent(yv, fs, bw, os_)}
        if os_ >= 8:
            t["a1"], t["a2"] = (_channel(yv, fs, bw, k) for k in (1, 2))
        tr.append(t)
        u = model(x)
    return dict(job, rd=rd, tr=tr)


def scatter(job):
    """One predistorter, fitted once and then read again and again under
    noise redrawn per call: how far apart can two readings of the same
    model be? A tolerance below that turns scatter into decisions."""
    wf, _ = _waves(job)
    x, fs, bw = wf.x, wf.sample_rate_hz, job["bw"]
    dev = _device(job, x, fs)
    y0 = dev(x)
    gain = complex(np.vdot(x, y0) / np.vdot(x, x))
    model = GMPModel()
    model.fit(y0 / gain, x)
    u, bands = model(x), shipped._bands(x)
    rows = [_readings(dev(u), gain * x, bands, fs, bw, job["os"])
            for _ in range(SCATTER_READS)]
    return dict(job, stats={
        k: [float(f([r[k] for r in rows]))
            for f in (np.mean, np.std, np.ptp)]
        for k in ("nmse", "e_in", "leak", "aclr")})


def run_job(job):
    return scatter(job) if job["set"] == "scatter" else trajectory(job)


# ---------------------------------------------------------------- sets
def _job(set_, drive, kind, fresh, level, seed, wf=MAIN, pa="ref",
         model="gmp", os_=4, n_max=6, part="", **extra):
    bw, qam, nsym, wseed = wf
    return dict(set=set_, part=part, pa=pa, model=model, bw=bw, qam=qam,
                nsym=nsym, wseed=wseed, os=os_, drive=drive, kind=kind,
                fresh=fresh, level=level, seed=seed, n_max=n_max, **extra)


FIXED, REDRAWN = False, True
THREE_NOISES = (("pn_slow", FIXED), ("pn_slow", REDRAWN), ("awgn", REDRAWN))


def _grid():
    out = []
    # A: the main sweep. B: white phase noise. C: other waveforms.
    # E: the Rapp PA, whose divergence starts at a higher drive.
    for d in (0.10, 0.12, 0.14, 0.16, 0.17, 0.18, 0.20, 0.22):
        out.append(_job("grid", d, "none", FIXED, 0, 0, part="A"))
    for d in DRIVES:
        for kind, fresh in (("pn_slow", FIXED), ("pn_slow", REDRAWN),
                            ("awgn", FIXED), ("awgn", REDRAWN)):
            out += [_job("grid", d, kind, fresh, lv, s, part="A")
                    for lv in LEVELS for s in (7, 11, 12, 13, 14)]
        out += [_job("grid", d, "pn_white", FIXED, lv, s, part="B")
                for lv in LEVELS for s in (7, 11)]
    for wf in ((80e6, 256, 20, 1), (80e6, 256, 20, 2), (160e6, 1024, 20, 0),
               (320e6, 4096, 10, 0), (80e6, 256, 8, 0)):
        for d in (0.10, 0.12, 0.14, 0.16, 0.17, 0.18, 0.20, 0.22):
            out.append(_job("grid", d, "none", FIXED, 0, 0, wf, part="C"))
        for d in (0.14, 0.17):
            for kind, fresh in (("pn_slow", FIXED), ("awgn", REDRAWN)):
                out += [_job("grid", d, kind, fresh, lv, s, wf, part="C")
                        for lv in (-28, -36, -45) for s in (7, 11, 12)]
    for d in (0.28, 0.30, 0.32, 0.35):
        out.append(_job("grid", d, "none", FIXED, 0, 0, pa="rapp",
                        part="E"))
        for kind, fresh in (("pn_slow", FIXED), ("awgn", REDRAWN)):
            out += [_job("grid", d, kind, fresh, lv, s, pa="rapp", part="E")
                    for lv in (-28, -36, -45) for s in (7, 11, 12)]
    return out


def _with_three_noises(set_, drives, levels, seeds, **kw):
    out = []
    for d in drives:
        out.append(_job(set_, d, "none", FIXED, 0, 0, **kw))
        for kind, fresh in THREE_NOISES:
            out += [_job(set_, d, kind, fresh, lv, s, **kw)
                    for lv in levels for s in seeds]
    return out


def _sets():
    quarter = (0.12, 0.14, 0.16, 0.17)
    sets = {
        "grid": _grid(),
        "os8": _with_three_noises("os8", quarter, (-28, -36, -45),
                                  (7, 11, 12), os_=8),
        "masks": [_job("masks", d, kind, fresh, lv, s, n_max=4,
                       placements=PLACEMENTS)
                  for d in (0.14, 0.16, 0.17)
                  for kind, fresh in (("pn_slow", FIXED), ("awgn", REDRAWN))
                  for lv in LEVELS for s in (7, 11, 12)],
        "short": [_job("short", d, kind, REDRAWN, lv, s,
                       (80e6, 256, n, 0))
                  for n in (4, 8) for d in quarter
                  for kind in ("pn_slow", "awgn")
                  for lv in (-24, -28, -36, -45)
                  for s in (7, 11, 12, 13, 14)],
        "lowos": [j for o in (2, 3) for j in _with_three_noises(
            "lowos", quarter, (-28, -36, -45), (7, 11, 12), os_=o)],
        "models": [j for m in MODELS for j in _with_three_noises(
            "models", DRIVES, (-28, -36), (7, 11), model=m)],
        "scatter": [_job("scatter", d, kind, REDRAWN, lv, 99)
                    for d in (0.14, 0.17) for kind in ("pn_slow", "awgn")
                    for lv in (-20, -28, -36, -45)],
    }
    return sets


def _load(out, name):
    path = Path(out) / f"{name}.jsonl"
    if not path.exists():
        return []
    # The pool writes in completion order; the report lists runs, so
    # read them back in one order whatever that was.
    return sorted((json.loads(line) for line in path.open()),
                  key=lambda t: [str(t[k]) for k in ORDER])


def run(args):
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    sets = _sets()
    for name in args.sets.split(",") if args.sets else sets:
        jobs = sets[name]
        if len(_load(out, name)) == len(jobs) and not args.force:
            print(f"{name}: {len(jobs)} already there, skipped")
            continue
        t0 = time.time()
        with Pool(args.jobs) as pool, \
                (out / f"{name}.jsonl").open("w") as f:
            for i, r in enumerate(pool.imap_unordered(run_job, jobs,
                                                      chunksize=2), 1):
                f.write(json.dumps(r) + "\n")
                if i % 100 == 0:
                    print(f"{name}: {i}/{len(jobs)} {time.time() - t0:.0f} s",
                          flush=True)
        print(f"{name}: {len(jobs)} done in {time.time() - t0:.0f} s",
              flush=True)


# --------------------------------------------------------------- checks
NMSE = ("nmse",)
SPECTRUM = ("nmse", "leak")                  # keep_best_check="spectrum"
THIRD = ("nmse", "e_in", "leak")             # the rejected first draft


def kept(t, keys, bound, tols=None):
    """Keep-best offline, exactly as ``fit`` does it: pass k measures
    model k; the loop ends at the first pass where any reading is more
    than its tolerance above that reading's best so far, and the newest
    surviving model is kept. Returns (kept iteration, PA passes)."""
    tols = tols or (1.0,) * len(keys)
    best, k, passes = None, None, 1
    for it in range(1, min(bound, len(t["tr"])) + 1):
        passes += 1
        e = [t["rd"][it][key] for key in keys]
        if best is not None and any(
                a > b + tol for a, b, tol in zip(e, best, tols, strict=True)):
            break
        best = e if best is None else [
            min(a, b) for a, b in zip(e, best, strict=True)]
        k = it
    return k, passes


def regret(t, k, upto=None):
    """How far model k is behind the best recorded one: (EVM, ACLR)."""
    tr = t["tr"][:upto]
    return tuple(t["tr"][k - 1][m] - min(x[m] for x in tr)
                 for m in ("evm", "aclr"))


def delta(t, k_new, k_old):
    return tuple(t["tr"][k_new - 1][m] - t["tr"][k_old - 1][m]
                 for m in ("evm", "aclr"))


def _line(c, keys, bound, fixed=None, tols=None):
    ks = [(fixed, fixed) if fixed else kept(t, keys, bound, tols)
          for t in c]
    r = np.array([regret(t, k) for t, (k, _) in zip(c, ks, strict=True)])
    w = r.max(axis=1)
    return (f"EVM {r[:, 0].mean():.2f} ACLR {r[:, 1].mean():.2f} | >1 dB "
            f"{np.mean(w > 1):5.1%} >3 dB {np.mean(w > 3):5.1%} max "
            f"{w.max():.1f} | passes {np.mean([p for _, p in ks]):.2f}")


def _paired(c, keys, bound, base=NMSE):
    same = win = lose = mixed = 0
    for t in c:
        kn, ko = kept(t, keys, bound)[0], kept(t, base, bound)[0]
        de, da = delta(t, kn, ko)
        same += kn == ko
        win += min(de, da) < -1 and max(de, da) < 1
        lose += max(de, da) > 1 and min(de, da) > -1
        mixed += min(de, da) < -1 and max(de, da) > 1
    n = len(c)
    return (f"same iteration {same} ({same / n:.1%}), better >1 dB {win} "
            f"({win / n:.1%}), worse {lose} ({lose / n:.1%}), mixed "
            f"{mixed} ({mixed / n:.1%})")


def _differs(c, keys, bounds, tols=None):
    """Runs where a check keeps another iteration than the NMSE check,
    with what that does to the truth (negative: the candidate is better)."""
    rows = []
    for t in c:
        for b in bounds:
            kn, ko = kept(t, keys, b, tols)[0], kept(t, NMSE, b)[0]
            if kn != ko:
                de, da = delta(t, kn, ko)
                rows.append((_tag(t), t["drive"], b, f"{ko}->{kn}",
                             round(de, 1), round(da, 1)))
    return rows


def _tag(t):
    return (f"{t['model']}/{t['pa']}/{t['bw'] / 1e6:.0f}M/{t['nsym']}sym/"
            f"s{t['wseed']}/{t['os']}x")


def _runs(rows):
    return len({r[:2] for r in rows})


def _show(title, rows, total):
    print(f"   {title}: {_runs(rows)} of {total} runs")
    for tag, drive, bound, change, de, da in rows:
        print(f"         {tag} drive {drive} bound {bound}: {change}, EVM "
              f"{de:+.1f}, ACLR {da:+.1f}")


def _where(c, **eq):
    return [t for t in c if all(t[k] == v for k, v in eq.items())]


def _noisy(c):
    return [t for t in c if t["kind"] != "none"]


def _clean(c):
    return [t for t in c if t["kind"] == "none"]


# --------------------------------------------------------------- report
def _totals(grid):
    nz = _noisy(grid)
    print(f"\n== 1. All {len(nz)} noisy grid runs: behind the best of 6"
          "\n   [ila.py: 12 / 23 / 26 / 28 %, fixed two passes 63 %, and"
          " 9 % / 17 % with the spectrum check]")
    print("   fixed 2, no keep-best :", _line(nz, None, 2, fixed=2))
    for b in (2, 3, 4, 6):
        print(f"   nmse      bound {b}     :", _line(nz, NMSE, b))
        print(f"   spectrum  bound {b}     :", _line(nz, SPECTRUM, b))


def _by_noise(grid):
    nz = _noisy(grid)
    print("\n== 2. By noise kind  [ila.py: phase noise 17 -> 11 % and 29"
          " -> 12 %; white 8.4 -> 8.1 % and 23 -> 22 %; an in-band third"
          " reading 19 %]")
    for name, c in (
            ("slow phase noise", _where(nz, kind="pn_slow")),
            ("white (additive + white phase noise)",
             [t for t in nz if t["kind"] in ("awgn", "pn_white")])):
        for b in (2, 4):
            print(f"   {name}, n={len(c)}, bound {b}")
            for label, keys in (("nmse", NMSE), ("spectrum", SPECTRUM),
                                ("in-band third", THIRD)):
                print(f"      {label:14s} {_line(c, keys, b)}")
            print(f"      spectrum vs nmse: {_paired(c, SPECTRUM, b)}")


def _pairs(grid):
    nz = _noisy(grid)
    print("\n== 3. Spectrum check against the NMSE check, run by run"
          "  [ila.py: 157 / 6 / 11 at a bound of 4, 45 / 6 / 14 at 2]")
    for b in (2, 4):
        print(f"   bound {b}: {_paired(nz, SPECTRUM, b)}")
    print("   the runs it loses by more than 1 dB (bound 4):")
    for t in nz:
        kn, ko = kept(t, SPECTRUM, 4)[0], kept(t, NMSE, 4)[0]
        de, da = delta(t, kn, ko)
        if max(de, da) > 1 and min(de, da) > -1:
            print(f"      {t['pa']} {t['kind']} "
                  f"{'redrawn' if t['fresh'] else 'fixed'} drive "
                  f"{t['drive']} floor {t['level']} seed {t['seed']}: "
                  f"{ko}->{kn} EVM {de:+.1f} (at "
                  f"{t['tr'][kn - 1]['evm']:.1f}) ACLR {da:+.1f}")


def _emission(grid):
    c = _where(_noisy(grid), kind="pn_slow")
    print("\n== 4. The noisy output's own ACLR against its best pass, slow"
          f" phase noise, n={len(c)}  [ila.py: 9 % and 25 %, none with"
          " the check, worst 0.9 dB]")
    for b in (2, 4, 6):
        for label, keys in (("nmse", NMSE), ("spectrum", SPECTRUM)):
            p = np.array([
                t["rd"][kept(t, keys, b)[0]]["aclr"]
                - min(t["rd"][k]["aclr"] for k in range(1, b + 1))
                for t in c])
            print(f"   bound {b} {label:9s}: mean {p.mean():.2f} >1 dB "
                  f"{np.mean(p > 1):5.1%} >3 dB {np.mean(p > 3):5.1%} "
                  f"max {p.max():.2f}")
    print("   issue #5's cell (fixed, floor -28 dB, drive 0.14, bound 4),"
          " per noise seed  [ila.py: 3.4-3.9 dB over five seeds]")
    cell = _where(grid, part="A", kind="pn_slow", fresh=False, drive=0.14,
                  level=-28)
    for t in sorted(cell, key=lambda t: t["seed"]):
        a = [t["rd"][k]["aclr"] for k in range(1, 5)]
        k, k2 = kept(t, NMSE, 4)[0], kept(t, SPECTRUM, 4)[0]
        print(f"      seed {t['seed']:2d}: nmse keeps {k}, "
              f"{a[k - 1] - min(a):+.2f} dB; spectrum keeps {k2}, "
              f"{a[k2 - 1] - min(a):+.2f} dB")


def _noise_free(grid, lowos, models):
    print("\n== 5. No noise: where a check keeps another iteration than"
          " the NMSE check, and what that does to the truth"
          "\n   [ila.py: none of 52 + 8; 10 of 54 other-model runs; and"
          " the readings weighed and not shipped]")
    bounds = (1, 2, 3, 4, 6)
    for name, c in (("grid", _clean(grid)), ("2x / 3x", _clean(lowos)),
                    ("other models", _clean(models))):
        _show(f"spectrum, {name}", _differs(c, SPECTRUM, bounds), len(c))
    _show("in-band third reading, other models",
          _differs(_clean(models), THIRD, bounds), len(_clean(models)))
    print("   candidates on the grid's noise-free runs, bounds 2 and 4:")
    for label, keys in (
            ("in-band third reading", THIRD),
            ("error outside the band", ("nmse", "e_oob")),
            ("output beyond the adjacent channel", ("nmse", "y_far")),
            ("the two adjacent channels separately",
             ("nmse", "leak_lo", "leak_hi"))):
        _show(f"   {label}", _differs(_clean(grid), keys, (2, 4)),
              len(_clean(grid)))


def _blind_zone(grid):
    a = _noisy(_where(grid, part="A"))
    print("\n== 6. The blind zone, per drive and floor: kept iteration"
          " (count of 10 runs) and mean EVM/ACLR behind"
          "\n   [ila.py: the table by drive; -20 dB at drive 0.14 with"
          " the spectrum check]")
    for kind in ("pn_slow", "awgn"):
        for d in (0.12, 0.14, 0.16, 0.17, 0.18, 0.20):
            print(f"   {kind} drive {d}")
            for lv in LEVELS:
                c = _where(a, kind=kind, drive=d, level=lv)
                cells = []
                for b in (2, 4):
                    for label, keys in (("nmse", NMSE), ("spec", SPECTRUM)):
                        ks = [kept(t, keys, b)[0] for t in c]
                        r = np.array([regret(t, k)
                                      for t, k in zip(c, ks, strict=True)])
                        cells.append(
                            f"{label} {dict(sorted(Counter(ks).items()))} "
                            f"{r[:, 0].mean():.1f}/{r[:, 1].mean():.1f}")
                print(f"      {lv:4d}: b2 {cells[0]} ; {cells[1]}  ||  "
                      f"b4 {cells[2]} ; {cells[3]}")
    print("   two passes: share more than 1 dB behind the better of the"
          " two, by drive (fixed 2 / nmse / spectrum)")
    for d in DRIVES:
        c = _where(a, drive=d)
        share = [np.mean([max(regret(t, k, upto=2)) > 1 for t, k in zip(
            c, ks, strict=True)]) for ks in (
                [2] * len(c), [kept(t, NMSE, 2)[0] for t in c],
                [kept(t, SPECTRUM, 2)[0] for t in c])]
        print(f"      drive {d}: " + " / ".join(f"{s:.0%}" for s in share))


def _other_sets(short, lowos, models):
    print("\n== 7. The other sets  [ila.py: short captures 38 -> 33 % and"
          " 44 -> 38 %; other models 32 -> 18.5 % and 43 -> 25 %;"
          " _bands: 2x 19 % against 25 %, 3x 16 % against 32 %]")
    nz = _noisy(models)
    for name, c in (
            ("short captures, 4 and 8 symbols", short),
            ("2x oversampling", _where(_noisy(lowos), os=2)),
            ("3x oversampling", _where(_noisy(lowos), os=3)),
            ("other models", nz),
            ("   without clock_mismatch",
             [t for t in nz if t["model"] != "clock_mismatch"]),
            ("   clock_mismatch", _where(nz, model="clock_mismatch"))):
        for b in (2, 4):
            print(f"   {name}, n={len(c)}, bound {b}")
            print(f"      nmse     {_line(c, NMSE, b)}")
            print(f"      spectrum {_line(c, SPECTRUM, b)}")
            print(f"      paired   {_paired(c, SPECTRUM, b)}")


def _band_placement(grid, masks):
    a = _noisy(_where(grid, part="A"))
    print("\n== 8. Bands inferred from x against metrics.aclr given the"
          " true fs and bandwidth: same kept iteration"
          "  [_bands: 98-99 % of 960]")
    for b in (2, 4):
        same = sum(kept(t, SPECTRUM, b)[0]
                   == kept(t, ("nmse", "aclr"), b)[0] for t in a)
        print(f"   bound {b}: {same} of {len(a)} ({same / len(a):.1%})")
    print(f"\n== 9. Where the bands are put, {len(masks)} runs of 4"
          " iterations, bound 4  [_bands: 24 / 29 / 29 % against 42 %"
          " for the NMSE check and for no guard]")
    for name in [f"{f}/{g}" for f, g in PLACEMENTS]:
        keys = ("nmse", f"leak@{name}")
        r = np.array([regret(t, kept(t, keys, 4)[0]) for t in masks])
        same = sum(kept(t, keys, 4)[0] == kept(t, ("nmse", "aclr"), 4)[0]
                   for t in masks)
        print(f"   occupied/guard {name:12s}: EVM {r[:, 0].mean():.2f} ACLR "
              f"{r[:, 1].mean():.2f}, >1 dB {np.mean(r.max(axis=1) > 1):5.1%}"
              f", as the true-band reading in {same}/{len(masks)}")
    r = np.array([regret(t, kept(t, NMSE, 4)[0]) for t in masks])
    print(f"   nmse only                  : EVM {r[:, 0].mean():.2f} ACLR "
          f"{r[:, 1].mean():.2f}, >1 dB {np.mean(r.max(axis=1) > 1):5.1%}")


def _tolerances(grid, models):
    nz, quiet, other = _noisy(grid), _clean(grid), _clean(models)
    redrawn = _where(nz, kind="pn_slow", fresh=True)
    print("\n== 10. Other tolerances: share more than 1 dB behind at a"
          " bound of 2 / 4, and noise-free runs changed"
          "\n   [ila.py: 0.5 dB changes 2 of 52 and 0 changes 13; 0.5 dB"
          " on the leakage 17 -> 14 %, 9.3 -> 8.6 %, 17.5 -> 20.0 %]")
    for label, keys, tols in (
            ("nmse 1", NMSE, (1,)), ("nmse 0.5", NMSE, (.5,)),
            ("nmse 0", NMSE, (0,)),
            ("nmse 1, leak 1", SPECTRUM, (1, 1)),
            ("nmse 1, leak 0.5", SPECTRUM, (1, .5)),
            ("nmse 1, leak 0.25", SPECTRUM, (1, .25)),
            ("nmse 0.5, leak 0.5", SPECTRUM, (.5, .5))):
        def share(c, b, keys=keys, tols=tols):
            return np.mean([max(regret(t, kept(t, keys, b, tols)[0])) > 1
                            for t in c])
        changed = [_runs(_differs(c, keys, (2, 4), tols))
                   for c in (quiet, other)]
        print(f"   {label:18s}: all {share(nz, 2):5.1%} / {share(nz, 4):5.1%}"
              f" | redrawn slow phase noise {share(redrawn, 2):5.1%} / "
              f"{share(redrawn, 4):5.1%} | noise-free changed: grid "
              f"{changed[0]}/{len(quiet)}, other models "
              f"{changed[1]}/{len(other)}")


def _alternate_channel(os8):
    nz = _noisy(os8)
    checks = {"nmse": NMSE, "nmse + ACLR1": ("nmse", "a1"),
              "nmse + ACLR2": ("nmse", "a2"),
              "nmse + both": ("nmse", "a1", "a2")}
    print(f"\n== 11. The alternate channel, 8x oversampling, n={len(nz)}"
          "  [ila.py: 24 % / 11 % / 1.0 dB on average, up to 7.7]")
    for b in (2, 4):
        print(f"   bound {b}: mean (max) behind the best of {b}")
        ks = {}
        for label, keys in checks.items():
            ks[label] = [kept(t, keys, b)[0] for t in nz]
            cols = []
            for m in ("evm", "a1", "a2"):
                v = [t["tr"][k - 1][m] - min(x[m] for x in t["tr"][:b])
                     for t, k in zip(nz, ks[label], strict=True)]
                cols.append(f"{m} {np.mean(v):.2f} ({np.max(v):.1f})")
            print(f"      {label:13s} " + "  ".join(cols))
        split = np.mean([a != c for a, c in zip(
            ks["nmse + ACLR1"], ks["nmse + ACLR2"], strict=True)])
        best = np.mean([
            np.argmin([x["a1"] for x in t["tr"][:b]])
            != np.argmin([x["a2"] for x in t["tr"][:b]]) for t in nz])
        print(f"      best-ACLR1 pass is not the best-ACLR2 pass in "
              f"{best:.1%}; the two checks keep different passes in "
              f"{split:.1%}")
    print("   runs where the two checks differ (bound 4), ACLR1 then"
          " ACLR2 of iterations 1-4 on the noise-free PA:")
    for t in nz:
        k1 = kept(t, checks["nmse + ACLR1"], 4)[0]
        k2 = kept(t, checks["nmse + ACLR2"], 4)[0]
        if k1 != k2:
            a1, a2 = (" ".join(f"{x[m]:.1f}" for x in t["tr"][:4])
                      for m in ("a1", "a2"))
            print(f"      {t['kind']} {'redrawn' if t['fresh'] else 'fixed'}"
                  f" drive {t['drive']} floor {t['level']} seed "
                  f"{t['seed']}: keeps {k1} / {k2} | {a1} | {a2}")


def _raising_the_bound(grid):
    print("\n== 12. What iterating past 2 can buy at best: best of 6 over"
          " best of 2, mean (max) dB  [ila.py: 0.01 to 0.15 dB]")
    for kind in ("none", "pn_slow", "awgn"):
        c = _where(grid, kind=kind, pa="ref")
        gain = [[min(x[m] for x in t["tr"][:2]) - min(x[m] for x in t["tr"])
                 for t in c] for m in ("evm", "aclr")]
        print(f"   {kind:8s} n={len(c)}: EVM {np.mean(gain[0]):.2f} "
              f"({np.max(gain[0]):.2f}), ACLR {np.mean(gain[1]):.2f} "
              f"({np.max(gain[1]):.2f})")
    print("   no noise, 80 MHz: iterations 1 and 2 on the held-out"
          " waveform, EVM / ACLR")
    for t in sorted(_where(_clean(grid), part="A"),
                    key=lambda t: t["drive"]):
        one, two = t["tr"][0], t["tr"][1]
        print(f"      drive {t['drive']}: {one['evm']:.1f} / "
              f"{one['aclr']:.1f} then {two['evm']:.1f} / {two['aclr']:.1f}")


def _scatter(grid, rows):
    print(f"\n== 13. One predistorter read {SCATTER_READS} times under"
          " noise redrawn per call: mean, sd, peak to peak"
          "\n   [ila.py: NMSE up to 0.23 dB rms and 1.0 dB peak to peak"
          " under slow phase noise; leakage 0.01-0.07 dB rms]")
    for t in sorted(rows, key=lambda t: (t["drive"], t["kind"], t["level"])):
        print(f"   drive {t['drive']} {t['kind']:8s} {t['level']:4d} dB: "
              + "  ".join(f"{k} {v[0]:6.1f} {v[1]:.2f} {v[2]:.1f}"
                          for k, v in t["stats"].items()))
    print("   and the truth itself from pass to pass where nothing"
          " diverges (drive 0.12): sd over iterations 2-6, mean of runs")
    for kind in ("pn_slow", "awgn"):
        for fresh in (False, True):
            for lv in (-20, -28, -36, -45):
                c = _where(grid, part="A", kind=kind, fresh=fresh,
                           drive=0.12, level=lv)
                sd = [np.mean([np.std([x[m] for x in t["tr"][1:]])
                               for t in c]) for m in ("evm", "aclr")]
                print(f"      {kind:8s} "
                      f"{'redrawn' if fresh else 'fixed  '} {lv:4d} dB: "
                      f"EVM {sd[0]:.2f}, ACLR {sd[1]:.2f}")


def report(args):
    d = {name: _load(args.out, name) for name in _sets()}
    print({name: len(rows) for name, rows in d.items()})
    grid = d["grid"]
    if grid:
        _totals(grid)
        _by_noise(grid)
        _pairs(grid)
        _emission(grid)
    if grid and d["lowos"] and d["models"]:
        _noise_free(grid, d["lowos"], d["models"])
    if grid:
        _blind_zone(grid)
    if d["short"] and d["lowos"] and d["models"]:
        _other_sets(d["short"], d["lowos"], d["models"])
    if grid and d["masks"]:
        _band_placement(grid, d["masks"])
    if grid and d["models"]:
        _tolerances(grid, d["models"])
    if d["os8"]:
        _alternate_channel(d["os8"])
    if grid:
        _raising_the_bound(grid)
    if grid and d["scatter"]:
        _scatter(grid, d["scatter"])


def _room(x):
    """How much of an adjacent channel x leaves below Nyquist, read off
    the shipped refusal itself: the largest ``_ROOM`` it would pass.
    [_bands: 0.48-0.49 at 80 to 320 MHz, 0.51 at 20 MHz]"""
    old, lo, hi = shipped._ROOM, 0.0, 2.0
    try:
        for _ in range(20):
            shipped._ROOM = (lo + hi) / 2
            try:
                shipped._bands(x)
                lo = shipped._ROOM
            except ValueError:
                hi = shipped._ROOM
    finally:
        shipped._ROOM = old
    return lo


def shipped_fits(args):
    """The real ``fit`` with both checks, no noise: 4 bandwidths x 2x /
    3x / 4x x 4 and 8 symbols x 4 drives x bounds of 2 and 4. Backs
    "the same iteration ... 192 short captures" in ila.py, and unlike
    the report it exercises the shipped code path end to end."""
    differ = n = 0
    for bw, qam in ((20e6, 256), (80e6, 256), (160e6, 1024),
                    (320e6, 4096)):
        for os_ in (2, 3, 4):
            for nsym in (4, 8):
                x = generate_ofdm(OFDMConfig(
                    bandwidth_hz=bw, qam_order=qam, n_symbols=nsym,
                    seed=0, oversampling=os_)).x
                if os_ == 2:
                    print(f"{bw / 1e6:.0f} MHz 2x {nsym} sym: room for "
                          f"{_room(x):.3f} of an adjacent channel")
                for drive in (0.12, 0.14, 0.16, 0.18):
                    for bound in (2, 4):
                        pa = ReferencePA(drive=drive)
                        a, b = (ILAPredistorter(
                            n_iterations=bound, keep_best_check=c).fit(pa, x)
                            for c in shipped.CHECKS)
                        n += 1
                        if a.best_iteration != b.best_iteration:
                            differ += 1
                            print(f"{bw / 1e6:.0f} MHz {os_}x {nsym} sym "
                                  f"drive {drive} bound {bound}: nmse keeps "
                                  f"{a.best_iteration}, spectrum "
                                  f"{b.best_iteration}")
    print(f"differ {differ} of {n}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run", help="record the trajectories")
    p.add_argument("--sets", help="comma-separated; default all")
    p.add_argument("--jobs", type=int, default=os.cpu_count())
    p.add_argument("--force", action="store_true",
                   help="record a set again even if it is complete")
    p.set_defaults(fn=run)
    sub.add_parser("report", help="print the tables").set_defaults(
        fn=report)
    sub.add_parser("shipped", help="both checks through fit(), no noise"
                   ).set_defaults(fn=shipped_fits)
    for q in sub.choices.values():
        q.add_argument("--out", default=str(OUT))
    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
