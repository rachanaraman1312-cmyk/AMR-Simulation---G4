## Written using Claude, comments by Ashna
# User can edit inputs in the CONFIG block

from dataclasses import replace

from presets import PRESETS
from datatypes import SimulationParams, DosingSchedule
from simulation import (run_simulation, run_replicates, run_until_consistent,
                        dose_sweep, final_resistant_fraction)


### CONFIG ###

## Biology: change this one string to simulate a different system.
## The values behind it live in presets.py.
PRESET = PRESETS["mtb_rifampicin"]
ANTIBIOTIC = PRESET.antibiotic

## Which outputs to make. These come first because PARAMS reads MAKE_VIDEO.
MAKE_SUMMARY = True
MAKE_GRAPH_1 = True
MAKE_GRAPH_2 = False      # needs the dose sweep, which is much slower
MAKE_VIDEO = False

## Experiment settings. If Python complains about a missing argument, add it here; if it complains about an unexpected one, delete it.
PARAMS = SimulationParams(
    t=1.0,                      # hours per step
    max_steps=400,              # give up after this many steps
    population_limit=10_000,    # most cells the plate can hold
    n_replicates=12,            # runs in mode 2
    grid_size=100,
    initial_cells=20,
    initial_resistant_fraction=0.0,   # overridden per case below
    
    # biology: these two come from the preset, don't hardcode
    mutation_rate=PRESET.mutation_rate,
    mutations=PRESET.mutations,
    # boards are only ever needed for the video, and they are expensive
    save_boards=MAKE_VIDEO,
    board_interval=1,           # 1 = a board every step, smoothest video
)

## How the drug is given.
SCHEDULE = DosingSchedule(
    initial_dose=2.0,           # mg/L, in the same units as the MIC
    pct_increase=0.0,           # 0 = the same dose every time
    n_doses=4,
    interval_hours=24.0,
)

## Starting plates to compare. 
# Each one is a separate set of runs, and its name is used as the prefix for that case's output files
CASES = {
    "naive": 0.0,       # no resistance before treatment
    "equal": 0.5,       # half the starting cells already resistant
    "resistant": 0.8,   # resistance already the majority
}

## For graph_2: the dose range to sweep, and replicates per dose.
SWEEP_DOSES = [0.03, 0.06, 0.125, 0.5, 2.0, 8.0, 16.0]
SWEEP_REPLICATES = 12

BASE_SEED = 0               # same seed for every case, so they are comparable


### RUNNING ###

def choose_mode() -> str:
    """
    Asks how the simulation should be run.

    Inputs:
    - Nothing

    Returns:
    - "1", "2" or "3"
    """
    print("1 = one plate (fastest, and the only mode that makes a video)")
    print("2 = " + str(PARAMS.n_replicates) + " replicates")
    print("3 = keep adding replicates until the result settles")
    mode = input("Run mode: ").strip()
    if mode not in ("1", "2", "3"):
        raise ValueError("run mode must be 1, 2 or 3")
    return mode


def run_case(name: str, fraction: float, mode: str) -> list:
    """
    Runs one starting mix, in whichever mode was chosen.

    Inputs:
    - name (str): the case's name, used in the printout
    - fraction (float): share of starting cells that are already resistant
    - mode (str): "1", "2" or "3"

    Returns:
    - A list of RunResults
    """
    # replace() copies PARAMS with one field changed, so each case gets
    # its own params and the original is left alone
    params = replace(PARAMS, initial_resistant_fraction=fraction)
    print("\n--- " + name + " (starting resistant fraction " + str(fraction) + ") ---")

    if mode == "1":
        return [run_simulation(SCHEDULE, params, ANTIBIOTIC, BASE_SEED)]

    if mode == "2":
        return run_replicates(params.n_replicates, SCHEDULE, params,
                              ANTIBIOTIC, BASE_SEED)

    # mode 3: run until the mean stops moving
    report = run_until_consistent(SCHEDULE, params, ANTIBIOTIC,
                                  final_resistant_fraction)
    print("ran " + str(report["n_runs"]) + " runs, " +
          ("settled" if report["converged"] else "did NOT settle") +
          ", mean resistant fraction " + str(round(report["mean"], 3)))
    return report["results"]


### OUTPUTS ###

def make_outputs(name: str, results: list, params: SimulationParams) -> None:
    """
    Writes whichever outputs the switches asked for, naming every file after the case so they dont overwrite another

    Inputs:
    - name (str): the case's name, used as the filename prefix
    - results (list): the RunResults for this case
    - params (SimulationParams): this case's params

    Returns:
    - Nothing
    """
    if MAKE_SUMMARY:
        from outputs import summary_runs
        paths = summary_runs(results, name + "_summary.csv")
        print("wrote " + ", ".join(paths))

    if MAKE_GRAPH_1:
        from outputs import graph_1
        graph_1(results, name + "_resistant_over_time.png")
        print("wrote " + name + "_resistant_over_time.png")

    if MAKE_VIDEO:
        from outputs import render_video
        # one plate only: a video of twelve overlaid runs means nothing
        path = render_video(results[0], path=name + "_plate.mp4")
        print("wrote " + path)


def make_dose_sweep() -> None:
    """
    Runs the dose sweep and draws graph_2. 
    Kept separate because it runs many more simulations than a single case does

    Inputs:
    - Nothing

    Returns:
    - Nothing
    """
    from outputs import graph_2

    print("\n--- dose sweep (" + str(len(SWEEP_DOSES)) + " doses x " +
          str(SWEEP_REPLICATES) + " replicates) ---")
    sweep = dose_sweep(SWEEP_DOSES, SWEEP_REPLICATES, PARAMS, ANTIBIOTIC,
                       n_doses=SCHEDULE.n_doses,
                       interval_hours=SCHEDULE.interval_hours)
    graph_2(sweep, ANTIBIOTIC.mic, "dose_sweep.png")
    print("wrote dose_sweep.png")


### MAIN ###

def main() -> None:
    """
    Runs every case in CASES, then the dose sweep if it was asked for.

    Inputs:
    - Nothing

    Returns:
    - Nothing
    """
    print("Simulating " + PRESET.summary())
    mode = choose_mode()

    if MAKE_VIDEO and mode != "1":
        print("note: the video is made from one plate, so only the first "
              "run of each case is used")

    for name, fraction in CASES.items():
        results = run_case(name, fraction, mode)
        params = replace(PARAMS, initial_resistant_fraction=fraction)
        make_outputs(name, results, params)

    if MAKE_GRAPH_2:
        make_dose_sweep()

    print("\ndone")


if __name__ == "__main__":
    main()
