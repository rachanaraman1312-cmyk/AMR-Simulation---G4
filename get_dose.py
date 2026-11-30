import random


def get_dose(grid, dose, antibiotic, params):
    """
    Apply one antibiotic dose to the plate.

    For each living cell:
        - If the dose can't stop it (Cell.can_grow is True), it survives.
          Full mutants always survive; moderate mutants survive below
          antibiotic.high_dose_threshold; sensitive cells survive below
          antibiotic.mic.
        - Otherwise it dies, unless it survives by chance as a persister
          (probability params.survivor_fraction, at every dose).
    - Dead cells are marked dead (alive = False) and removed from the plate, so their pixels are free for living cells to grow into.
    - Dead cells stay dead.

    Inputs:
        grid: Dict {(x, y): Cell} of living cells; changed in place.
        dose: Strength of this dose, in the same units as the MIC.
        antibiotic: Antibiotic properties (MIC, high-dose threshold).
        params: SimulationParams (survivor_fraction).

    Returns:
        List of the (x, y) positions where cells died. Its length is the
        number killed; the positions let render_video show where cells died.
    """
    # 1. decide who dies (alive/dead rule for each cell)
    dead_positions = []
    for pos, cell in grid.items():
        if not survives_dose(cell, dose, antibiotic, params):
            cell.die()
            dead_positions.append(pos)

    # 2. clear them off the plate
    # (after the loop, because a dictionary can't change while looping over it)
    for pos in dead_positions:
        del grid[pos]

    return dead_positions


def survives_dose(cell, dose, antibiotic, params):
    # True if this cell lives through the dose
    if cell.can_grow(dose, antibiotic):
        return True  # the dose can't stop this cell
    # the dose can stop it, but a few survive by chance (persisters)
    return random.random() < params.survivor_fraction

