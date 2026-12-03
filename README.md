# biped-selfcheck

A 12-channel runtime monitor for a 2D biped: **it flags which subsystem is degrading before the robot falls.**

Not a walking robot, not a controller benchmark. One claim, tested:

> On a 2D LIPM biped under randomized pushes, a 12-channel graded monitor flags the impending fall
> **0.36 s in advance, 60/60 recalls, 0/60 false positives**.

![ablation](results/ablation.png)

## Reproduce in one command

```bash
pip install pillow
python sweep.py
```

Outputs `results/ablation.md` (tables) and `results/ablation.png` (figure).
400 randomized trials: 4 bodies × 5 push levels × 20 seeds. Seeds are fixed.

## Headline numbers

| Experiment | Setup | Result |
|---|---|---|
| Failure prediction | 60 falls + 60 stable runs, 10 ms sampling | recall **60/60**, lead **0.36 s** (0.26–0.47), false positives **0/60** |
| Robustness ablation | 4 bodies × 5 push levels × 20 seeds | stepping is the main effect; internal-state modulation adds **no significant gain** |
| Balance baseline | 0.8 m/s push at 2 s, 0.4 m/s at 7 s | baseline falls at **2.43 s**; stepping policy survives 10 s, 2 steps, **0.221 m** max deviation |

## The negative result (read this before trusting the positive one)

I expected internal-state modulation (graded "organ" states feeding back into gains and step limits)
to improve robustness. It does not, measurably:

| Push (m/s) | no-step | step-only | step + internal state |
|---|---|---|---|
| 0.8 | 100% fall | 0% | 0% |
| 1.2 | 100% | 0% | 0% |
| 1.4 | 100% | 55% | 45% |
| 1.6 | 100% | 100% | 100% |

At 1.4 m/s the difference is 55% vs 45% on n=20 — not significant. The monitor turned out to be the
useful part; the modulation is not (yet) justified. I stopped expanding the modulation and moved the
work to prediction.

## What the monitor is

12 channels, each a measurable functional quantity, graded 0–4 every 10 ms:

| # | channel | quantity | unit |
|---|---|---|---|
| 1 | support position | CoM inside support polygon | × foot length |
| 2 | recovery | time to return after a push | s |
| 3 | impulse | peak push velocity in the window | m/s |
| 4 | step utilization | actual step / required step | — |
| 5 | control occupancy | ZMP / available support width | — |
| 6 | disturbance | peak deviation in 1 s after push | m |
| 7 | stagnation | unmet correction, accumulated | m·s |
| 8 | energy | total internal energy | 0–250 |
| 9 | saturation | fraction of time at actuator limit | — |
| 10 | landing error | distance from planned to actual landing | m |
| 11 | first-step latency | time from disturbance to first step | s |
| 12 | acceleration peak | max |a| per window | m/s² |

Grade 0 = nominal, 1 = mild, 2 = moderate, 3 = severe, 4 = failed.
Paired channels (e.g. *support ↔ control*, *stagnation ↔ energy*) propagate: when one pair member
reaches grade 3, its partner inherits grade−1. Failure is a string of events, not a point.

## Files

| file | role |
|---|---|
| `sim.py` | LIPM closed loop, pushes, monitor hookup, plots |
| `balance.py` | LIPM + ZMP/capture-point controller |
| `meridian.py` | the 12-channel monitor (grading, propagation, tables) |
| `sanyi_bridge.py` | graded internal state → control envelope (the negated hypothesis) |
| `wuzang_kernel.py`, `kernel_adapter.py` | graded internal-state dynamics (5 reservoirs) |
| `sanyi.py`, `sanyi_kernel.py`, `sanyi_policy.py` | small hexagram-lookup scheduler (bundled so the repo has no external deps) |
| `pneumatic.py` | McKibben muscle + valve lag model (side study) |
| `sweep.py` | ablation + lead-time analysis |

Module names (`meridian`, `wuzang`, `sanyi`) are mnemonics from traditional Chinese medicine.
They name *functions*, not mechanisms: the monitor measures, it does not diagnose.

## Limits — do not over-read

- 2D planar; no contact, friction, foot rolling, actuation delay, or sensor noise.
- Pneumatic parameters are uncalibrated constants.
- Internal-state constants are hand-tuned, not fitted.
- The 12 channels are defined a priori (one per subsystem), but their thresholds are set by hand.
- Everything above holds **only within this simulation**. Reproduction on hardware is future work.

## License

MIT — see `LICENSE`.
