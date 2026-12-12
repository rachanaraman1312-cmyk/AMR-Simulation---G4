"""
Everything that changes the plate during one step: mutation, growth, killing.
"""

import random
from datatypes import Antibiotic, Cell, Grid, Mutation, Position, SimulationParams


### Mutation updates on the grid

def mutation_uptake(cell: Cell, params: SimulationParams, time: float) -> bool:
    """
    Gives one cell a chance to gain a resistance mutation.

    Only cells with no mutation gain one.
    The chance is params.mutation_rate, raised by params.early_multiplier during the first params.early_phase_hours
    Which mutation is gained is picked using the weights in presets table, and the mutation is marked as acquired

    Inputs:
    - cell (Cell): changed in place if it mutates.
    - params (SimulationParams): mutation rate, early-phase window
    - time (float): time elapsed in hours, used for the early-phase check.

    Returns:
    - True if the cell gained a mutation, False otherwise.
    """
    # a cell is locked into its first mutation for life
    if cell.mutation is not None:
        return False
    # roll a number between 0 and 1; mutate only if it's below the rate
    if random.random() >= current_mutation_rate(params, time):
        return False
    return cell.gain_mutation(pick_mutation(params, origin=1))  # 1 = acquired


def current_mutation_rate(params: SimulationParams, time: float) -> float:
    """
    Returns mutation rate to be used.

    Inputs:
    - params (SimulationParams)
    - time (float): hours since the start

    Returns:
    - A float: the chance a dividing cell gains a mutation
    """
    # returns the mutation rate at this time
    # mutation rate is higher in the early phase
    if time < params.early_phase_hours:
        return params.mutation_rate * params.early_multiplier
    return params.mutation_rate


def pick_mutation(params: SimulationParams, origin: int) -> Mutation:
    """
    Picks one mutation at random from the presets table
    The ones seen most often in literature, is more likely to be picked

    Inputs:
    - params (SimulationParams)
    - origin (int): 0 is already present, or 1 if newly acquired

    Returns:
    - A Mutation
    """
    # chooses which mutation, using the weights in the preset's mutation
    # table, and returns it as a new Mutation
    # origin: 0 = pre-existing (inherent), 1 = acquired
    names = list(params.mutations.keys())
    weights = []
    for name in names:
        weights.append(params.mutations[name][1])  # [1] = the weight
    # random.choices returns a list, [0] takes the one name in it
    name = random.choices(names, weights)[0]
    return make_mutation(name, origin, params)


def make_mutation(name: str, origin: int, params: SimulationParams) -> Mutation:
    """
    Every mutation is made here, so the division penalty is always calculated the same

    Inputs:
    - name (str): key in presets table
    - origin (int)
    - params (SimulationParams)

    Returns:
    - A Mutation
    """
    # the one place a Mutation is built, so division_penalty always
    # equals cost_per_strength * strength and can't be typed wrong
    strength = params.mutations[name][0]  # [0] = the strength
    penalty = params.cost_per_strength * strength
    return Mutation(name, origin, strength, penalty)


### Growth updates on the grid

def growth_step(grid: Grid, params: SimulationParams, time: float,
                dose: float, antibiotic: Antibiotic) -> dict[str, int]:
    """
    Runs one growth step where every living cell gets one chance to divide.

    For each cell, in random order:
        - The drug may stop it: Cell.can_grow(dose, antibiotic).
        - It needs at least 1 free neighbouring pixel, otherwise it cannot divide (the plate caps the population)
        - It divides with probability Cell.division_prob(params), so mutation-free cells divide fastest and strong mutants slowest
    Daughters are placed at the end of the step, so cells born this step don't divide again in the same step.
    A daughter inherits its parent's mutation (or lack of one), then gets one chance to gain a mutation through mutation_uptake.

    Inputs:
    - grid (Grid): of living cells, changed in place.
    - params (SimulationParams)
    - time (float): elapsed time in hours (for the early-phase mutation rate).
    - dose (float): current drug level (0.0 if no drug yet) in mg/L
    - antibiotic (Antibiotic): antibiotic properties.

    Returns:
    - Dict with "n_sensitive_divided" (sensitive cells that divided) and "n_new_mutations" (daughters that gained a mutation).
    """
    # every cell decides whether it will divide, and where to carry out the divisions
    plans = plan_divisions(grid, params, dose, antibiotic)
    return place_daughters(grid, plans, params, time)


def plan_divisions(grid: Grid, params: SimulationParams, dose: float,
                   antibiotic: Antibiotic) -> list[tuple[Cell, Position]]:
    """
    Works out which cell divides in this step and where each daughter cell goes
    Not added to the grid yet

    Inputs:
    - grid (Grid)
    - params (SimulationParams)
    - dose (float): mg/L
    - antibiotic (Antibiotic)

    Returns:
    - A list of (parent cell, new position) pairs
    """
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


