import random
from mutation_uptake import mutation_uptake


def growth_step(grid, params, time, dose, antibiotic):
    """
    Run one growth step: every living cell gets one chance to divide.

    For each cell, in random order:
        - The drug may stop it: Cell.can_grow(dose, antibiotic).
        - It needs at least 1 free neighbouring pixel, otherwise it
          cannot divide (the plate caps the population).
        - It divides with probability Cell.division_prob(params), so
          mutation-free cells divide fastest and strong mutants slowest.
    - Daughters are placed at the end of the step, so cells born this step don't divide again in the same step. 
    - A daughter inherits its parent's mutation (or lack of one), then gets one chance to gain a mutation through mutation_uptake.

    Inputs:
        grid: Dict {(x, y): Cell} of living cells; changed in place.
        params: SimulationParams.
        time: Elapsed time in hours (for the early-phase mutation rate).
        dose: Current drug level (0.0 if no drug yet).
        antibiotic: Antibiotic properties.

    Returns:
        Dict with "n_sensitive_divided" (sensitive cells that divided)
        and "n_new_mutations" (daughters that gained a mutation).
    """

    # every cell decides whether it will divide, and where to carry out the divisions
    plans = plan_divisions(grid, params, dose, antibiotic)
    return place_daughters(grid, plans, params, time)


def plan_divisions(grid, params, dose, antibiotic):
    # returns a list of (parent, new_pos) for every cell that will divide
    # visit cells in a random order so no corner always goes first
    positions = list(grid.keys())
    random.shuffle(positions)

    plans = []
    for pos in positions:
        new_pos = try_divide(grid[pos], grid, params, dose, antibiotic)
        if new_pos is not None:
            plans.append((grid[pos], new_pos))
    return plans


def try_divide(cell, grid, params, dose, antibiotic):
    # returns the free pixel this cell will divide into, or None
    # the drug can stop this cell from dividing at all
    if not cell.can_grow(dose, antibiotic):
        return None
    # roll a number between 0 and 1; divide only if it's below division_prob
    if random.random() >= cell.division_prob(params):
        return None
    free = empty_neighbors(cell.position, grid, params.grid_size)
    if len(free) == 0:
        return None  # no space to divide into
    return random.choice(free)  # daughter goes to a random free neighbour


def place_daughters(grid, plans, params, time):
    # carries out the planned divisions and returns the counts
    # if two cells picked the same pixel, the first one gets it;
    # the second simply doesn't divide this step
    n_sensitive_divided = 0
    n_new_mutations = 0
    for parent, new_pos in plans:
        if new_pos in grid:
            continue  # taken earlier this step
        if parent.mutation is None:
            n_sensitive_divided += 1
        daughter = parent.divide(new_pos)
        if mutation_uptake(daughter, params, time):
            n_new_mutations += 1
        grid[new_pos] = daughter
    return {"n_sensitive_divided": n_sensitive_divided,
            "n_new_mutations": n_new_mutations}


def neighbors(pos, grid_size):
    # returns the up to 8 pixels touching pos
    # corner = 3, edge = 5, middle = 8
    x, y = pos
    result = []
    # range through the 3x3 block around pos
    for dx in [-1, 0, 1]:
        for dy in [-1, 0, 1]:
            if dx == 0 and dy == 0:
                continue  # skip the cell itself
            nx = x + dx
            ny = y + dy
            # only keep pixels that are on the plate
            if 0 <= nx < grid_size and 0 <= ny < grid_size:
                result.append((nx, ny))
    return result


def empty_neighbors(pos, grid, grid_size):
    # returns the neighbours of pos that have no cell on them
    result = []
    for n in neighbors(pos, grid_size):
        if n not in grid:  # not a key in the grid = empty pixel
            result.append(n)
    return result
