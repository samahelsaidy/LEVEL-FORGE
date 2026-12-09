
# LEVEL FORGE
### Autonomous Multi-Agent Game Level Designer

**Team Name:** Phoenix  
**Course:** Introduction to Algorithms  
**Faculty:** Faculty of Artificial Intelligence  
**University:** Kafr El-Sheikh University  
**Instructor:** Dr. Fatma M. Talaat  
**Academic Year:** 2026–2027  

## Team Members

| No. | Student Name |
|---|---|
| 1 | Samah Ramadan Nagy |
| 2 | Sara Mahmoud Mahmed |
| 3 | Rana Tarek El Sayed |
| 4 | Rana Ahmed Fathy Zaky |
| 5 | Rajaa Sobhy Ahmed |
| 6 | Doaa Ahmed Fouad |

---

## 🎥 Project Demo

Watch the full project demonstration:

[LEVEL FORGE – Project Demo](https://drive.google.com/file/d/1T87ZR7w87F7EGffesKu6caJfZexKZvIF/view?usp=sharing)


## Project Overview

LEVEL FORGE is a desktop application built with **Python and PySide6**. It uses six autonomous agents that collaborate through structured messages to generate, test, evaluate, and optimize playable 2D game levels.

The project focuses on generating levels that are:
- Playable and solvable.
- Fair in enemy and obstacle placement.
- Balanced according to the selected difficulty.
- Optimized using search and evolutionary algorithms.

All levels can be played directly inside the application.

## The Problem

Manually designing game levels takes time, while purely random generation can produce broken or unfair levels. For example, an exit may be unreachable, a key may be placed behind its own locked door, or an enemy may appear too close to the starting point.

LEVEL FORGE addresses these problems by combining procedural generation, autonomous agents, graph algorithms, validation, and optimization.

## Autonomous Multi-Agent System

The project contains six specialized agents:

| Agent | Main Responsibility |
|---|---|
| Coordinator | Manages the workflow and coordinates the agents. |
| Environment Generator | Generates the map, rooms, corridors, and obstacles. |
| Enemy Placement | Places enemies and traps according to difficulty and fairness rules. |
| Puzzle | Places keys, locked doors, objectives, and coins while maintaining solvability. |
| Tester | Validates levels and simulates gameplay. |
| Optimizer | Uses a Genetic Algorithm to improve level quality. |

Agents communicate through a centralized **MessageBus** using structured messages. Their messages and activities are displayed in the Agent Control Center.

## System Workflow

1. Configure the level settings.
2. Generate the map.
3. Place enemies and traps.
4. Add puzzles and objectives.
5. Test the generated level.
6. Identify errors and evaluate quality.
7. Optimize the level using a Genetic Algorithm.
8. Test the optimized level.
9. Accept the final level if it satisfies the validation requirements.

Invalid levels are never accepted as final results.

## Algorithms Used

| Algorithm | Purpose |
|---|---|
| BFS | Reachability, connectivity, and shortest paths in unweighted grids. |
| DFS | Map exploration, connected components, and bounded path counting. |
| A* | Efficient pathfinding using the Manhattan distance heuristic. |
| Dijkstra | Weighted pathfinding that considers dangerous areas. |
| Fixed-point Puzzle Solver | Checks whether keys and locked doors can be solved correctly. |
| Procedural Content Generation (PCG) | Generates rooms, corridors, caves, and map layouts. |
| Genetic Algorithm (GA) | Improves complete levels through selection, crossover, mutation, repair, and elitism. |
| Level Validation | Checks structure, reachability, solvability, and enemy fairness. |

### Fitness Function

The Genetic Algorithm evaluates valid levels using a fitness function based on:

- Playability
- Difficulty matching
- Completion time
- Challenge diversity
- Entity distribution

Invalid levels receive a lower score than valid levels, ensuring that broken levels cannot outperform valid ones.

## Screenshots

The following screenshots show the application's main interface and gameplay.

| Create Level | Agent Control Center |
|---|---|
| ![Create Level](docs/screenshots/create_level.png) | ![Agents](docs/screenshots/agents.png) |

| Play Page | Welcome Screen |
|---|---|
| ![Play Page](docs/screenshots/play_tutorial.png) | ![Welcome Screen](docs/screenshots/welcome.png) |

## Application Features

The application contains three main pages:

### 1. Create Level
- Configure map size and difficulty.
- Select the number of enemies and puzzles.
- Generate and test levels.
- Optimize levels using the Genetic Algorithm.
- Compare the initial and optimized levels.
- Save and load levels.
- View detailed algorithm and optimization reports.

### 2. Agents
- Monitor all six agents.
- View their current status and latest actions.
- Follow the communication log.
- Inspect technical messages exchanged through the MessageBus.

### 3. Play
- Play generated levels using the keyboard.
- Collect keys and objectives.
- Open locked doors.
- Avoid enemies and traps.
- Use hints to find the next target.
- Restart or create another level.

### Game Controls

| Key | Action |
|---|---|
| Arrow Keys / W A S D | Move |
| Space | Wait one turn |
| R | Restart the level |

### Difficulty Levels

| Difficulty | Lives |
|---|---:|
| Easy | 5 |
| Medium | 3 |
| Hard | 2 |

## Technologies

- Python 3.11+
- PySide6
- NumPy
- Matplotlib
- Pytest

## Installation

Make sure Python 3.11 or newer is installed.

```bash
git clone https://github.com/samahelsaidy/LEVEL-FORGE.git
cd LEVEL-FORGE

python -m venv .venv
```

**Windows (Command Prompt):**
```bat
.venv\Scripts\activate.bat
```

**macOS / Linux:**
```bash
source .venv/bin/activate
```

Install the dependencies:

```bash
pip install -r requirements.txt
```

## Running the Application

Launch the graphical application:

```bash
python main.py
```

Run in CLI mode:

```bash
python main.py --cli --seed 7 --difficulty hard --save levels/my_level.json
```

Run automated tests:

```bash
python -m pytest
```

Run all benchmark experiments:

```bash
python -m evaluation.run_benchmarks
```

Run a quick benchmark:

```bash
python -m evaluation.run_benchmarks --quick
```

Generate the benchmark report:

```bash
python -m evaluation.make_report
```

## Testing

The project includes **166 automated tests** covering:

- Graph algorithms and pathfinding.
- Puzzle solving and level validation.
- Enemy placement and fairness.
- Agent communication.
- Genetic Algorithm and fitness evaluation.
- Game engine and save/load functionality.
- Procedural generation.
- Benchmark experiments.
- GUI navigation and gameplay workflows.
- UI design, visual assets, theme consistency, and gameplay interface components.

Run the complete test suite:

```bash
python -m pytest
```

**Latest local test run:** 166 passed in 103.54 seconds.

GUI tests use Qt's offscreen platform. They do not replace testing the application on a real desktop environment.

## Benchmarks and Results

The project includes six benchmark experiments comparing:

1. Random generation and Genetic Algorithm optimization.
2. BFS, A*, and Dijkstra pathfinding.
3. Initial and optimized level quality.
4. Different Genetic Algorithm population sizes.
5. Different mutation rates.
6. Easy, Medium, and Hard difficulty levels.

The experiments use eight levels per experiment, with a Genetic Algorithm limit of 25 generations.

### Main Results

- Random generation achieved **50% valid levels**, while Random + GA achieved **100% valid levels**.
- The full agent pipeline improved average quality from **83.3 to 98.1**.
- A* explored fewer nodes than BFS and Dijkstra on the tested unweighted grids.
- The optimized levels showed fewer validation issues.

Detailed results, raw data, and charts are available in the `results/` directory.

## Limitations and Future Work

- Reinforcement Learning is not implemented.
- The playtest bot uses heuristic planning rather than a learned policy.
- Enemy behaviors are intentionally simple.
- The path counter is bounded because simple-path counting can be exponential.
- Benchmark experiments use a limited sample of levels.
- GUI automated tests use the Qt offscreen platform; platform-specific behavior may vary.

Future improvements may include a Q-learning agent, more advanced enemy behaviors, and larger benchmark experiments.

## Project Structure

```text
LEVEL-FORGE/
│
├── agents/          # Six autonomous agents
├── algorithms/      # Graph algorithms, puzzle solver, validation
├── communication/  # MessageBus and message handling
├── generation/      # Procedural map generation
├── optimization/    # Fitness function and Genetic Algorithm
├── game/            # Game engine, simulation, persistence
├── gui/             # PySide6 application interface
├── evaluation/      # Benchmark experiments and reports
├── tests/           # Automated tests
├── assets/          # Application assets
├── config/          # Configuration files
├── docs/            # Documentation and screenshots
├── levels/          # Sample levels
├── results/         # Benchmark results and charts
│
├── main.py
├── app_config.py
├── requirements.txt
├── pytest.ini
└── README.md
```
