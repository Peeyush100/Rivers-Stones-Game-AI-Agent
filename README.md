# 🎮 River and Stones — AI Agent 

A two-player strategic board game where you race to get **4 of your stones into the opponent's scoring zone**. This project includes a GUI, a CLI, and an intelligent AI agent built using advanced game-tree search.

---

## Project Structure

```
├── gameEngine.py      # Main game engine, GUI, CLI, and argument parsing
├── agent.py           # Agent framework: BaseAgent, RandomAgent, StudentAgent loader
├── student_agent.py   # The AI implementation (my bot lives here)
└── requirements.txt   # Python dependencies
```

---

## The AI Model — `StudentAgent`

The AI is implemented in `student_agent.py` as `StudentAgent`, a class inheriting from `BaseAgent`. It uses a combination of classical game-tree search techniques and hand-tuned heuristics specifically designed for River and Stones.

### Core Algorithm: Iterative-Deepening Minimax with Alpha-Beta Pruning

The agent uses **iterative deepening** (depth 1 → up to 4) with a **time budget** per move. At each depth, it runs full **minimax search** with **alpha-beta pruning** to cut branches that cannot affect the result.

```
StudentAgent.choose()
    └── Iterative Deepening (depth 1..4)
         └── _minimax(board, depth, alpha, beta, maximizing)
              ├── Alpha-Beta Pruning
              ├── Transposition Table lookup (Zobrist hashing)
              └── _quiescence() — when position is volatile
```

### Key AI Components

| Component | Description |
|---|---|
| **Zobrist Hashing** | Fast board state fingerprinting for transposition table keys |
| **Transposition Table** | Caches previously evaluated positions to avoid re-computation |
| **Opening Book** | Pre-programmed first ~7 moves to rush central stones forward and flip them to vertical rivers (highways) |
| **Quiescence Search** | Extends search when position is "volatile" (push available or stone near goal), up to 4 extra plies |
| **Move Ordering** | Scores/sorts moves before searching to find good moves early (improves α-β pruning) |
| **Repetition Detection** | Avoids repeating positions (deque of last 6 board hashes) |
| **Adaptive Time Limit** | Uses **1.2s** per move for the first 10 moves, **0.8s** thereafter |

### Evaluation Function — `enhanced_evaluate_board()`

The evaluation is **heavily offensive**. It rewards:

| Factor | Weight | Notes |
|---|---|---|
| Stone in own scoring area | **20,000** | Dominant objective |
| Exponential bonus (≥2 stones in goal) | **×30,000** | Exponential danger zone |
| Threat (stone close to goal, ≤3 rows away) | **3,000** | Proximity bomb |
| Advancement toward goal | **200** per row | Every step forward |
| River piece (highway value) | **80** | Rivers = attack lanes |
| River near goal (≤4 rows) | **150** | Lethal positioning |
| River vertical span (highway) | **80** per cell | Long vertical = fast delivery |
| Stone adjacent to a river | **60** | Can slide fast |
| Mobility | **5** (minimal) | Deprioritised in favour of offense |

---

## Game Rules Summary

- **Two players**: Circle 🔴 and Square 🔵
- **Board**: 13×12 grid
- **Win condition**: First to place **4 stones** (stone-side up) in the **opponent's scoring row** wins
- **Pieces** have two sides: **Stone** (solid) and **River** (horizontal or vertical)
- **Scoring areas**: Row 2 for Circle, Row 10 for Square (center 4 columns)

### Available Actions

