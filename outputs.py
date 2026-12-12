"""
Everything that writes a file: CSV tables, graphs, and the video i.e. all outputs
"""
from __future__ import annotations   # annotations stay strings, so numpy and pygame are only needed at time of the run

import csv
import statistics

from datatypes import RunResult

### CSV Tables

## used Claude for organising, code written and commented by Ashna 

def summary_runs(results: list[RunResult], path: str = "summary.csv") -> list[str]:
    """
    Write the results of a set of runs to two CSV tables.

    1. Steps table (path): every recorded step of every run, one row per step: run, outcome, step, time, dose, cell counts (sensitive, moderate, resistant, total, dead), 
       resistant fraction and mean generation. This is the raw data, for re-plotting without re-running.
    2. Runs table (path with "_runs" added, e.g. summary_runs.csv): one row per run with its outcome and key events (first dose, takeover, saturation), final counts and generation, then an
       "average" row across all runs. Runs that never reached an event are left out of that event's average, and the number of runs used is given in the "n_runs" row underneath.

    Outcomes are "full_resistance", "partial_resistance", "susceptible_growth", "suppressed", "eradicated" or "time_limit"

    Inputs:
    - results (list[RunResult]): from run_replicates, or a list holding one RunResult for a single plate
    - path (str): file for the steps table, e.g. "summary_equal.csv"

    Outputs:
    - A list of the two file paths written
    """
    runs_path = runs_table_path(path)
    write_steps_table(results, path)
    write_runs_table(results, runs_path)
    return [path, runs_path]


### Table 1: one row per step

STEP_COLUMNS = ["run", "outcome", "step", "time", "dose", "sensitive", "moderate", "resistant", "total", "dead", "resistant_fraction", "mean_generation"]


def write_steps_table(results: list[RunResult], path: str) -> None:
    """
    Writes the raw data: every step of every run, one row each. Keeping
    this means a graph can be redrawn later without running the
    simulation again.

    Inputs:
    - results (list[RunResult])
    - path (str): where to write the file

    Outputs:
    - Nothing
    """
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

RUN_COLUMNS = ["run", "outcome", "first_dose_step", "takeover_step", "saturation_step", "final_step", "final_total", "final_resistant", "final_moderate", "final_dead", "final_mean_generation"]


def write_runs_table(results: list[RunResult], path: str) -> None:
    """
    Writes one row per run, then an "average" row across all of them and an "n_runs" row saying how many runs each average used.

    Inputs:
    - results (list[RunResult])
    - path (str): where to write the file

    Outputs:
    - Nothing
    """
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
    """
    Turns one whole run into a single row, in RUN_COLUMNS order.

    Inputs:
    - result (RunResult)

    Outputs:
    - A list of values, one per column
    """
    # the numbers that describe one whole run, in RUN_COLUMNS order
    final = result.final()
    return [result.seed, result.outcome,
            result.first_dose_step, result.takeover_step,
            result.saturation_step, final["step"], final["total"],
            final["resistant"], final["moderate"], final["dead"],
            round(final["mean_generation"], 2)]


def column_averages(rows: list[list]) -> tuple[list, list[int]]:
    """
    Averages each numeric column, skipping the run and outcome columns.
    Runs where an event never happened hold None there, so they are left out of that column's average rather than counted as zero, which would drag the average down.

    Inputs:
    - rows (list[list]): the per-run rows from run_row

    Outputs:
    - The averages, and how many runs each average used
    """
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
    """
    Builds the name of the runs table from the steps table's name, so the two always sit next to each other.

    Inputs:
    - path (str): the steps table's path

    Outputs:
    - The runs table's path, e.g. "summary_equal.csv" -> "summary_equal_runs.csv"
    """
    # "summary_equal.csv" -> "summary_equal_runs.csv"
    if path.endswith(".csv"):
        return path[:-4] + "_runs.csv"
    return path + "_runs.csv"


### Graphs

OUTCOME_ORDER = ["suppressed", "eradicated", "susceptible_growth",
                 "partial_resistance", "full_resistance", "time_limit"]

OUTCOME_COLOURS = {"suppressed": "#7F9BB3",
                   "eradicated": "#4F6A80",
                   "susceptible_growth": "#9BB0C1",
                   "partial_resistance": "#E0A33E",
                   "full_resistance": "#B03A3A",
                   "time_limit": "#C7C7C7"}


