# NR-V2X Sidelink Performance Evaluation

This project explores the performance of NR-V2X Mode 2 (autonomous resource selection) using ns-3 and the 5G-LENA extension. It investigates how vehicles autonomously share radio resources without base-station assistance in a highway scenario and analyzes the trade-offs between communication reliability, vehicle density, resource selection algorithms, and retransmission strategies.

## Key Research Objectives

1. **Vehicle Density Impact:** Evaluate how increasing vehicle density affects reception reliability over the PC5 interface.

2. **Resource Selection Mechanisms:** Compare the performance of sensing-based resource selection against random selection.
   - **Impact of Vehicle Density on Resource Selection Mechanisms:** Compare the performance of sensing-based resource selection against random selection across varying vehicle densities.

3. **Redundancy vs. Interference:** Investigate whether blind retransmissions improve message delivery or increase channel congestion under heavy loads.

A separate application-level evaluation experiment is also performed. This aims at simulating a 3GPP TS 22.186 R.5.2-004 vehicle platooning scenario.

All the experiment scripts are present in the `/scripts` directory.

The experiment result CSVs are present in the `/experiments/experiment_[number]/analysis` directory.

The generated plots can be found in the `/experiments/experiment_[number]/results/plots` directory.

## Requirements

To build and run the simulations and analyse the results, the following are required:

- **Linux environment** (Ubuntu recommended).
- **ns-3.48** network simulator.
- **5G-LENA NR-V2X extension**, using the compatible `5g-lena-v5.1.y` version.
- **C++ build tools**, including a C++ compiler and CMake.
- **Python 3** with the following packages:
  - `pandas`
  - `matplotlib`
- **Bash** for executing the experiment scripts.

The project must be placed in the ns-3 working directory, with the NR-V2X extension available and configured.

The experiment scripts handle simulation execution and result collection, while the Python scripts process the generated SQLite databases and produce CSV summaries and plots.
