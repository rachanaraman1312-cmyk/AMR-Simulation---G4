"""
Functions that read from the plate and never change it.
"""

import math

from datatypes import Grid, Position, RunResult, SimulationParams


def count_update(grid: Grid, step: int, time: float, dose: float,
                 total_dead: int, n_sensitive_divided: int) -> dict[str, float]:
    """
    Records the colony's state for the current step.

    Called by run_simulation once per step, after growth and any dose, thus record shows the full step. 
    The keys match the RunResult docstring exactly

    Inputs:
    - grid (Grid): dict {(x, y): Cell} of living cells.
    - step (int): current step number.
    - time (float): elapsed time in hours.
    - dose (float): drug level during this step (0.0 = none yet).
    - total_dead (int): cells killed so far in this run (running total).
    - n_sensitive_divided (int): sensitive cells that divided this step (from growth_step).

    Returns:
    - Dict with step, time, dose, total, dead, sensitive, moderate,
      resistant, resistant_fraction, n_sensitive_divided and mean_generation.
    """
    levels = count_levels(grid)
    total = len(grid)

    return {
        "step": step,
        "time": time,
        "dose": dose,
        "total": total,
        "dead": total_dead,
        "sensitive": levels["sensitive"],
        "moderate": levels["moderate"],
        "resistant": levels["resistant"],
        "resistant_fraction": safe_fraction(levels["resistant"], total),
        "n_sensitive_divided": n_sensitive_divided,
        "mean_generation": mean_generation(grid),
    }


def count_levels(grid: Grid) -> dict[str, int]:
    """
    Counts how many living cells sit at each resistance level.
    Cells are sorted into bands rather than matched to exact values, so a preset can use any strength between 0 and 1 without breaking this.

    Inputs:
    - grid (Grid)

    Returns:
    - A dict with "sensitive", "moderate" and "resistant" counts
    """
    # returns how many living cells are at each resistance level
    # sorted into bands, not exact values, so a preset can use any
    # strength between 0 and 1 without breaking this
    levels = {"sensitive": 0, "moderate": 0, "resistant": 0}
    for cell in grid.values():
        if cell.resistance <= 0.0:
            levels["sensitive"] += 1
        elif cell.resistance >= 0.999:  # not == 1.0, floats are not exact
            levels["resistant"] += 1
        else:
            levels["moderate"] += 1
    return levels


def safe_fraction(part: int, whole: int) -> float:
    """
    Divides part by whole, but gives back 0.0 instead of crashing when the plate is empty.

    Inputs:
    - part (int)
    - whole (int)

    Returns:
    - A float between 0 and 1
    """
    # part / whole, but 0.0 instead of crashing when whole is 0
    if whole == 0:
        return 0.0
    return part / whole


def mean_generation(grid: Grid) -> float:
    """
    Returns the average generation of the living cells. 
    A higher number means more rounds of division have happened since the plate was seeded

    Inputs:
    - grid (Grid)

    Returns:
    - A float, 0.0 if no cells are left
    """
    # average generation of the living cells (0.0 if none are left)
    if len(grid) == 0:
        return 0.0
    total = 0
    for cell in grid.values():
        total += cell.generation
    return total / len(grid)


### Checks built from a record (used by run_simulation)

def is_takeover(record: dict, params: SimulationParams) -> bool:
    """
    Checks whether fully resistant cells have taken over the living population. 
    Used by run_simulation to end a run early.

    Inputs:
    - record (dict): one step's record from count_update
    - params (SimulationParams): threshold

    Returns:
    - True once the resistant fraction reaches params.threshold
    """
    # True once fully resistant cells are at least params.threshold of the living cells (evolution)
    return record["total"] > 0 and record["resistant_fraction"] >= params.threshold


def is_saturated(record: dict, params: SimulationParams) -> bool:
    """
    Checks whether fully resistant cells have filled the plate. 
    This looks at the resistant count only, not the total, so a plate packed with sensitive cells does not count as saturated.

    Inputs:
    - record (dict): one step's record from count_update
    - params (SimulationParams): saturation_fraction, and plate_size()

    Returns:
    - True once resistant cells fill params.saturation_fraction of the plate
    """
    # True once fully resistant cells fill params.saturation_fraction of the whole plate (growth)
    return record["resistant"] >= params.saturation_fraction * params.plate_size()


### Board snapshot for render_video

def snapshot_board(grid: Grid) -> dict[Position, float]:
    """
    Takes a copy of the plate for the video, holding only each cell's position and resistance. 
    A fresh dict is built every time, because the grid keeps changing; saving the grid itself would make every frame show the final state.

    Inputs:
    - grid (Grid)

    Returns:
    - A dict of (x, y) -> resistance
    """
    # returns a new small dictionary {(x, y): resistance}
    # a new one each time, because the grid itself keeps changing;
    # saving grid directly would make every saved board the same
    board = {}
    for pos, cell in grid.items():
        board[pos] = cell.resistance
    return board


### Summaries across the replicates

def mean_and_sem(values: list[float]) -> dict:
    """
    Returns the mean of some values and how precise that mean is. 
    The standard error shrinks as more replicates are added, which is what run_until_consistent uses to decide it has run enough of them.

    Inputs:
    - values (list[float]): one number per replicate

    Returns:
    - A dict with "mean", "sem" and "n_used". mean and sem are None if fewer than 2 values were given
    """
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


def outcome_counts(results: list[RunResult]) -> dict[str, int]:
    """
    Counts how many runs ended each way.

    Inputs:
    - results (list[RunResult]): the finished runs

    Returns:
    - A dict of outcome name -> number of runs
    """
    # how many runs ended each way,
    # e.g. {"full_resistance": 7, "suppressed": 3}
    counts = {}
    for result in results:
        if result.outcome not in counts:
            counts[result.outcome] = 0
        counts[result.outcome] += 1
    return counts