# written by Rachana
def graph_1(results: list[RunResult], path: str = "output_1.png") -> None:
    """
    Plots the number of resistant cells over time, one line per run.

    Each of the independent runs is drawn as its own line, with the resistant population on a log y-axis against the step. 
    Runs end at different steps (when the plate reaches 90% resistant, goes extinct, or hits max_steps), so each line stops where its run stopped. 
    The step at which a run reached 90% resistance is marked with a star

    Inputs:
    - results (list[RunResult]): the finished runs, each with its per-step
      history and its takeover_step (None if it never reached 90%)
    - path (str): file to save the figure to

    Returns:
    - Nothing. The figure is saved to path.
    """
    # imported here, not at the top, so writing a CSV doesn't need matplotlib
    import matplotlib
    matplotlib.use("Agg")      # no window; required for headless runs
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8, 5))

    for result in results:
        resistant = [record["resistant"] for record in result.history]
        steps = range(len(resistant))

        # this is being plotted on a logarithmic scale, which introduces some caveats
        # if at a time step, the resistant population drops to zero, log(zero) would be introduced (doesn't exist)
        # each zero value is replaced with NaN instead, which leaves a gap in the line
        y = [r if r > 0 else float("nan") for r in resistant]

        # keep the line itself, so its marker can be given the same colour
        line, = ax.plot(steps, y, linewidth=1)

        # takeover_step is the step the run passed params.threshold (90%)
        step = result.takeover_step
        if step is not None and step < len(resistant):
            ax.plot(step, resistant[step], marker="*", markersize=8,
                    color=line.get_color(), markeredgecolor="red")

    # one legend entry for the star, outside the loop so it appears once
    ax.plot([], [], marker="*", linestyle="", color="white",
            markeredgecolor="red", label="reached 90% resistance")

    ax.set_yscale("log")
    ax.set_xlabel("Step")
    ax.set_ylabel("Resistant cells (log)")
    ax.set_title("Resistant population per run")
    ax.legend(loc="best")

    # saving the file to a defined path
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)   # free the figure, or many plots in one run pile up