| Action | Description |
|---|---|
| **move** | Move a piece to an adjacent empty cell. If adjacent to a river, it can flow far |
| **push** | Push an adjacent stone (yours or opponent's) to an empty cell beyond it |
| **flip** | Toggle a piece between Stone ↔ River. Specify orientation (`horizontal` or `vertical`) when creating a river |
| **rotate** | Rotate a river piece 90° (horizontal ↔ vertical) |

---

##  Setup

### Prerequisites

- Python 3.8+
- Install dependencies:

```bash
pip install -r requirements.txt
```

> `requirements.txt` installs `pygame>=2.0.0`, `numpy>=1.21.0`, and `scipy>=1.7.0`

---

## 🚀 Running the Game

All commands are run from the `client_server/` directory using `gameEngine.py`.

### Basic Syntax

```bash
python gameEngine.py --mode <MODE> --circle <STRATEGY> --square <STRATEGY> [OPTIONS]
```

### Arguments

| Argument | Choices | Default | Description |
|---|---|---|---|
| `--mode` | `hvh`, `hvai`, `aivai` | `hvai` | Game mode (see below) |
| `--circle` | `random`, `student`, `student_cpp` | `random` | Strategy for Circle player |
| `--square` | `random`, `student`, `student_cpp` | `random` | Strategy for Square player |
| `--time` | any float | `1.0` | Time per player in **minutes** |
| `--nogui` | *(flag)* | GUI on | Run in terminal (CLI) mode |
| `--load` | `<path>` | None | Load a saved board state from a JSON file |

### Game Modes

| Mode | Description |
|---|---|
| `hvh` | Human vs Human |
| `hvai` | Human vs AI |
| `aivai` | AI vs AI (watch the bots play) |

---

##  Example Commands

### Watch your AI bot play itself (GUI)
```bash
python gameEngine.py --mode aivai --circle student --square student
```

### Play against your AI bot (you are Circle, bot is Square)
```bash
python gameEngine.py --mode hvai --square student
```

### Play against the random bot (you are Square)
```bash
python gameEngine.py --mode hvai --circle random
```

### AI vs AI in terminal (no GUI), 3 minutes per player
```bash
python gameEngine.py --mode aivai --circle student --square student --nogui --time 3.0
```

### Human vs Human in terminal mode
```bash
python gameEngine.py --mode hvh --nogui
```

### Load a saved game and continue (GUI)
```bash
python gameEngine.py --mode hvai --square student --load saved_board.json
```

---

## GUI Controls (when using GUI mode)

| Key | Action |
|---|---|
| Click a piece | Select it |
| **M** | Move mode |
| **P** | Push mode |
| **F** | Flip mode (stone ↔ river) |
| **R** | Rotate mode (river only) |
| **ESC** | Cancel current selection |
| **S** | Save current board to file |

---

## ⌨️ CLI Move Format (when using `--nogui`)

Moves are entered as **JSON strings** at the prompt:

```bash
circle move JSON: {"action": "move", "from": [5, 8], "to": [5, 7]}
```

### Move Examples

```json
// Move a piece
{"action": "move", "from": [5, 8], "to": [5, 7]}

// Push a stone
{"action": "push", "from": [5, 8], "to": [5, 7], "pushed_to": [5, 6]}

// Flip a stone to a vertical river
{"action": "flip", "from": [5, 8], "orientation": "vertical"}

// Flip a stone to a horizontal river
{"action": "flip", "from": [5, 8], "orientation": "horizontal"}

// Flip a river back to a stone
{"action": "flip", "from": [5, 8]}

// Rotate a river piece
{"action": "rotate", "from": [5, 8]}

// Quit
q
```

**Coordinates**: `[x, y]` where `x` is the column (0–11) and `y` is the row (0–12). Row 0 is the top.

---

## 🧩 Extending or Replacing the AI

To replace the AI:
1. Edit `student_agent.py`
2. Modify the `StudentAgent` class (inherits from `BaseAgent`)
3. Implement the `choose(board, rows, cols, score_cols, current_player_time, opponent_time)` method
4. Return a move dictionary in the format shown above

### Test the agent standalone:
```bash
python student_agent.py
```
This runs `test_student_agent()` which checks that both Circle and Square can generate moves from the default starting board.

---

##  Scoring (at game end)

| Outcome | Formula |
|---|---|
| **Winner** | `100 - (n_lose + m_lose / 10)` |
| **Loser** | `n_lose + m_lose / 10` |
| **Draw** | `30 + margin / 4` each |

Where `n` = stones already in scoring area, `m` = stones that can reach scoring area in one move.

---


## 🗒️ Board ASCII Legend (CLI mode)

```
🔴  Circle stone        ⭕  Circle stone in scoring area
🔵  Square stone        ⬜  Square stone in scoring area
🔴↔  Circle horizontal river    🔴↕  Circle vertical river
🔵↔  Square horizontal river    🔵↕  Square vertical river
🔴🔵  Empty scoring area cells
 ·   Empty regular cell
```
