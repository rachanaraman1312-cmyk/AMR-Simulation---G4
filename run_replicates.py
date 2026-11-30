import math
import os
from multiprocessing import Pool
from run_simulation import run_simulation
from required_classes import DosingSchedule, SimulationParams, Antibiotic, RunResult

# for debugging
def run_replicates_serial(n:int, schedule:DosingSchedule, params:SimulationParams, antibiotic:Antibiotic, base_seed=0) -> list[RunResult]:
    """
    Run run_simulation n times, one after another.

    Every run has its own starting colony from params and gets its own random seed , no runs can affect another, and any single run can be repeated later.
    Slower than run_replicates_parallel but simpler to debug: an error shows up with a normal traceback, and print() works as expected.

    Inputs:
        n: Number of independent runs.
        schedule: DosingSchedule
        params: SimulationParams
        antibiotic: Antibiotic properties.
        base_seed: Seed of the first run. Default 0.

    Returns:
        List of n RunResult objects, one per run, in seed order.
    """
    check_n(n)
    results = []
    for job in make_jobs(n, schedule, params, antibiotic, base_seed):
        results.append(run_simulation(*job))
    return results


def run_replicates_parallel(n: int, schedule: DosingSchedule,
                            params: SimulationParams, antibiotic: Antibiotic,
                            base_seed: int = 0,
                            workers: int | None = None) -> list[RunResult]:
    """
    Run run_simulation n times, spread across CPU cores.

    Same runs and same seeds as run_replicates_serial, so the results are identical, just faster: because the runs are independent, each worker process runs whole simulations.

    Inputs:
        n: Number of independent runs.
        schedule, params, antibiotic, base_seed: as run_replicates_serial.
        workers: Number of processes. 
        - None means all CPU cores.

    Returns:
        List of n RunResult objects, one per run, in seed order.
    """
    check_n(n)
    if workers is None:
        workers = os.cpu_count()
    jobs = make_jobs(n, schedule, params, antibiotic, base_seed)
    with Pool(workers) as pool:
        return pool.starmap(run_simulation, jobs)


def run_replicates(n, schedule, params, antibiotic, base_seed=0, workers=None):
    """
    Run n replicate runs, choosing serial or parallel automatically.

    Kept so existing callers (dose_sweep, main) keep working: uses run_replicates_parallel, unless there is only one run or workers is 1, where starting extra processes would only add overhead.

    Inputs:
        n: Number of runs. None means params.n_replicates.
        schedule, params, antibiotic, base_seed, workers: as above.

    Returns:
        List of n RunResult objects, one per run, in seed order.
    """
    if n is None:
        n = params.n_replicates
    if n == 1 or workers == 1:
        return run_replicates_serial(n, schedule, params, antibiotic, base_seed)
    return run_replicates_parallel(n, schedule, params, antibiotic, base_seed, workers)


def make_jobs(n: int, schedule: DosingSchedule, params: SimulationParams,
              antibiotic: Antibiotic, base_seed: int) -> list[tuple]:
    # one argument tuple per run, in the order run_simulation expects
    jobs = []
    for i in range(n):
        jobs.append((schedule, params, antibiotic, base_seed + i))
    return jobs


def check_n(n: int | None) -> None:
    # n has to be a whole number of runs, at least 1
    if n is None or n < 1:
        raise ValueError("n must be at least 1")


def run_until_consistent(schedule, params, antibiotic, metric,
                         rel_tol=0.05, min_runs=10, max_runs=200,
                         workers=None):
    """
    Keep adding replicate runs until a measured value stops changing.

    - Runs in batches (one run per worker, in parallel). After each batch, computes the mean and standard error of metric over all runs so far, and stops once standard error / mean <= rel_tol, i.e. the mean is known to within about rel_tol (5% by default). 
    - Always does at least min_runs and never more than max_runs.

    Inputs:
        schedule, params, antibiotic: as for run_replicates.
        metric: Function taking one RunResult and returning the number to measure, e.g. saturation_step. 
        - It may return None for a run where the event never happened; those runs are counted but left out of the mean.
        rel_tol: Target standard error as a fraction of the mean.
        min_runs: Fewest runs before stopping is allowed.
        max_runs: Most runs ever done (safety limit).
        workers: Processes per batch. None means all CPU cores.

    Returns:
        Dict with "results" (all RunResults), "mean", "sem" (standard
        error of the mean), "n_used" (runs with a value), "n_runs" (all
        runs) and "converged" (True if rel_tol was reached).
    """
    if workers is None:
        workers = os.cpu_count()

    results = []
    while len(results) < max_runs:
        # next batch: at least one run per worker, more until min_runs
        batch = max(workers, min_runs - len(results))
        batch = min(batch, max_runs - len(results))
        results += run_replicates(batch, schedule, params, antibiotic,
                                  base_seed=len(results), workers=workers)

        stats = mean_and_sem(metric_values(results, metric))
        if len(results) >= min_runs and is_consistent(stats, rel_tol):
            return finish(results, stats, converged=True)

    return finish(results, mean_and_sem(metric_values(results, metric)), converged=False)


def metric_values(results, metric):
    # the metric for every run, leaving out runs where it is None
    values = []
    for result in results:
        value = metric(result)
        if value is not None:
            values.append(value)
    return values


def mean_and_sem(values):
    # mean and standard error of the mean
    # standard error = sample standard deviation / sqrt(n)
    n = len(values)
    if n < 2:
        return {"mean": None, "sem": None, "n_used": n}
    mean = sum(values) / n
    squares = 0
    for v in values:
        squares += (v - mean) ** 2
    sd = math.sqrt(squares / (n - 1))  # n - 1: sample standard deviation
    return {"mean": mean, "sem": sd / math.sqrt(n), "n_used": n}


def is_consistent(stats, rel_tol):
    # True once the standard error is small compared with the mean
    if stats["mean"] is None or stats["mean"] == 0:
        return False
    return stats["sem"] / abs(stats["mean"]) <= rel_tol


def finish(results, stats, converged):
    # bundles everything run_until_consistent returns
    return {"results": results,
            "mean": stats["mean"],
            "sem": stats["sem"],
            "n_used": stats["n_used"],
            "n_runs": len(results),
            "converged": converged}


def outcome_counts(results):
    # how many runs ended each way, e.g. {"saturated": 7, "stalled": 3}
    counts = {}
    for result in results:
        if result.outcome not in counts:
            counts[result.outcome] = 0
        counts[result.outcome] += 1
    return counts


### Metrics to pass to run_until_consistent
# (plain top-level functions; each takes one RunResult)

def saturation_step(result):
    return result.saturation_step


def takeover_step(result):
    return result.takeover_step


def final_resistant_fraction(result):
    return result.final()["resistant_fraction"]
