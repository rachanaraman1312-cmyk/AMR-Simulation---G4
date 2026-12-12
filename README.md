# AMR-Simulation---G4
## Antibiotic Resistance Evolution Simulator

**Status: complete.** All functions are implemented and the simulation runs end to end.

A simulation of how a bacterial population develops resistance under antibiotic
treatment, where each cell is tracked as its own object. A run alternates
antibiotic doses with growth steps; survival and mutation are resolved cell by
cell on a 2D plate.

The model is organism-agnostic: the antibiotic's MICs and the mutation table are
inputs, not code. The configuration shipped is **Mycobacterium tuberculosis vs
rifampicin**, using two *rpoB* mutations. A different organism-drug pair is set
by editing two lines in `main.py`.

## Questions

- How do the populations of alive and resistant cells change over time?
- How does the resistant fraction of the population change with dose?
- Does the outcome depend on how much resistance is present before treatment starts?

## Model scope

This is a simplified, parameter-driven model. It is not mechanistically accurate
at the genetic level.

- Two well-studied *rpoB* mutations, weighted by how often each is seen in
  clinical isolates: D435Y (low-level resistance) and S450L (high-level).
- A cell carries at most one mutation, for life.
- Mutations arise during division, before the drug arrives. The antibiotic
  selects for resistance; it does not create it.
- The mutation rate is raised during an early phase, because the plate holds
  far fewer cells than a real culture.
- Persister-like cells survive each dose with a small fixed probability,
  without carrying a resistance mutation.
- Only acquired resistance is modelled, apart from the share of starting cells
  set by `initial_resistant_fraction`.

Results should be read as comparisons under these assumptions, not as clinical
predictions.

## Design

### Classes

| Class | Represents |
|---|---|
| `Cell` | One bacterial cell |
| `Mutation` | One resistance mutation, its strength and its fitness cost |
| `Antibiotic` | One antibiotic, with its MIC and high-dose threshold |
| `DosingSchedule` | The doses applied during a run |
| `SimulationParams` | The settings for a run |
| `RunResult` | One run's history, outcome, key event steps and saved boards |

### Main functions

Subroutines are not listed.

| Function | Purpose |
|---|---|
| `run_replicates` | Simulates n runs of the experiment, serial or in parallel |
| `run_simulation` | Performs one run, starting by building the colony |
| `run_until_consistent` | Adds replicates until the measured mean settles |
| `get_dose` | Applies an antibiotic dose and determines survival by the model's rules |
| `growth_step` | Simulates one growth step, including division after dosing |
| `count_update` | Updates cell counts after each dose and growth step |
| `mutation_uptake` | Allocates mutations to individual cells |
| `dose_sweep` | Takes a list of doses and returns one set of results per dose |
| `summary_runs` | Writes the results to CSV |
| `graph_1` | Plots resistant cell populations over time |
| `graph_2` | Plots `dose_sweep` results: resistant fraction against dose |
| `render_video` | Generates the animation for one run |

### File layout

Grouped by what each module touches, so imports only ever run one way.

| File | Job |
|---|---|
| `datatypes.py` | The classes |
| `grid_updates.py` | Changes the plate: mutation, growth, killing |
| `metrics.py` | Reads the plate, never changes it |
| `simulation.py` | Runs one plate or many |
| `outputs.py` | Writes files: CSVs, graphs, video |
| `main.py` | Settings and entry point |

## Outputs

- Per-run CSV summary with averages across runs (`summary_runs`)
- Resistant population over time, one line per run (`graph_1`)
- Resistant fraction against dose, with the MIC marked (`graph_2`)
- An animation of one run (`render_video`)

Every output file is named after the case that produced it.

## Installation and usage

```bash
pip install matplotlib numpy pygame imageio imageio-ffmpeg
python3 main.py
```

The program asks how to run each case: a single plate, a chosen number of
replicates in parallel, or until the result is consistent.

Everything a user normally changes is at the top of `main.py`: the antibiotic
and its MICs, the mutation table, the dosing schedule, the starting-mix cases,
the dose sweep range, and which outputs to make.

Writing CSVs needs no third-party packages — the plotting and video libraries
are imported only inside the functions that use them.

## Reproducibility

Every run is seeded, and replicate *i* uses `base_seed + i`. The same configuration and seed always produces the same run, and serial and parallel execution produce identical results.

## Known limitations

- Time is reported in steps. One step is one round of division opportunity, not a generation; the step length is not calibrated to *M. tuberculosis*'s doubling time.
- The fitness cost is a single scaling parameter applied to all mutations, so the stronger mutation always pays the higher cost.
  In the literature S450L is both the stronger and the fitter mutation.
- `is_saturated` tests whether *resistant* cells fill the plate, not whether the plate is full.
- `render_video` infers the plate size from the furthest cell in any saved board, so a run that never reaches the edge renders slightly narrow.

## Testing

Verified by: identical output for a repeated seed; identical results from serial
and parallel execution; mutation counts checked against the expected rate.

## Team

Ashna Surana  
Rachana Raman

## Data

[TO DO: state the source of the rifampicin MIC and *rpoB* mutation frequencies
actually used, or remove the CARD entry if CARD was not the source.]

## References

1. Alcock BP, et al. CARD 2023: expanded curation, support for machine learning, and resistome prediction at the Comprehensive Antibiotic Resistance Database. *Nucleic Acids Research*. 2023;51(D1):D690-D699. https://doi.org/10.1093/nar/gkac920
2. Baym M, et al. Spatiotemporal microbial evolution on antibiotic landscapes. *Science*. 2016;353(6304):1147-1151. https://doi.org/10.1126/science.aag0822
3. Gil J, Polański A. Application of Gillespie algorithm for simulating evolution of fitness of microbial population. Applied Computer Science. 2022;18(4):5-15. https://doi.org/10.35784/acs-2022-25
4. Lee J, Blumberg S. abx_amr_simulator: A simulation environment for antibiotic prescribing policy optimization under antimicrobial resistance. SoftwareX. 2026;35:102872. https://doi.org/10.1016/j.softx.2026.102872
5. Pineda-Krch M. GillespieSSA: Implementing the Gillespie Stochastic Simulation Algorithm in R. Journal of Statistical Software. 2008;25(12):1-18. https://doi.org/10.18637/jss.v025.i12
6. Field Day Lab. Antibiotic Resistance. Vault Learning Games Library. https://vaultlearninggames.org/antibiotic-resistance
7. Cairns N. Antibiotic Resistance Simulation. Science Simulations. https://sciencesimulations.com/en/simulations/life-sciences/antibiotic-resistance
