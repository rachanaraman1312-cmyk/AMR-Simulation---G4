"""
Organism- and drug-specific data.

Everything value here is derived from literature. 
To simulate a different organism or antibiotic, add a Preset below, no other files need to be changed. 
Experiment settings (grid size, replicates, dose sweep) are in main.py, not here.
"""

from dataclasses import dataclass
from datatypes import Antibiotic, check_range


@dataclass
class Preset:
    """
    One organism-drug system from literature.

    Fields:
    - organism (str): the species being modelled
    - antibiotic (Antibiotic): the drug, its MIC and its high-dose threshold
    - mutations (dict): name -> (strength, weight). Strength is how much resistance the mutation gives, 0 to 1. 
      Weight is how often it is seen, and the weights add up to 1
    - mutation_rate (float): chance a dividing cell gains a mutation
    - sources (str): where these numbers came from
    """

    organism: str
    antibiotic: Antibiotic
    mutations: dict[str, tuple[float, float]]
    mutation_rate: float
    sources: str

    def __post_init__(self) -> None:
        # the weights are picked from like a lucky dip, so they have to add up to 1
        total = sum(weight for _, weight in self.mutations.values())
        check_range("mutation weights", total, 0.999, 1.001)

        # strength is a share of full resistance, weight is a part of 1
        for name, (strength, weight) in self.mutations.items():
            check_range(name + " strength", strength, 0.0, 1.0)
            check_range(name + " weight", weight, 0.0, 1.0)

        check_range("mutation_rate", self.mutation_rate, 0.0, 1.0)

    def summary(self) -> str:
        """
        One line for CLI, so a run shows what it simulated.

        Inputs:
        - Nothing

        Outputs:
        - A string, e.g. "Mycobacterium tuberculosis vs rifampicin"
        """
        return self.organism + " vs " + self.antibiotic.name


# MTB vs Rifamycin (rifampicin)
MTB_RIFAMPICIN = Preset(
    organism="Mycobacterium tuberculosis",
    antibiotic=Antibiotic(
        name="rifampicin",
        drug_class="rifamycin",
        mic=0.125,                  # wild-type MIC, mg/L
        high_dose_threshold=4.0,    # MIC of the low-level mutant, D435Y
    ),
    mutations={
        # name: (strength, weight)
        "rpoB_D435Y": (0.5, 0.12),  # low-level resistance, less common
        "rpoB_S450L": (1.0, 0.88),  # high-level resistance, the stronger one
    },
    # per-division rate for rpoB. 
    #The plate holds far fewer cells than a real culture, so params.early_multiplier scales this up during the early phase rather than the rate being changed here
    mutation_rate=1e-8,
    sources="FILL IN -- see note below",
)


# To add an organism, copy the block above and register it below.

PRESETS: dict[str, Preset] = {
    "mtb_rifampicin": MTB_RIFAMPICIN,
}