# written by Rachana
def graph_2(dose_results: dict[float, list[RunResult]], mic: float,
            path: str = "output_2.png") -> None:
    """
    Plots the resistant fraction against dose, with the MIC marked.

    Each point is one dose from dose_sweep: the dose on the x-axis, and
    the resistant fraction of the plate on the y-axis, averaged over that
    dose's replicates. A vertical line marks the MIC.

    Inputs:
    - dose_results (dict): output of dose_sweep, mapping each dose to its
      list of RunResults
    - mic (float): MIC for this antibiotic and organism, from the
      literature, in the same units as the doses
    - path (str): file to save the figure to

    Returns:
    - Nothing. The figure is saved to path.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    doses = sorted(dose_results)

    # means stores the average resistant fraction for each dose
    # spreads stores the standard deviation of the resistant fractions (quantifies differences)
    means, spreads = [], []

    for dose in doses:
        fractions = []
        for result in dose_results[dose]:
            final = result.final()
            # an extinct plate has no fraction, so it is left out
            if final["total"] > 0:
                fractions.append(final["resistant"] / final["total"])

        if fractions:
            means.append(statistics.mean(fractions))
            spreads.append(statistics.stdev(fractions) if len(fractions) > 1 else 0.0)
        else:
            means.append(float("nan"))
            spreads.append(0.0)

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.errorbar(doses, means, yerr=spreads, marker="*", capsize=3,
                label="Mean resistant fraction (± 1 SD)")
    ax.axvline(mic, color="red", linestyle="--", label=f"MIC = {mic:g}")

    ax.set_ylim(0, 1.05)
    ax.set_xlabel("Dose")
    ax.set_ylabel("Resistant fraction of plate")
    ax.set_title("Resistant fraction vs dose")
    ax.legend(loc="best")

    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


### Video

## Used Claude to write, commenting by Ashna

### Colours (R, G, B)
# resistance has an order, so the colours go from plain to strong

COLOURS = {
    "none":     (150, 160, 170),  # cool grey: no mutation (sensitive)
    "moderate": (242, 140, 40),   # orange: moderately resistant (0.5)
    "full":     (176, 30, 45),    # deep red: fully resistant (1.0)
}
AGAR = (247, 241, 226)           # pale agar: no cell
TEXT = (40, 40, 40)
LABELS = {
    "none": "No mutation",
    "moderate": "Moderate resistance",
    "full": "Full resistance",
}
INFO_HEIGHT = 70                 # pixels under the plate for text & legend


def render_video(result: RunResult, seconds: int = 12, fps: int = 30,
                 path: str = "render_video.mp4", scale: int = 6) -> str:
    """
    Render one run as a smooth mp4 of the cells on the plate.

    Each living cell is drawn as a round dot at its real position, coloured according to resistance (grey 0, orange 0.5, red 1.0) on a pale agar background. 
    Frames between two saved boards blend smoothly from one to the next, so new cells fade in and dying cells fade out. 
    Under the plate: step, time, dose, cell count, resistant share and a colour legend. 

    Inputs:
    - result (RunResult): from ONE run, made with params.save_boards = True
    - seconds (int): length of the video, default 12
    - fps (int): frames per second, default 30
    - path (str): file to save the mp4 to
    - scale (int): screen pixels per plate pixel, default 6

    Returns:
    - Path of the saved mp4 file
    """
    import os
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")  # quiet import
    import numpy as np
    import pygame
    import imageio

    if len(result.boards) == 0:
        raise ValueError("this run has no saved boards; run it with save_boards=True")

    pygame.font.init()
    font = pygame.font.SysFont(None, 22)

    grid_size = plate_width(result.boards)
    dot = dot_mask(scale)  # round cell shape, reused for every frame

    # turn every board into colour + occupancy arrays once
    colours, occupied = [], []
    for board in result.boards:
        c, o = board_arrays(board, grid_size)
        colours.append(c)
        occupied.append(o)

    n_frames = seconds * fps
    writer = imageio.get_writer(path, fps=fps, codec="libx264",
                                quality=9, macro_block_size=1)
    info_cache = {}  # text strip per board, drawn once each
    for frame in range(n_frames):
        i, j, alpha = blend_position(frame, n_frames, len(result.boards))
        plate = draw_plate(colours[i], occupied[i], colours[j], occupied[j],
                           alpha, scale, dot)

        # the text shows whichever board this frame is closer to
        nearest = i if alpha < 0.5 else j
        if nearest not in info_cache:
            record = result.history[result.board_steps[nearest]]
            info_cache[nearest] = draw_info(record, plate.shape[1], font)

        writer.append_data(even_size(np.vstack([plate, info_cache[nearest]])))
    writer.close()
    return path


### Plate pictures

def board_arrays(board: dict, grid_size: int) -> tuple[np.ndarray, np.ndarray]:
    """
    Turns one saved board into the two arrays the picture is drawn from.

    Inputs:
    - board (dict): one saved board, (x, y) -> resistance
    - grid_size (int): width of the plate

    Returns:
    - A colour for every pixel (grid x grid x 3), and an occupancy map
      (1.0 where a cell is, 0.0 where the agar is bare)
    """
    import numpy as np

    # one board -> a colour for every pixel (grid x grid x 3) and an
    # occupancy map (1.0 where a cell is, 0.0 where the agar is bare)
    colour = np.zeros((grid_size, grid_size, 3), dtype=np.float32)
    occupied = np.zeros((grid_size, grid_size), dtype=np.float32)
    for (x, y), resistance in board.items():
        colour[y, x] = COLOURS[resistance_category(resistance)]  # row = y
        occupied[y, x] = 1.0
    return colour, occupied


def draw_plate(colour_a: np.ndarray, occ_a: np.ndarray,
               colour_b: np.ndarray, occ_b: np.ndarray,
               alpha: float, scale: int, dot: np.ndarray) -> np.ndarray:
    """
    Draws the plate partway between two saved boards, which is what makes
    the video smooth instead of jumping from board to board.

    Inputs:
    - colour_a, occ_a: the earlier board's arrays
    - colour_b, occ_b: the later board's arrays
    - alpha (float): how far between them, 0 is all a and 1 is all b
    - scale (int): screen pixels per plate pixel
    - dot (np.ndarray): the round cell shape from dot_mask

    Returns:
    - The finished picture as a uint8 array
    """
    import numpy as np

    # the plate at a point between board 'a' (alpha 0) and board 'b' (alpha 1)
    # occupancy blends from a to b, so cells fade in and out; where a pixel holds a cell in both boards, its colour blends too
    occ = (1 - alpha) * occ_a + alpha * occ_b
    # colour of each pixel: blend where both boards have a cell, otherwise use whichever board has one
    both = (occ_a > 0) & (occ_b > 0)
    colour = np.where(occ_b[..., None] > 0, colour_b, colour_a)
    colour = np.where(both[..., None],
                      (1 - alpha) * colour_a + alpha * colour_b, colour)

    # scale up: every plate pixel becomes a scale x scale block, nd the round dot mask shapes each block into a cell
    big_colour = np.repeat(np.repeat(colour, scale, axis=0), scale, axis=1)
    big_occ = np.repeat(np.repeat(occ, scale, axis=0), scale, axis=1)
    rows, cols = occ.shape
    cover = big_occ * np.tile(dot, (rows, cols))  # how much cell covers each pixel

    agar = np.array(AGAR, dtype=np.float32)
    picture = agar * (1 - cover[..., None]) + big_colour * cover[..., None]
    return picture.astype(np.uint8)


def dot_mask(scale: int) -> np.ndarray:
    """
    Builds the round cell shape, used for every cell in every frame.
    Square cells would make the plate look like a grid rather than a
    colony.

    Inputs:
    - scale (int): screen pixels per plate pixel

    Returns:
    - A scale x scale array, 1 inside the circle and 0 outside
    """
    import numpy as np

    # a scale x scale tile that is 1 inside a circle and 0 outside, with a soft (anti-aliased) edge so dots look smooth, not jagged
    centre = (scale - 1) / 2
    radius = scale / 2 + 0.35  # slightly bigger, so neighbours touch
    ys, xs = np.mgrid[0:scale, 0:scale]
    distance = np.sqrt((xs - centre) ** 2 + (ys - centre) ** 2)
    return np.clip(radius - distance, 0, 1).astype(np.float32)


### Timing

def blend_position(frame: int, n_frames: int, n_boards: int) -> tuple[int, int, float]:
    """
    Works out where one frame sits between the saved boards, so the video
    always lasts the same time however many boards the run produced.

    Inputs:
    - frame (int): which frame is being drawn
    - n_frames (int): total frames in the video
    - n_boards (int): how many boards were saved

    Returns:
    - The board before, the board after, and how far between them (0 to 1)
    """
    # where this frame sits between the saved boards: returns (board before, board after, how far between them 0..1)
    # e.g. 100 boards over 360 frames -> each step takes ~3.6 frames
    if n_boards == 1:
        return 0, 0, 0.0
    position = frame * (n_boards - 1) / (n_frames - 1)
    i = min(int(position), n_boards - 2)
    return i, i + 1, position - i


### Text and legend

def draw_info(record: dict, width: int, font) -> np.ndarray:
    """
    Draws the strip under the plate: one line of numbers for this step,
    then the colour legend.

    Inputs:
    - record (dict): one step's record from the run's history
    - width (int): width of the plate picture, so the strip matches it
    - font: the pygame font made in render_video

    Returns:
    - The strip as an array, ready to stack under the plate
    """
    import pygame

    # the strip under the plate: one line of numbers, then the legend
    surface = pygame.Surface((width, INFO_HEIGHT))
    surface.fill(AGAR)
    text = ("Step " + str(record["step"]) +
            "    t = " + str(round(record["time"])) + " h" +
            "    dose " + str(round(record["dose"], 1)) +
            "    cells " + str(record["total"]) +
            "    fully resistant " + str(round(100 * record["resistant_fraction"])) + "%")
    surface.blit(font.render(text, True, TEXT), (10, 10))

    x = 10
    for key in ["none", "moderate", "full"]:
        pygame.draw.circle(surface, COLOURS[key], (x + 7, 47), 7)
        label = font.render(LABELS[key], True, TEXT)
        surface.blit(label, (x + 20, 40))
        x += 20 + label.get_width() + 22
    # pygame stores pixels as [x][y]; pictures are [y][x], so swap
    return pygame.surfarray.array3d(surface).swapaxes(0, 1)


### Helpers

def resistance_category(resistance: float) -> str:
    """
    Sorts a resistance value into one of the three colour groups.

    Inputs:
    - resistance (float): a cell's resistance, 0 to 1

    Returns:
    - "none", "moderate" or "full"
    """
    # sorts a resistance value into one of the three colour groups
    # checked from the top down, with ranges instead of ==
    if resistance >= 0.999:
        return "full"
    elif resistance > 0:
        return "moderate"
    return "none"


def plate_width(boards: list[dict]) -> int:
    """
    Works out the plate size from the boards themselves, since the boards only hold the cells and not the plate they sat on.

    Inputs:
    - boards (list[dict]): every saved board

    Returns:
    - The plate's width in pixels
    """
    # the plate size isn't stored in the boards, so work it out from the
    # largest x or y any cell ever had (+1 because positions start at 0)
    largest = 0
    for board in boards:
        for (x, y) in board:
            largest = max(largest, x, y)
    return largest + 1


def even_size(picture: np.ndarray) -> np.ndarray:
    """
    Trims the picture to an even width and height, because video encoders reject odd ones.

    Inputs:
    - picture (np.ndarray): the stacked plate and info strip

    Returns:
    - The same picture, trimmed by at most one row and column
    """
    # video encoders need an even width and height; trim one row or
    # column if needed
    rows, cols = picture.shape[0], picture.shape[1]
    return picture[: rows - rows % 2, : cols - cols % 2]
