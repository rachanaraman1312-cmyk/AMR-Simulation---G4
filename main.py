## Written with the help of Claude, comments by Ashna

from dataclasses import replace
from datatypes import SimulationParams, Antibiotic, DosingSchedule
from simulation import (run_simulation, run_replicates, run_until_consistent,
                        saturation_step)
from metrics import outcome_counts

### Settings to change for each experiment

ANTIBIOTIC = Antibiotic("rifampicin", "rifamycin", mic=0.125, high_dose_threshold=4.0)

MUTATIONS = {"rpoB_D435Y": (0.5, 0.12), "rpoB_S450L": (1.0, 0.88)}

PARAMS = SimulationParams(t=20.0, mutation_rate=2.3e-3,
                          early_multiplier=1.0, cost_per_strength=0.1,
                          mutations=MUTATIONS)

SWEEP_DOSES = [0.03, 0.06, 0.125, 0.5, 2.0, 8.0, 16.0]
SCHEDULE = DosingSchedule(0.06, pct_increase=50, max_dose=16.0,
                          n_doses=12, interval_hours=24.0)   # daily dosing

# the three starting-mix cases: share of starting cells that are resistant
CASES = {
    "equal":          0.5,   # Case 1: sensitive cells = resistant cells
    "more_sensitive": 0.2,   # Case 2: sensitive cells > resistant cells
    "more_resistant": 0.8,   # Case 3: sensitive cells < resistant cells
}

# doses tested by dose_sweep for graph_2 (same units as the MIC)
SWEEP_REPLICATES = 8

# what "until consistent" measures, and how precise it must be
CONSISTENCY_METRIC = saturation_step   # any function taking one RunResult
CONSISTENCY_TOL = 0.05                 # standard error within 5% of the mean

# which outputs to make
MAKE_VIDEO = True
MAKE_GRAPH_1 = True
MAKE_SUMMARY = True
MAKE_GRAPH_2 = True 


def main():
    """
    Run everything. Takes no arguments.

    Cases (by number of cells at the start):
        Case 1: sensitive cells = resistant cells
        Case 2: sensitive cells > resistant cells
        Case 3: sensitive cells < resistant cells

    First asks how to run each case: a single plate, a chosen number of replicates (in parallel), or until the result is consistent.
    For each case: run it, print a summary, and make whichever outputs are switched on (MAKE_VIDEO, MAKE_GRAPH_1, MAKE_SUMMARY, MAKE_GRAPH_2). 
    Output files are named after the case.
    """
    base_params = SimulationParams(mutations=MUTATIONS)
    mode, n = ask_run_mode(base_params.n_replicates)
    print("Drug:", ANTIBIOTIC.name, "| MIC", ANTIBIOTIC.mic,
          "| schedule:", SCHEDULE.mode(), SCHEDULE.doses())

    for case_name, resistant_share in CASES.items():
        # same settings for every case except the starting mix
        params = replace(base_params, initial_resistant_fraction=resistant_share)

        results = run_case(mode, n, params)
        print_case_summary(case_name, params, results)

        make_outputs(case_name, params, results)


def ask_run_mode(default_n):
    # asks the user what kind of experiment to run
    # returns the mode ("single", "replicates" or "consistent") and n
    print("How should each case be run?")
    print("  1 = single plate (one run)")
    print("  2 = replicates (choose how many, run in parallel)")
    print("  3 = until consistent (add runs until the result settles)")
    choice = input("Choice [2]: ").strip()

    if choice == "1":
        return "single", 1
    if choice == "3":
        return "consistent", None
    # anything else, including just pressing Enter, means replicates
    answer = input("How many replicates? [" + str(default_n) + "]: ").strip()
    if answer.isdigit() and int(answer) >= 1:
        return "replicates", int(answer)
    return "replicates", default_n


def run_case(mode, n, params):
    # runs one case in the chosen mode and returns its list of RunResults
    if mode == "single":
        return [run_simulation(SCHEDULE, params, ANTIBIOTIC, 0)]
    if mode == "consistent":
        out = run_until_consistent(SCHEDULE, params, ANTIBIOTIC,
                                   CONSISTENCY_METRIC, rel_tol=CONSISTENCY_TOL)
        print("  " + CONSISTENCY_METRIC.__name__ + ":", round(out["mean"], 1),
              "+/-", round(out["sem"], 1), "(standard error) from",
              out["n_runs"], "runs | converged:", out["converged"])
        return out["results"]
    return run_replicates(n, SCHEDULE, params, ANTIBIOTIC)


def print_case_summary(case_name, params, results):
    # one block of text per case: outcomes and average timings
    n_resistant = round(params.initial_resistant_fraction * params.initial_cells)
    print()
    print("Case:", case_name, "| start:", params.initial_cells - n_resistant,
          "sensitive,", n_resistant, "resistant")
    print("  outcomes:", outcome_counts(results))
    print("  mean takeover step:  ", mean_or_none([r.takeover_step for r in results]))
    print("  mean saturation step:", mean_or_none([r.saturation_step for r in results]))
    print("  mean final generation:",
          mean_or_none([r.final()["mean_generation"] for r in results]))


def mean_or_none(values):
    # average of the values that aren't None (None if there are none)
    # e.g. runs that never reached takeover are left out, and the count
    # of runs used is shown so the average isn't misleading
    kept = []
    for v in values:
        if v is not None:
            kept.append(v)
    if len(kept) == 0:
        return None
    return str(round(sum(kept) / len(kept), 1)) + " (" + str(len(kept)) + "/" + str(len(values)) + " runs)"


def make_outputs(case_name, params, results):
    # the outputs for one case; each is imported only when switched on,
    # so main.py still runs while the others are being updated
    if MAKE_VIDEO:
        from outputs import render_video
        from simulation import run_simulation
        # rerun the first seed with board saving switched on
        # (same seed, so it's the exact same run as results[0])
        # board every step (board_interval=1) so the video is smooth;
        # only this one run saves boards, so memory stays small
        video_params = replace(params, save_boards=True, board_interval=1)
        video_run = run_simulation(SCHEDULE, video_params, ANTIBIOTIC, results[0].seed)
        path = render_video(video_run, path="video_" + case_name + ".mp4")
        print("  video saved:", path)

    if MAKE_GRAPH_1:
        from outputs import graph_1
        graph_1(results, path="output_1_" + case_name + ".png")

    if MAKE_SUMMARY:
        # one table per case: a row per run, then the averages.
        # summary_runs() would also write the per-step raw data,
        # which doubles the number of files
        from outputs import write_runs_table
        write_runs_table(results, "summary_" + case_name + ".csv")
        print("  summary saved: summary_" + case_name + ".csv")

    if MAKE_GRAPH_2:
        from simulation import dose_sweep
        from outputs import graph_2
        dose_results = dose_sweep(SWEEP_DOSES, SWEEP_REPLICATES, params, ANTIBIOTIC)
        graph_2(dose_results, ANTIBIOTIC.mic, path="output_2_" + case_name + ".png")


if __name__ == "__main__":
    main()


if __name__ == "__main__":
    main()
