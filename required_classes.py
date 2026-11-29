from dataclasses import dataclass, field


def check_range(name, value, low, high):
    # Error check: raises an error if value is outside [low, high]
    # name is only used to make the error message readable
    if value < low or value > high:
        raise ValueError(name + " must be between " + str(low) + " and " + str(high))


@dataclass
class SimulationParams:
    """
    Settings that control one growth simulation

    Attributes:
        t (float): Size of one time step, in hours.
        max_steps (int): Safety limit on steps per run; the plate itself (grid_size) caps the population.
        n_replicates (int): Repeats of each case.
        threshold (float): Fraction of living cells that must be fully resistant (1.0) to count as takeover. Recorded, but does not stop the run. Default 0.9.
        saturation_fraction (float): Fraction of the whole plate that must be fully resistant cells to count as saturation. The run stops here. Default 0.99.
        grid_size (int): Width and height of the plate in pixels, one cell per pixel.
        initial_cells (int): Size of the starting colony.
        initial_resistant_fraction (float): Share of the starting cells that begin with a mutation. 0.5 = equal sensitive and resistant, below 0.5 = more sensitive, above 0.5 = more resistant.
        base_division_prob (float): Division probability per step of a cell with no mutation.
        cost_per_strength (float): Division penalty per unit of mutation strength. This decides how strongly weak mutants outcompete strong ones.
        mutation_rate (float): Probability that a mutation-free cell gains a mutation (once at the start, and at each division).
        early_phase_hours (float): Window with a higher mutation rate.
        early_multiplier (float): How much the mutation rate is increased by during the early phase.
        survivor_fraction (float): Chance that a cell the dose would kill survives anyway (a persister) at every dose.
        stall_steps (int): After the last dose, stop the run if the colony has not changed for this many steps (nothing can change any more: no space, no doses left).
        save_boards (bool): Save board snapshots for render_video.
        board_interval (int): Save one board every this many steps.
    """
    # time and stopping
    t: float = 1.0                       # hours per step
    max_steps: int = 1000                # safety limit
    n_replicates: int = 10               # runs per case
    threshold: float = 0.9               # takeover: 90% of living cells
    saturation_fraction: float = 0.99    # saturation: 99% of the plate

    # plate and starting colony
    grid_size: int = 100                 # 100 x 100 plate
    initial_cells: int = 20              # cells at the start
    initial_resistant_fraction: float = 0.0  # 0 = all start sensitive

    # growth
    base_division_prob: float = 0.5      # chance per step, no mutation
    cost_per_strength: float = 0.2       # full strength: 0.5 * (1 - 0.2) = 0.4

    # mutation
    mutation_rate: float = 0.001         # chance a cell gains a mutation
    early_phase_hours: float = 10.0      # first 10 hours
    early_multiplier: float = 5.0        # mutate 5x more often

    # antibiotic response
    survivor_fraction: float = 0.07      # 7% persisters at each dose

    stall_steps: int = 20                # stop after 20 unchanged steps

    # video (off by default to save memory)
    save_boards: bool = False
    board_interval: int = 5              # one board every 5 steps

    def __post_init__(self):
        # runs automatically right after __init__ has set all the fields
        # fractions and probabilities have to be between 0 and 1
        check_range("threshold", self.threshold, 0, 1)
        check_range("saturation_fraction", self.saturation_fraction, 0, 1)
        check_range("initial_resistant_fraction", self.initial_resistant_fraction, 0, 1)
        check_range("base_division_prob", self.base_division_prob, 0, 1)
        check_range("cost_per_strength", self.cost_per_strength, 0, 1)
        check_range("mutation_rate", self.mutation_rate, 0, 1)
        check_range("survivor_fraction", self.survivor_fraction, 0, 1)

        # the raised early rate is still a probability
        check_range("mutation_rate * early_multiplier",
                    self.mutation_rate * self.early_multiplier, 0, 1)

        # things that must be positive
        if self.t <= 0:
            raise ValueError("t must be greater than 0")
        if self.max_steps < 1:
            raise ValueError("max_steps must be at least 1")
        if self.n_replicates < 1:
            raise ValueError("n_replicates must be at least 1")
        if self.stall_steps < 1:
            raise ValueError("stall_steps must be at least 1")
        if self.board_interval < 1:
            raise ValueError("board_interval must be at least 1")

        # the starting colony has to fit on the plate
        if self.initial_cells < 1 or self.initial_cells > self.grid_size ** 2:
            raise ValueError("initial_cells must be between 1 and grid_size ** 2")

    def plate_size(self):
        # total number of pixels on the plate = the most cells it can hold
        return self.grid_size ** 2