def try_divide(cell: Cell, grid: Grid, params: SimulationParams,
               dose: float, antibiotic: Antibiotic) -> Position | None:
    """
    Checks if a cell divides in this step
    Three things can stop it: the drug, a failed roll, or no free pixel next to it

    Inputs:
    - cell (Cell)
    - grid (Grid)
    - params (SimulationParams)
    - dose (float)
    - antibiotic (Antibiotic)

    Returns:
    - The position (x, y) the daughter goes to, or None if it doesn't divide
    """
    # returns the free pixel this cell will divide into, or None
    # the drug can stop this cell from dividing
    if not cell.can_grow(dose, antibiotic):
        return None
    # roll a number between 0 and 1; divide only if it's below division_prob
    if random.random() >= cell.division_prob(params):
        return None
    free = empty_neighbors(cell.position, grid, params.grid_size)
    if len(free) == 0:
        return None  # no space to divide into
    return random.choice(free)  # daughter goes to a random free neighbour


def place_daughters(grid: Grid, plans: list[tuple[Cell, Position]],
                    params: SimulationParams, time: float) -> dict[str, int]:
    """
    Carries out the divisions plan_divisions worked out, placing each
    daughter on the grid and giving it one chance to mutate.
    This one changes the grid.

    Inputs:
    - grid (Grid)
    - plans (list[tuple[Cell, Position]])
    - params (SimulationParams)
    - time (float)

    Returns:
    - A dict with "n_sensitive_divided" and "n_new_mutations"
    """
    # carries out the planned divisions and returns the counts
    # if two cells picked the same pixel, the first one gets it;
    # the second doesn't divide in this step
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


def neighbors(pos: Position, grid_size: int) -> list[Position]:
    """
    Returns pixels touching pos (position), including corners
    Pixels off the edge of the plate are left out
    Corner has 3, edge has 5 and the middle has 8 ideally

    Inputs:
    - pos (Position)
    - grid_size (int): width of the plate

    Returns:
    - A list of (x, y) tuples
    """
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


def empty_neighbors(pos: Position, grid: Grid, grid_size: int) -> list[Position]:
    """
    Returns neighbours of pos that have no cells in them
    A pixel is empty if it isn't a key in the grid

    Inputs:
    - pos (Position)
    - grid (Grid)
    - grid_size (int)

    Returns:
    - A list of (x, y) tuples
    """
    # returns the neighbours of pos that have no cell on them
    result = []
    for n in neighbors(pos, grid_size):
        if n not in grid:  # not a key in the grid = empty pixel
            result.append(n)
    return result


### Dosage updates on the grid

def get_dose(grid: Grid, dose: float, antibiotic: Antibiotic,
             params: SimulationParams) -> list[Position]:
    """
    Apply one antibiotic dose to the plate.

    For each living cell:
        - If the dose can't stop it (Cell.can_grow is True), it survives.
          Full mutants always survive; moderate mutants survive below
          antibiotic.high_dose_threshold; sensitive cells survive below
          antibiotic.mic.
        - Otherwise it dies, unless it survives by chance as a persister
          (probability params.survivor_fraction, at every dose).
    Dead cells are marked dead (alive = False) and removed from the plate, so their pixels are free for living cells to grow into.
    Dead cells stay dead.

    Inputs:
    - grid (Grid): of living cells, changed in place.
    - dose (float): strength of this dose, in the same units as the MIC.
    - antibiotic (Antibiotic): antibiotic properties (MIC, high-dose threshold).
    - params (SimulationParams): survivor_fraction.

    Returns:
    - List of the (x, y) positions where cells died. Its length is the number killed; the positions let render_video show where cells died.
    """
    # 1. decide who dies (alive/dead rule for each cell)
    dead_positions = []
    for pos, cell in grid.items():
        if not survives_dose(cell, dose, antibiotic, params):
            cell.die()
            dead_positions.append(pos)

    # 2. clear them off the plate (after the loop, because a dictionary can't change while looping over it)
    for pos in dead_positions:
        del grid[pos]

    return dead_positions


def survives_dose(cell: Cell, dose: float, antibiotic: Antibiotic,
                  params: SimulationParams) -> bool:
    """
    Returns if a cell survives a dose.
    A cell the drug can't kill always lives
    A cell it can stop still has a small chance of living; these are persisters, which survive without being resistant

    Inputs:
    - cell (Cell)
    - dose (float)
    - antibiotic (Antibiotic)
    - params (SimulationParams)

    Returns:
    - True if the cell survives
    """
    # True if this cell lives through the dose
    if cell.can_grow(dose, antibiotic):
        return True  # the dose can't stop this cell
    # the dose can stop it, but a few survive by chance (persisters)
    return random.random() < params.survivor_fraction

