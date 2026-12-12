"""
Runs one plate/many plates, and decides when to stop.
"""
import math
import os
import random
from multiprocessing import Pool
from typing import Callable

from datatypes import (Antibiotic, Cell, DosingSchedule, Grid, RunResult,
                       SimulationParams)
from grid_updates import growth_step, get_dose, mutation_uptake, pick_mutation
from metrics import (count_update, is_takeover, is_saturated, snapshot_board,
                     mean_and_sem)

### One plate run

def run_simulation(schedule: DosingSchedule, params: SimulationParams,
                   antibiotic: Antibiotic, seed: int) -> RunResult:
    """
    Runs one plate until its outcome is settled: resistance established, colony eradicated or suppressed, or params.max_steps reached.

    Builds a starting colony with seed_colony. 
    Then at every step: grow, start the dosing clock once the colony covers schedule.first_dose_fraction of the plate, give a dose if one is due, and record the state. 
    Takeover and saturation are noted the first time they happen.

    Inputs:
    - schedule (DosingSchedule): how much, how often, and when to start
    - params (SimulationParams)
    - antibiotic (Antibiotic)
    - seed (int): the same seed always gives the same run

    Returns:
    - A RunResult with the per-step history, the outcome ("full_resistance", "partial_resistance", "susceptible_growth", "suppressed", "eradicated" or "time_limit"), 
    the takeover, saturation and first-dose steps, and the saved boards (if params.save_boards)
    """
    random.seed(seed)
    result = RunResult(seed)
    grid = seed_colony(params)

    # states that change during the run
    step = 0
    time = 0.0
    dose = 0.0          # drug level; stays at the last dose until the next
    total_dead = 0
    start_time = None   # when the dosing clock started (None = not yet)

    record_step(result, grid, params, step, time, dose, total_dead, 0)

    outcome = should_stop(result, params, schedule, step, time, start_time)
    while outcome is None:
        # 1. growth, then move the clock forward
        counts = growth_step(grid, params, time, dose, antibiotic)
        step += 1
        time += params.t

        # 2. start the dosing clock the first time the colony is big enough
        if start_time is None and schedule.ready_to_start(len(grid), params.plate_size()):
            start_time = time
            result.first_dose_step = step

        # 3. give a dose if one is due this step
        k = schedule.dose_number_at(time, params.t, start_time)
        if k is not None:
            dose = schedule.dose_at(k)
            dead = get_dose(grid, dose, antibiotic, params)
            total_dead += len(dead)

        # 4. record, then check whether to stop
        record_step(result, grid, params, step, time, dose, total_dead,
                    counts["n_sensitive_divided"])
        outcome = should_stop(result, params, schedule, step, time, start_time)

    result.outcome = outcome
    return result