@dataclass
class Antibiotic:
    """
    Properties of one drug against one organism.

    Attributes:
        name (str): Name of the drug.
        drug_class (str): Pharmaceutical class
        mic (float): Minimum Inhibitory Concentration (MIC) from the literature, in the same units as the doses. 
        - At or above it, cells with no mutation cannot divide.
        high_dose_threshold (float): At or above this dose, moderately resistant cells cannot divide either
    """
    name: str
    drug_class: str
    mic: float
    high_dose_threshold: float

    def __post_init__(self):
        # initial checkpoints
        if self.mic <= 0:
            raise ValueError("MIC must be positive")
        if self.high_dose_threshold <= self.mic:
            raise ValueError("high dose threshold should exceed MIC")

    def inhibits_sensitive_cells(self, dose):
        # checks if the current dose is above or below the MIC
        # at or above the MIC, cells with no mutation can't divide
        return dose >= self.mic

    def inhibits_moderate_cells(self, dose):
        # at or above the high dose threshold, moderately resistant
        # cells can't divide either
        return dose >= self.high_dose_threshold


@dataclass
class DosingSchedule:
    """
    Antibiotic dosing plan for one run

    - Supports a single dose, repeated doses of the same strength, or repeated doses that rise by a fixed percentage (compounded).
    - The first dose is given once the colony covers first_dose_fraction of the plate (the model's stand-in for mid-log phase).

    Attributes:
        initial_dose (float): Strength of dose number 0.
        pct_increase (float): Percentage added at each dose. 0 means every dose is the same.
        max_dose (float | None): Optional upper limit on the dose.
        n_doses (int): Total number of doses. 1 means a single dose. 
        interval_hours (float): Time between doses.
        first_dose_fraction (float): Fraction of the plate the colony must cover before the first dose.
    """
    initial_dose: float
    pct_increase: float = 0.0
    max_dose: float | None = None
    n_doses: int = 1
    interval_hours: float = 24.0
    first_dose_fraction: float = 0.2

    def __post_init__(self):
        # initial checkpoints
        if self.initial_dose <= 0:
            raise ValueError("Initial dose cannot be less than or equal to zero")
        if self.pct_increase < 0:
            raise ValueError("For this program, percentage increase has to be positive")
        if self.max_dose is not None and self.max_dose < self.initial_dose:
            raise ValueError("maximum dosage cannot be less than the initial dosage")
        if self.n_doses < 1:
            raise ValueError("n_doses must be at least 1")
        if self.interval_hours <= 0:
            raise ValueError("interval_hours must be greater than 0")
        # 0 would dose an empty plate; above 1 the colony could never get there
        if self.first_dose_fraction <= 0:
            raise ValueError("first_dose_fraction must be greater than 0")
        check_range("first_dose_fraction", self.first_dose_fraction, 0, 1)

    def ready_to_start(self, population, plate_size):
        # True once the colony covers enough of the plate
        # plate_size = grid_size ** 2
        return population >= self.first_dose_fraction * plate_size

    def dose_number_at(self, time, t, start_time):
        # returns which dose is given in the step from time to time + t,
        # or None if no dose is given in this step
        # start_time is when the colony first became ready (None until then)
        if start_time is None:
            return None  # colony not ready yet
        elapsed = time - start_time
        # which dose number is closest to this time?
        k = round(elapsed / self.interval_hours)
        # is that dose's exact time inside this step?
        # (checking a window instead of "divides evenly" avoids float
        # rounding problems like 70.99999 instead of 71)
        dose_time = start_time + k * self.interval_hours
        if not (time <= dose_time < time + t):
            return None  # between doses
        if k < 0 or k >= self.n_doses:
            return None  # before the first dose or after the last
        return k

    def is_finished(self, time, start_time):
        # True once the last dose has been given (no more doses to come)
        if start_time is None:
            return False  # dosing hasn't even started
        last_dose_time = start_time + (self.n_doses - 1) * self.interval_hours
        return time > last_dose_time

    def dose_at(self, dose_number):
        # strength of a given dose number
        if dose_number < 0:
            raise ValueError("dose number cannot be negative")
        # compounded: initial * (1 + pct/100) ^ dose_number
        dose = self.initial_dose * (1 + self.pct_increase / 100) ** dose_number
        # if the calculated dose is greater than max_dose (if given), we need to select max_dose
        if self.max_dose is not None:
            dose = min(dose, self.max_dose)
        return dose

    def doses(self):
        # list of every dose in the schedule, in order
        result = []
        for k in range(self.n_doses):
            result.append(self.dose_at(k))
        return result

    def mode(self):
        # label for plots and the summary table
        if self.n_doses == 1:
            return "single_dose"
        if self.pct_increase == 0:
            return "pulsing_doses_same"
        return "pulsing_doses_increasing"


