def count_update(grid, step, time, dose, total_dead, n_sensitive_divided):
    """
    Record the colony's state for the current step

    - Called by run_simulation once per step, after growth and any dose, so each record shows the full step. 
    - The keys match the RunResult docstring exactly; graph_1, graph_2, summary_runs, relies on these names.

    Input:
        grid: Dict {(x, y): Cell} of living cells.
        step: Current step number
        time: Elapsed time in hours
        dose: Drug level during this step (0.0 = none yet).
        total_dead: Cells killed so far in this run (running total).
        n_sensitive_divided: Sensitive cells that divided this step
            (from growth_step).

    Returns:
        Dict with step, time, dose, total, dead, sensitive, moderate,
        resistant, resistant_fraction, n_sensitive_divided and
        mean_generation.
    """
    levels = count_levels(grid)
    total = len(grid)

    return {
        "step": step,
        "time": time,
        "dose": dose,
        "total": total,
        "dead": total_dead,
        "sensitive": levels[0.0],
        "moderate": levels[0.5],
        "resistant": levels[1.0],
        "resistant_fraction": safe_fraction(levels[1.0], total),
        "n_sensitive_divided": n_sensitive_divided,
        "mean_generation": mean_generation(grid),
    }


def count_levels(grid):
    # returns how many living cells are at each resistance level
    levels = {0.0: 0, 0.5: 0, 1.0: 0}
    for cell in grid.values():
        # resistance is always exactly 0.0, 0.5 or 1.0 (checked in Cell and Mutation), so it can be used directly as the key
        levels[cell.resistance] += 1
    return levels


def safe_fraction(part, whole):
    # part / whole, but 0.0 instead of crashing when whole is 0
    if whole == 0:
        return 0.0
    return part / whole


def mean_generation(grid):
    # average generation of the living cells (0.0 if none are left)
    if len(grid) == 0:
        return 0.0
    total = 0
    for cell in grid.values():
        total += cell.generation
    return total / len(grid)


# Checks built from a record (used by run_simulation)

def is_takeover(record, params):
    # True once fully resistant cells are at least params.threshold of the living cells (evolution)
    return record["total"] > 0 and record["resistant_fraction"] >= params.threshold


def is_saturated(record, params):
    # True once fully resistant cells fill params.saturation_fraction of the whole plate (growth)
    return record["resistant"] >= params.saturation_fraction * params.plate_size()


### Board snapshot for render_video

def snapshot_board(grid):
    # returns a NEW small dictionary {(x, y): resistance}
    # a new one each time, because the grid itself keeps changing;
    # saving grid directly would make every saved board the same
    board = {}
    for pos, cell in grid.items():
        board[pos] = cell.resistance
    return board
