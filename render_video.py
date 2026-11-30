## code written using claude; commenting by Ashna

import os
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")  # quiet import
import numpy as np
import pygame
import imageio
from required_classes import RunResult


### Colours (R, G, B)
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
INFO_HEIGHT = 70                 # pixels under the plate for text + legend


def render_video(result: RunResult, seconds: int = 12, fps: int = 30,
                 path: str = "render_video.mp4", scale: int = 6) -> str:
    """
    Render one run as a smooth mp4 of the cells on the plate.

    - Each living cell is drawn as a round dot at its real position, coloured by resistance (grey 0, orange 0.5, red 1.0) on a pale agar background. 
    - Frames between two saved boards blend smoothly from one to the next, so new cells fade in and dying cells fade out. 
    - Under the plate: step, time, dose, cell count, resistant share and a colour legend. 

    Inputs:
        result: RunResult from ONE run, made with params.save_boards = True.
        seconds: Length of the video. Default 12.
        fps: Frames per second. Default 30.
        path: File to save the mp4 to.
        scale: Screen pixels per plate pixel. Default 6.

    Returns:
        Path of the saved mp4 file.
    """
    if len(result.boards) == 0:
        raise ValueError("this run has no saved boards; run it with save_boards=True")

    pygame.font.init()
    font = pygame.font.SysFont(None, 22)

    grid_size = plate_width(result.boards)
    dot = dot_mask(scale)  # round cell shape for every frame

    # turn every board into colour and occupancy arrays once
    colours, occupied = [], []
    for board in result.boards:
        c, o = board_arrays(board, grid_size)
        colours.append(c)
        occupied.append(o)

    n_frames = seconds * fps
    writer = imageio.get_writer(path, fps=fps, codec="libx264",
                                quality=9, macro_block_size=1)
    info_cache = {}  # text strip per board, drawn once for each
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
    # one board: a colour for every pixel (grid x grid x 3) and an occupancy map (1.0 where a cell is, 0.0 where the agar is bare)
    colour = np.zeros((grid_size, grid_size, 3), dtype=np.float32)
    occupied = np.zeros((grid_size, grid_size), dtype=np.float32)
    for (x, y), resistance in board.items():
        colour[y, x] = COLOURS[resistance_category(resistance)]  # row = y
        occupied[y, x] = 1.0
    return colour, occupied


def draw_plate(colour_a: np.ndarray, occ_a: np.ndarray,
               colour_b: np.ndarray, occ_b: np.ndarray,
               alpha: float, scale: int, dot: np.ndarray) -> np.ndarray:
    # the plate at a point between board a (alpha = 0) and board b (alpha = 1) occupancy blends from a to b, so cells fade in and out 
    # where a pixel holds a cell in both boards, its colour blends too
    occ = (1 - alpha) * occ_a + alpha * occ_b
    # colour of each pixel: blend where both boards have a cell, otherwise use whichever board has one
    both = (occ_a > 0) & (occ_b > 0)
    colour = np.where(occ_b[..., None] > 0, colour_b, colour_a)
    colour = np.where(both[..., None],
                      (1 - alpha) * colour_a + alpha * colour_b, colour)

    # scale up: every plate pixel becomes a scale x scale block, and the round dot mask shapes each block into a cell
    big_colour = np.repeat(np.repeat(colour, scale, axis=0), scale, axis=1)
    big_occ = np.repeat(np.repeat(occ, scale, axis=0), scale, axis=1)
    rows, cols = occ.shape
    cover = big_occ * np.tile(dot, (rows, cols))  # how much cell covers each pixel

    agar = np.array(AGAR, dtype=np.float32)
    picture = agar * (1 - cover[..., None]) + big_colour * cover[..., None]
    return picture.astype(np.uint8)


def dot_mask(scale: int) -> np.ndarray:
    # a scale x scale tile that is 1 inside a circle and 0 outside, with a soft (anti-aliased) edge so dots look smooth, not jagged
    centre = (scale - 1) / 2
    radius = scale / 2 + 0.35  # slightly bigger, so neighbours touch
    ys, xs = np.mgrid[0:scale, 0:scale]
    distance = np.sqrt((xs - centre) ** 2 + (ys - centre) ** 2)
    return np.clip(radius - distance, 0, 1).astype(np.float32)


### Timing

def blend_position(frame: int, n_frames: int, n_boards: int) -> tuple[int, int, float]:
    # where this frame sits between the saved boards: returns (board before, board after, how far between them 0..1)
    if n_boards == 1:
        return 0, 0, 0.0
    position = frame * (n_boards - 1) / (n_frames - 1)
    i = min(int(position), n_boards - 2)
    return i, i + 1, position - i


### Text and legend

def draw_info(record: dict, width: int, font) -> np.ndarray:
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
    # sorts a resistance value into one of the three colour groups
    # checked from the top down, with ranges instead of ==
    if resistance >= 0.999:
        return "full"
    elif resistance > 0:
        return "moderate"
    return "none"


def plate_width(boards: list[dict]) -> int:
    # the plate size isn't stored in the boards, so work it out from the
    # largest x or y any cell ever had (+1 because positions start at 0)
    largest = 0
    for board in boards:
        for (x, y) in board:
            largest = max(largest, x, y)
    return largest + 1


def even_size(picture: np.ndarray) -> np.ndarray:
    # video encoders need an even width and height; trim one row or
    # column if needed
    rows, cols = picture.shape[0], picture.shape[1]
    return picture[: rows - rows % 2, : cols - cols % 2]
