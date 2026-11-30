## used claude's help to organise

import csv
from required_classes import RunResult


def summary_runs(results: list[RunResult], path: str = "summary.csv") -> list[str]:
    """
    Write the results of a set of runs to two CSV tables.

    1. Steps table (path): every recorded step of every run, one row per
       step: run, outcome, step, time, dose, cell counts (sensitive,
       moderate, resistant, total, dead), resistant fraction and mean
       generation. This is the raw data, for re-plotting without
       re-running.
    2. Runs table (path with "_runs" added, e.g. summary_runs.csv): one
       row per run with its outcome and key events (first dose,
       takeover, saturation), final counts and generation, then an
       "average" row across all runs. Runs that never reached an event
       are left out of that event's average, and the number of runs
       used is given in the "n_runs" row underneath.

    Outcomes are "full_resistance", "partial_resistance", "susceptible_growth", "suppressed", "eradicated" or "time_limit"

    Inputs:
        results: List of RunResult objects from run_replicates (or a
            list holding one RunResult for a single plate).
        path: File for the steps table, e.g. "summary_equal.csv".

    Returns:
        List of the two file paths written.
    """
    runs_path = runs_table_path(path)
    write_steps_table(results, path)
    write_runs_table(results, runs_path)
    return [path, runs_path]


### Table 1: one row per step

STEP_COLUMNS = ["run", "outcome", "step", "time", "dose", "sensitive", "moderate", 
                "resistant", "total", "dead", "resistant_fraction", "mean_generation"]


def write_steps_table(results: list[RunResult], path: str) -> None:
    # every step of every run, one row each
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(STEP_COLUMNS)  # header, once
        for result in results:  # each run
            for record in result.history:  # each step
                writer.writerow([result.seed, result.outcome, record["step"],
                                 record["time"], record["dose"],
                                 record["sensitive"], record["moderate"],
                                 record["resistant"], record["total"],
                                 record["dead"], record["resistant_fraction"],
                                 record["mean_generation"]])


### Table 2: one row per run, plus averages

RUN_COLUMNS = ["run", "outcome", "first_dose_step", "takeover_step",
               "saturation_step", "final_step", "final_total",
               "final_resistant", "final_moderate", "final_dead",
               "final_mean_generation"]


def write_runs_table(results: list[RunResult], path: str) -> None:
    # one row per run, then an "average" row and an "n_runs" row
    rows = []
    for result in results:
        rows.append(run_row(result))

    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(RUN_COLUMNS)
        for row in rows:
            writer.writerow(row)
        averages, counts = column_averages(rows)
        writer.writerow(["average", ""] + averages)
        writer.writerow(["n_runs", ""] + counts)


def run_row(result: RunResult) -> list:
    # the numbers that describe one whole run, in RUN_COLUMNS order
    final = result.final()
    return [result.seed, result.outcome,
            result.first_dose_step, result.takeover_step,
            result.saturation_step, final["step"], final["total"],
            final["resistant"], final["moderate"], final["dead"],
            round(final["mean_generation"], 2)]


def column_averages(rows: list[list]) -> tuple[list, list[int]]:
    # average of each numeric column (skipping run and outcome),
    # leaving out runs where the value is None (event never happened)
    # returns the averages and how many runs each one used
    averages = []
    counts = []
    for col in range(2, len(RUN_COLUMNS)):
        values = []
        for row in rows:
            if row[col] is not None:
                values.append(row[col])
        counts.append(len(values))
        if len(values) == 0:
            averages.append("")  # no run reached this event
        else:
            averages.append(round(sum(values) / len(values), 2))
    return averages, counts


def runs_table_path(path: str) -> str:
    # "summary_equal.csv" -> "summary_equal_runs.csv"
    if path.endswith(".csv"):
        return path[:-4] + "_runs.csv"
    return path + "_runs.csv"
