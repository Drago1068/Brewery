"""When will this beer finish, and has it stalled? Plain arithmetic on gravity readings.

Gravity over time is an S-curve: a lag, a fast drop, then a slow approach to final
gravity. The forecast tries a grid of such curves, scores each by how well it fits the
readings and how close it is to what we expect from the recipe and earlier batches, and
reports the weighted middle and an 80% range. Early on the expectations dominate and the
range is wide; as readings come in they take over and it narrows.

Gravity is in points here (1.050 = 50), time in hours since the yeast was pitched.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from math import exp, log
from statistics import median

DONE_WITHIN = 1.0  # points above final gravity that count as finished
STARTED_DROP = 2.0  # points of drop that show fermentation is under way
FORECAST_DROP = 4.0  # points of drop needed before the curve is worth fitting
STALL_WINDOW_H = 36
STALL_DROP = 1.0
STALL_ABOVE_FG = 4.0  # flat this far above the expected FG is a stall, nearer is a finish
STABLE_WINDOW_H = 48
STABLE_RANGE = 1.0
SLOW_START_H = 36
SLOW_START_COLD_H = 72
COLD_C = 14.0
SMOOTH_H = 6
# Tilt readings minutes apart are not independent evidence, so the fit never counts more
# than this many of them.
MAX_EVIDENCE = 15


@dataclass
class Expected:
    """What we expect before any readings: from earlier batches, else the recipe."""

    og: float
    fg: float
    fg_sd: float
    hours: float
    hours_sd: float


@dataclass
class Forecast:
    status: str  # waiting, fermenting, stalled, stable
    warnings: list[str] = field(default_factory=list)
    gravity: float | None = None
    drop_24h: float | None = None
    fg: float | None = None
    finish_hours: float | None = None
    early_hours: float | None = None
    late_hours: float | None = None
    curve: list[tuple[float, float]] = field(default_factory=list)


Point = tuple[float, float]


def _around(points: Sequence[Point], hour: float) -> float | None:
    """Gravity at `hour`: the median close by (which ignores a stray Tilt reading), else a
    straight line between the readings either side."""
    near = [g for t, g in points if abs(t - hour) <= SMOOTH_H / 2]
    if near:
        return median(near)
    before = [p for p in points if p[0] < hour]
    after = [p for p in points if p[0] > hour]
    if not before or not after:
        return None
    (t0, g0), (t1, g1) = before[-1], after[0]
    return g0 + (g1 - g0) * (hour - t0) / (t1 - t0)


def _bucket(points: Sequence[Point], most: int = 30) -> Sequence[Point]:
    """At most `most` points: the median of each equal slice of time."""
    if len(points) <= most:
        return points
    start, width = points[0][0], (points[-1][0] - points[0][0]) / most or 1
    slices: dict[int, list[Point]] = {}
    for t, g in points:
        slices.setdefault(min(int((t - start) / width), most - 1), []).append((t, g))
    return [(median(t for t, _ in s), median(g for _, g in s)) for _, s in sorted(slices.items())]


def _fit(points: list[Point], expected: Expected, rate: float, middle: float):
    """Best OG and FG for one curve shape, its misfit, and when it finishes.

    g(t) = fg + (og - fg) * u(t), where u falls from 1 to 0. That is linear in og and fg,
    so they come from a 2x2 least-squares solve with the expectations as extra evidence.
    """
    top = 1 + exp(-rate * middle)
    weight = min(1.0, MAX_EVIDENCE / len(points))
    og_w, fg_w = 1 / 9, 1 / expected.fg_sd**2
    a, b, c = og_w, 0.0, fg_w
    d, e = og_w * expected.og, fg_w * expected.fg
    shape = [top / (1 + exp(min(rate * (t - middle), 60))) for t, _ in points]
    for u, (_, g) in zip(shape, points, strict=True):
        v = 1 - u
        a += weight * u * u
        b += weight * u * v
        c += weight * v * v
        d += weight * u * g
        e += weight * v * g
    det = a * c - b * b
    og, fg = (d * c - b * e) / det, (a * e - b * d) / det
    if og - fg <= DONE_WITHIN * 2:
        return None
    finish = middle + log((og - fg) * top / DONE_WITHIN - 1) / rate
    misfit = weight * sum(
        (fg + (og - fg) * u - g) ** 2 for u, (_, g) in zip(shape, points, strict=True)
    )
    misfit += og_w * (og - expected.og) ** 2 + fg_w * (fg - expected.fg) ** 2
    misfit += ((finish - expected.hours) / expected.hours_sd) ** 2
    return misfit, og, fg, finish


def _grid(low: float, high: float, count: int) -> list[float]:
    step = (high / low) ** (1 / (count - 1))
    return [low * step**i for i in range(count)]


def _search(points, expected, rates, middles):
    found = []
    for rate in rates:
        for middle in middles:
            fit = _fit(points, expected, rate, middle)
            if fit:
                found.append((fit[0], rate, middle, *fit[1:]))
    return found


def _percentile(weighted: list[tuple[float, float]], share: float) -> float:
    total, running = sum(w for _, w in weighted), 0.0
    for value, weight in weighted:
        running += weight
        if running >= share * total:
            return value
    return weighted[-1][0]


def _predict(points: list[Point], expected: Expected, result: Forecast) -> None:
    points = _bucket(points)
    rates, middles = _grid(0.008, 0.3, 22), _grid(6, 480, 36)
    coarse = _search(points, expected, rates, middles)
    if not coarse:
        return
    best = min(c[0] for c in coarse)
    # A second, finer pass over the part of the grid that is worth looking at.
    good = [c for c in coarse if c[0] <= best + 9]
    rate_step, middle_step = rates[1] / rates[0], middles[1] / middles[0]
    fits = _search(
        points,
        expected,
        _grid(min(c[1] for c in good) / rate_step, max(c[1] for c in good) * rate_step, 24),
        _grid(min(c[2] for c in good) / middle_step, max(c[2] for c in good) * middle_step, 24),
    )
    best = min(c[0] for c in fits)
    fits = [(exp(-(c[0] - best) / 2), *c[1:]) for c in fits]

    finish = sorted((c[5], c[0]) for c in fits)
    middle = _percentile(finish, 0.5)
    # Never claim better than half a day either way.
    result.finish_hours = middle
    result.early_hours = min(_percentile(finish, 0.1), middle - 12)
    result.late_hours = max(_percentile(finish, 0.9), middle + 12)
    result.fg = _percentile(sorted((c[4], c[0]) for c in fits), 0.5)

    _, rate, mid, og, fg, _ = max(fits)
    top = 1 + exp(-rate * mid)
    end = max(points[-1][0], result.late_hours)
    result.curve = [
        (t, fg + (og - fg) * top / (1 + exp(min(rate * (t - mid), 60))))
        for t in (end * i / 60 for i in range(61))
    ]


def forecast(
    points: list[Point],
    expected: Expected,
    temperatures: Sequence[Point] = (),
) -> Forecast:
    """`points` are (hours since pitch, gravity points), oldest first; `temperatures` are
    (hours, °C)."""
    result = Forecast(status="waiting")
    cold = bool(temperatures) and median(c for _, c in temperatures[-50:]) < COLD_C
    slow_after = SLOW_START_COLD_H if cold else SLOW_START_H
    if not points:
        return result

    last = points[-1][0]
    gravity = result.gravity = _around(points, last)
    day_ago = _around(points, last - 24)
    if day_ago is not None:
        result.drop_24h = day_ago - gravity
    # A log that starts at pitching knows its own starting gravity; later ones need the OG.
    began = _around(points, points[0][0]) if points[0][0] <= 12 else expected.og
    dropped = began - gravity

    if dropped < STARTED_DROP:
        if last > slow_after:
            result.warnings.append("slow_start")
        return result
    result.status = "fermenting"

    remaining = gravity - expected.fg
    # One smoothed value every 12 hours, so Tilt jitter doesn't look like movement.
    window = [_around(points, last - back) for back in range(0, STABLE_WINDOW_H + 1, 12)]
    earlier = _around(points, last - STALL_WINDOW_H)
    if remaining > STALL_ABOVE_FG and earlier is not None and earlier - gravity < STALL_DROP:
        result.status = "stalled"
        result.warnings.append("stalled")
        warmest = max((c for _, c in _bucket(temperatures)), default=0)
        if temperatures and warmest - temperatures[-1][1] >= 2:
            result.warnings.append("temperature_fell")
        return result
    if (
        None not in window
        and remaining <= STALL_ABOVE_FG
        and max(window) - min(window) <= STABLE_RANGE
    ):
        result.status = "stable"
        result.fg = gravity
        return result
    if dropped >= FORECAST_DROP and len(points) > 1:
        _predict(points, expected, result)
        if result.finish_hours is not None:
            # Not flat for two days yet, so it can't have finished before the last reading.
            result.early_hours = max(result.early_hours, last)
            result.finish_hours = max(result.finish_hours, last)
            result.late_hours = max(result.late_hours, last + 24)
    return result
