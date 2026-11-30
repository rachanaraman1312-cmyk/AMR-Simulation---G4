import random
from required_classes import Mutation

### Mutation table
# name: (strength, how likely it is compared to the others)
# strength 0.5 = moderately resistant, 1.0 = fully resistant
# the second number is a relative weight, so 0.6 vs 0.4 means the first one is picked 60% of the time when a mutation happens
# PLACEHOLDER VALUES, need to replace with the numbers from the literature

MUTATIONS = {
    "mut_moderate": (0.5, 0.95),  # moderate protection, common, cheap
    "mut_full": (1.0, 0.05),      # full protection, rare, costly
}

def mutation_uptake(cell:Cell, params:SimulationParams, time:int):
    """
    Give one cell a chance to gain a resistance mutation.

    Only cells with no mutation draw. The chance is params.mutation_rate,
    raised by params.early_multiplier during the first
    params.early_phase_hours. Which mutation is gained is picked using
    the weights in MUTATIONS, and the mutation is marked as acquired.

    Inputs:
        cell: The Cell to try; changed in place if it mutates.
        params: SimulationParams (mutation rate, early-phase window).
        time: Elapsed time in hours, used for the early-phase check.

    Returns:
        True if the cell gained a mutation, False otherwise.
    """
    # a cell is locked into its first mutation for life
    if cell.mutation is not None:
        return False
    # roll a number between 0 and 1; mutate only if it's below the rate
    if random.random() >= current_mutation_rate(params, time):
        return False
    return cell.gain_mutation(pick_mutation(params, origin=1))  # 1 = acquired


def current_mutation_rate(params, time):
    # returns the mutation rate at this time
    # mutation rate is higher in the early phase
    if time < params.early_phase_hours:
        return params.mutation_rate * params.early_multiplier
    return params.mutation_rate


def pick_mutation(params, origin):
    # chooses which mutation, using the weights in MUTATIONS (mutation table), and returns it as a new Mutation
    # origin: 0 = pre-existing (inherent), 1 = acquired
    names = list(MUTATIONS.keys())
    weights = []
    for name in names:
        weights.append(MUTATIONS[name][1])  # [1] = the weight
    # random.choices returns a list, [0] takes the one name in it
    name = random.choices(names, weights)[0]
    return make_mutation(name, origin, params)


def make_mutation(name, origin, params):
    # the one place a Mutation is built, so division_penalty always
    # equals cost_per_strength * strength and can't be typed wrong
    strength = MUTATIONS[name][0]  # [0] = the strength
    penalty = params.cost_per_strength * strength
    return Mutation(name, origin, strength, penalty)
