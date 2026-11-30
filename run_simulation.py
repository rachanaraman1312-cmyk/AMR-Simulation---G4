import math
import random
from required_classes import Cell, RunResult
from mutation_uptake import mutation_uptake, pick_mutation
from growth_step import growth_step
from get_dose import get_dose
from count_update import count_update, is_takeover, is_saturated, snapshot_board


def run_simulation(schedule, params, antibiotic, seed):
    """
    Run one simulation until its biological outcome is settled: resistance established, colony eradicated or suppressed, or params.max_steps reached.

    Builds a single starting colony (seed_colony). 
    Then, at every step:
    growth_step; start the dosing clock once the colony covers
    schedule.first_dose_fraction of the plate; give a dose if the schedule
    says one is due (get_dose); record the state (count_update). Takeover
    and saturation are recorded the first time they happen.

    Inputs:
        schedule: DosingSchedule (how much, how often, when to start).
        params: SimulationParams.
        antibiotic: Antibiotic properties.
        seed: Random seed; the same seed always gives the same run.

    Returns:
        RunResult with the per-step history, the outcome
        ("full_resistance", "partial_resistance", "susceptible_growth",
        "suppressed", "eradicated" or "time_limit"), the takeover,
        saturation and first-dose steps, and the saved boards (if
        params.save_boards).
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


def seed_colony(params):
    # returns a new plate with initial_cells cells packed in a square block in the middle a share (initial_resistant_fraction) start with a pre-existing mutation; every other cell gets one chance to mutate side length of the smallest square that fits all the cells
    # e.g. 20 cells -> side 5 (a 5x5 block, last row partly filled)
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


def record_step(result, grid, params, step, time, dose, total_dead, n_sensitive_divided):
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


def should_stop(result, params, schedule, step, time, start_time):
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


def settled_outcome(final, params):
    # names a colony that can no longer change, by what is still alive
    if final["resistant_fraction"] >= params.threshold:
        return "full_resistance"      # fully resistant cells took over
    if final["total"] >= params.saturation_fraction * params.plate_size():
        # plate full: which kind of cell filled it?
        if final["sensitive"] > final["moderate"]:
            return "susceptible_growth"   # drug too weak, no resistance needed
        return "partial_resistance"       # mostly moderately resistant cells
    return "suppressed"                   # only a few blocked survivors left


def has_stalled(result, n_steps):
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