@dataclass
class Mutation:
    """
    Gives the cell resistance to the anitbiotic 
    - A cell carries at most one.

    Daughters share their parent's Mutation object, so it never changes after it is made.

    Attributes:
        name (str): Which mutation this is
        origin (int): 0 if the cell already had it at the start of the run (pre-existing), 1 if it was gained during the run (acquired).
        strength (float): Resistance the mutation gives: 0.5 moderate, 1.0 full.
        division_penalty (float): Fraction by which the mutation slows division. 
        - Equals params.cost_per_strength * strength, so stronger mutations are costlier.
    """
    name: str
    origin: int
    strength: float
    division_penalty: float

    def __post_init__(self):
        # initial checkpoints
        if self.origin not in (0, 1):
            raise ValueError("origin must be 0 (pre-existing) or 1 (acquired)")
        # only the two resistance levels the model (and the video colours) use
        if self.strength not in (0.5, 1.0):
            raise ValueError("strength must be 0.5 (moderate) or 1.0 (full)")
        # a penalty of 1 or more would stop the cell dividing completely
        if self.division_penalty < 0 or self.division_penalty >= 1:
            raise ValueError("division_penalty must be at least 0 and below 1")

    def is_full(self):
        # True for a full-strength mutation
        return self.strength == 1.0


@dataclass
class Cell:
    """
    A single bacterial cell. Cells do not move.

    Attributes:
        alive (bool): False once the cell has died where dead cells stay dead; a new cell can later grow into the same pixel.
        resistance (float): 0.0 not resistant, 0.5 moderately resistant, 1.0 resistant. 
        - Always equals the mutation's strength (0.0 if there is no mutation), so change it only through gain_mutation.
        mutation (Mutation): The cell's mutation, or None if it has none.
        position (tuple[int, int]): (x, y) pixel location on the grid.
        generation (int): Number of divisions since the starting colony
        - (0 for starting cells).
    """
    alive: bool = True
    resistance: float = 0.0
    mutation: Mutation | None = None
    position: tuple[int, int] = (0, 0)
    generation: int = 0

    def __post_init__(self):
        # resistance and mutation must agree, so they can never contradict each other
        if self.mutation is None:
            expected = 0.0
        else:
            expected = self.mutation.strength
        if self.resistance != expected:
            raise ValueError("resistance must equal the mutation's strength (0.0 if none)")
        if self.generation < 0:
            raise ValueError("generation cannot be negative")

    ## Game of Life style alive/dead rules

    # the cell dies; dead cells never come back
    def die(self):
        self.alive = False
        