def seed_colony(params: SimulationParams) -> Grid:
    """
    Builds the starting plate. 
    The cells are packed into a square block in the middle, because a real colony starts from one spot rather than scattered across the plate.

    A share of them (params.initial_resistant_fraction) start with a mutation that was already there. 
    Every other cell gets one chance to mutate at the early-phase rate.

    Inputs:
    - params (SimulationParams): initial_cells, initial_resistant_fraction, grid_size

    Returns:
    - A Grid of the starting cells
    """
    # side length of the smallest square that fits all the cells
    # e.g. 20 cells = side 5 (a 5x5 block, last row partly filled)
    grid = {}

    side = math.ceil(math.sqrt(params.initial_cells))
    # corner of the block, so the block is centred
    start = params.grid_size // 2 - side // 2

    # choose which starting cells are resistant, at random
    n_resistant = round(params.initial_resistant_fraction * params.initial_cells)
    resistant_ids = random.sample(range(params.initial_cells), n_resistant)

    for i in range(params.initial_cells):
        # fill the block row by row
        pos = (start + i % side, start + i // side)
        cell = Cell(position=pos)
        if i in resistant_ids:
            cell.gain_mutation(pick_mutation(params, origin=0))  # pre-existing
        else:
            mutation_uptake(cell, params, 0.0)  # one chance, early-phase rate
        grid[pos] = cell
    return grid


def record_step(result: RunResult, grid: Grid, params: SimulationParams,
                step: int, time: float, dose: float, total_dead: int,
                n_sensitive_divided: int) -> None:
    """
    Adds this step's record to the run's history, notes the takeover and saturation the first time they happen, and saves a board if the video needs one. 
    Changes result in place.

    Inputs:
    - result (RunResult): the run being filled in
    - grid (Grid)
    - params (SimulationParams)
    - step (int)
    - time (float): hours since the start
    - dose (float): drug level during this step
    - total_dead (int): running total of cells killed
    - n_sensitive_divided (int): from growth_step

    Returns:
    - Nothing
    """
    # adds this step's record to the history, notes takeover and
    # saturation the first time they happen, and saves a board if asked
    record = count_update(grid, step, time, dose, total_dead, n_sensitive_divided)
    result.history.append(record)

    # "first time" recorders: only set while still None
    if result.takeover_step is None and is_takeover(record, params):
        result.takeover_step = step
    if result.saturation_step is None and is_saturated(record, params):
        result.saturation_step = step

    # board snapshots for render_video
    if params.save_boards and step % params.board_interval == 0:
        result.boards.append(snapshot_board(grid))
        result.board_steps.append(step)


def should_stop(result: RunResult, params: SimulationParams,
                schedule: DosingSchedule, step: int, time: float,
                start_time: float | None) -> str | None:
    """
    Decides whether the run is over. 
    A run ends when every cell is dead, when resistant cells have filled the plate, when the dosing is done and nothing has changed for a while, or when it runs out of steps.

    Inputs:
    - result (RunResult): the run so far
    - params (SimulationParams): max_steps, stall_steps
    - schedule (DosingSchedule)
    - step (int)
    - time (float): hours since the start
    - start_time (float or None): when the dosing clock started

    Returns:
    - The outcome as a string, or None if the run should keep going
    """
    # returns the run's biological outcome if it's settled, or None
    final = result.final()
    if final["total"] == 0:
        return "eradicated"       # every cell killed
    if result.saturation_step is not None:
        return "full_resistance"  # plate full of fully resistant cells
    # no doses left and the colony hasn't changed for a while:
    # nothing will die and nothing can divide, so read what's left
    if schedule.is_finished(time, start_time) and has_stalled(result, params.stall_steps):
        return settled_outcome(final, params)
    if step >= params.max_steps:
        return "time_limit"       # ran out of time before settling
    return None


def settled_outcome(final: dict, params: SimulationParams) -> str:
    """
    Names a colony that can no longer change, going by what is still alive on the plate.

    Inputs:
    - final (dict): the last record in the run's history
    - params (SimulationParams): threshold, saturation_fraction

    Returns:
    - One of "full_resistance", "susceptible_growth", "partial_resistance" or "suppressed"
    """
    # names a colony that can no longer change, by what is still alive
    if final["resistant_fraction"] >= params.threshold:
        return "full_resistance"      # fully resistant cells took over
    if final["total"] >= params.saturation_fraction * params.plate_size():
        # plate full: which kind of cell filled it?
        if final["sensitive"] > final["moderate"]:
            return "susceptible_growth"   # drug too weak, no resistance needed
        return "partial_resistance"       # mostly moderately resistant cells
    return "suppressed"                   # only a few blocked survivors left


def has_stalled(result: RunResult, n_steps: int) -> bool:
    """
    Checks whether the colony has stopped changing. 
    If the counts have been the same for a while, nothing is dividing and nothing is dying, so the run will not change again.

    Inputs:
    - result (RunResult): the run so far
    - n_steps (int): how many steps have to match (params.stall_steps)

    Returns:
    - True if the counts have been identical for the last n_steps steps
    """
    # True if the cell counts have been identical for the last n_steps steps
    if len(result.history) <= n_steps:
        return False  # not enough steps yet
    last = result.final()
    for record in result.history[-n_steps - 1:-1]:
        if (record["total"] != last["total"] or
                record["resistant"] != last["resistant"] or
                record["moderate"] != last["moderate"]):
            return False  # something changed
    return True


### Runs Multiple Plates

# for debugging
def run_replicates_serial(n: int, schedule: DosingSchedule,
                          params: SimulationParams, antibiotic: Antibiotic,
                          base_seed: int = 0) -> list[RunResult]:
    """
    Runs run_simulation n times, one after another (serial-ly).

    Every run builds its own starting colony and gets its own seed, so no run can affect another and any single run can be repeated later.
    Slower than run_replicates_parallel but easier to debug: errors come with a regular traceback and print() works as expected.

    Inputs:
    - n (int): number of independent runs
    - schedule (DosingSchedule)
    - params (SimulationParams)
    - antibiotic (Antibiotic)
    - base_seed (int): seed of the first run, default 0

    Returns:
    - A list of n RunResults, in seed order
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
    Runs run_simulation n times, spread across CPU cores (parallelised).

    Same runs and same seeds as run_replicates_serial, so the results are identical, just faster. 
    The runs don't depend on each other, so each worker process can take whole simulations.

    Inputs:
    - n (int): number of independent runs
    - schedule (DosingSchedule)
    - params (SimulationParams)
    - antibiotic (Antibiotic)
    - base_seed (int): seed of the first run, default 0
    - workers (int or None): number of processes, None means all cores

    Returns:
    - A list of n RunResults, in seed order
    """
    check_n(n)
    if workers is None:
        workers = os.cpu_count()
    jobs = make_jobs(n, schedule, params, antibiotic, base_seed)
    with Pool(workers) as pool:
        return pool.starmap(run_simulation, jobs)


def run_replicates(n: int | None, schedule: DosingSchedule,
                   params: SimulationParams, antibiotic: Antibiotic,
                   base_seed: int = 0,
                   workers: int | None = None) -> list[RunResult]:
    """
    Runs n replicates, picking serial or parallel on its own.

    Uses run_replicates_parallel, unless there is only one run or workers is 1, where starting extra processes would only add overhead.

    Inputs:
    - n (int or None): number of runs, None means params.n_replicates
    - schedule (DosingSchedule)
    - params (SimulationParams)
    - antibiotic (Antibiotic)
    - base_seed (int): seed of the first run, default 0
    - workers (int or None): number of processes, None means all cores

    Returns:
    - A list of n RunResults, in seed order
    """
    if n is None:
        n = params.n_replicates
    if n == 1 or workers == 1:
        return run_replicates_serial(n, schedule, params, antibiotic, base_seed)
    return run_replicates_parallel(n, schedule, params, antibiotic, base_seed, workers)


def make_jobs(n: int, schedule: DosingSchedule, params: SimulationParams,
              antibiotic: Antibiotic, base_seed: int) -> list[tuple]:
    """
    Builds the argument tuples for n runs, giving each one its own seed.
    Separating this out means serial and parallel run exactly the same jobs, hence their results match.

    Inputs:
    - n (int)
    - schedule (DosingSchedule)
    - params (SimulationParams)
    - antibiotic (Antibiotic)
    - base_seed (int): the first run's seed; run i gets base_seed + i

    Returns:
    - A list of tuples, in the order run_simulation expects
    """
    # one argument tuple per run, in the order run_simulation expects
    jobs = []
    for i in range(n):
        jobs.append((schedule, params, antibiotic, base_seed + i))
    return jobs


def check_n(n: int | None) -> None:
    """
    Error check: raises an error unless n is at least 1.

    Inputs:
    - n (int or None): the number of runs asked for

    Returns:
    - Nothing
    """
    # n has to be a whole number of runs, at least 1
    if n is None or n < 1:
        raise ValueError("n must be at least 1")


### Dose sweep

def dose_sweep(doses: list[float], n: int, params: SimulationParams,
               antibiotic: Antibiotic, n_doses: int = 4,
               interval_hours: float = 24.0,
               base_seed: int = 0) -> dict[float, list[RunResult]]:
    """
    Runs replicates at each dose in a list.

    For each dose it builds a flat schedule at that level and calls run_replicates, so the dose is the only thing that differs between the cases. 
    Every dose uses the same seeds, so a difference between two doses is from the dose and not from a different starting colony.

    Inputs:
    - doses (list[float]): dose values to test, in the same units as the MIC
    - n (int): replicates per dose
    - params (SimulationParams)
    - antibiotic (Antibiotic)
    - n_doses (int): how many doses each run gets
    - interval_hours (float): hours between doses
    - base_seed (int): seed of the first run at every dose, default 0

    Returns:
    - A dict mapping each dose to its list of RunResults. (graph_2 reads as dose_results)
    """
    # initialize the dictionary
    results = {}

    # run the replicates for each dose and store them under that dose
    for dose in doses:
        # pct_increase = 0 means a flat schedule: the same dose every time
        schedule = DosingSchedule(initial_dose=dose, pct_increase=0.0,
                                  n_doses=n_doses,
                                  interval_hours=interval_hours)
        results[dose] = run_replicates(n, schedule, params, antibiotic,
                                       base_seed)
    return results

### Convergence

def run_until_consistent(schedule: DosingSchedule, params: SimulationParams,
                         antibiotic: Antibiotic,
                         metric: Callable[[RunResult], float | None],
                         rel_tol: float = 0.05, min_runs: int = 10,
                         max_runs: int = 200,
                         workers: int | None = None) -> dict:
    """
    Keeps adding replicate runs until a measured value stops moving.

    Runs in batches, one run per worker. 
    After each batch it works out the mean and standard error of the metric over every run so far, and stops once the standard error is at most rel_tol of the mean, so the mean is
    known to within about 5% by default. 
    Always does at least min_runs and never more than max_runs.

    Inputs:
    - schedule (DosingSchedule)
    - params (SimulationParams)
    - antibiotic (Antibiotic)
    - metric: a function taking one RunResult and returning the number to measure, e.g. saturation_step. 
    It may return None for a run where the event never happened; those runs are counted but left out of the mean
    - rel_tol (float): target standard error as a fraction of the mean
    - min_runs (int): fewest runs before stopping is allowed
    - max_runs (int): most runs ever done, as a safety limit
    - workers (int or None): processes per batch, None means all cores

    Returns:
    - A dict with "results" (all RunResults), "mean", "sem", "n_used" (runs with a value), "n_runs" (all runs) and "converged"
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


def metric_values(results: list[RunResult],
                  metric: Callable[[RunResult], float | None]) -> list[float]:
    """
    Pulls the measured value out of every run, skipping the runs where it never happened.

    Inputs:
    - results (list[RunResult])
    - metric: a function taking one RunResult, which may return None

    Returns:
    - A list of the values that weren't None
    """
    # the metric for every run, leaving out runs where it is None
    values = []
    for result in results:
        value = metric(result)
        if value is not None:
            values.append(value)
    return values


def is_consistent(stats: dict, rel_tol: float) -> bool:
    """
    Checks whether enough runs have been done. 
    Once the standard error is small next to the mean, extra runs will barely move the answer.

    Inputs:
    - stats (dict): from mean_and_sem
    - rel_tol (float): how small the standard error has to be

    Returns:
    - True once the standard error is at most rel_tol of the mean
    """
    # True once the standard error is small compared with the mean
    if stats["mean"] is None or stats["mean"] == 0:
        return False
    return stats["sem"] / abs(stats["mean"]) <= rel_tol


def finish(results: list[RunResult], stats: dict, converged: bool) -> dict:
    """
    Bundles everything run_until_consistent gives back into one dict.

    Inputs:
    - results (list[RunResult]): every run done
    - stats (dict): from mean_and_sem
    - converged (bool): whether rel_tol was reached before max_runs

    Returns:
    - A dict with "results", "mean", "sem", "n_used", "n_runs" and "converged"
    """
    # bundles everything run_until_consistent returns
    return {"results": results,
            "mean": stats["mean"],
            "sem": stats["sem"],
            "n_used": stats["n_used"],
            "n_runs": len(results),
            "converged": converged}


### Metrics to pass to run_until_consistent
# plain top-level functions; each takes one RunResult

def saturation_step(result: RunResult) -> int | None:
    """
    Inputs:
    - result (RunResult)

    Returns:
    - The step the plate filled with resistant cells, or None if it never did
    """
    return result.saturation_step


def takeover_step(result: RunResult) -> int | None:
    """
    Inputs:
    - result (RunResult)

    Returns:
    - The step resistant cells took over, or None if they never did
    """
    return result.takeover_step


def final_resistant_fraction(result: RunResult) -> float:
    """
    Inputs:
    - result (RunResult)

    Returns:
    - The share of living cells that were fully resistant at the end
    """
    return result.final()["resistant_fraction"]