# True if this cell can divide at the current dose
    def can_grow(self, dose, antibiotic):
        if not self.alive:
            return False  # dead cells stay dead
        if self.is_full_strength():
            return True  # fully resistant, the drug never stops it
        if self.resistance > 0:
            return not antibiotic.inhibits_moderate_cells(dose)
        return not antibiotic.inhibits_sensitive_cells(dose)

    ### Mutation

    def gain_mutation(self, mutation):
        # gives the cell a mutation if it has none
        # returns True if it was given, False if the cell already had one
        if self.mutation is not None:
            return False  # locked into its first mutation for life
        self.mutation = mutation
        self.resistance = mutation.strength  # keep the two values the same/matching
        return True

    def is_full_strength(self):
        # True if the cell is fully resistant
        return self.resistance == 1.0

    ### Division

    def division_prob(self, params):
        # chance this cell divides in one step (when the drug allows it)
        if self.mutation is None:
            return params.base_division_prob
        # a mutation slows division by its penalty fraction
        return params.base_division_prob * (1 - self.mutation.division_penalty)

    def divide(self, new_position):
        # binary fission: one cell becomes two new cells, both one generation older; returns the daughter placed at new_position the daughter inherits the parent's mutation (or lack of one)
        self.generation += 1
        return Cell(True, self.resistance, self.mutation, new_position, self.generation)


@dataclass
class RunResult:
    """
    Everything one run of run_simulation produced.

    history holds one record (a dict made by count_update) per step, so history[i] describes step i. Every record has these keys:
        "step"                 step number
        "time"                 time in hours
        "dose"                 drug level during this step (0.0 = none)
        "total"                living cells
        "dead"                 cells killed so far (running total)
        "sensitive"            living cells with resistance 0.0
        "moderate"             living cells with resistance 0.5
        "resistant"            living cells with resistance 1.0
        "resistant_fraction"   resistant / total (0.0 if total is 0)
        "n_sensitive_divided"  sensitive cells that divided this step
        "mean_generation"      average generation of living cells

    Attributes:
        seed (int): Random seed that produced this run.
        outcome (str): The run's biological outcome:
            "full_resistance": fully resistant cells took over (the
                plate saturated, or they reached params.threshold of the living cells where nothing could change anymore).
            "partial_resistance": the plate filled, with mostly moderately resistant cells (only partial resistance was selected).
            "susceptible_growth": the plate filled mostly with sensitive cells (the dose was too weak to stop them).
            "suppressed": no growth possible and only a few survivors left (e.g. persisters blocked by the drug).
            "eradicated": every cell was killed.
            "time_limit": params.max_steps reached before it settled.
        history (list[dict]): One record per step (keys above).
        takeover_step (int | None): First step where resistant cells reached params.threshold of living cells or None if it never happened
        saturation_step (int | None): First step where resistant cells filled params.saturation_fraction of the plate or None if it never happened
        first_dose_step (int | None): Step of the first dose or None if the colony never got big enough to be dosed
        boards (list[dict]): Board snapshots {(x, y): resistance} for render_video; empty unless params.save_boards is True.
        board_steps (list[int]): Step number of each saved board
    """
    seed: int
    outcome: str = ""
    history: list = field(default_factory=list)
    takeover_step: int | None = None
    saturation_step: int | None = None
    first_dose_step: int | None = None
    boards: list = field(default_factory=list)
    board_steps: list = field(default_factory=list)

    def final(self):
        # the last record, i.e. the state when the run stopped
        return self.history[-1]

    def series(self, key):
        # one value per step for a given key, e.g. series("resistant")
        # gives the resistant count at every step (ready to plot)
        values = []
        for record in self.history:
            values.append(record[key])
        return values

