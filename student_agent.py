"""
Improved Student Agent Implementation for River and Stones Game

This enhanced version includes:
- Better evaluation function with multiple strategic factors including river connectivity bonuses and new bonuses for rivers near goals and stones on/near rivers
- Expanded opening book for strong starting moves with focus on creating vertical rivers for highways, now with more sequences for mid-opening
- Improved transposition tables with Zobrist hashing
- Move ordering optimizations with bonuses for long river flows, river connections (removed expensive delta for speed)
- Adaptive time management based on move count
- Fixed repetition issues
- Added quiescence search for deeper evaluation in volatile positions (pushes, scores), with depth limit to prevent infinite recursion
- Reduced max_depth and branching for faster performance
"""

import random
import copy
from typing import List, Dict, Any, Optional, Tuple
from abc import ABC, abstractmethod
import collections
from collections import deque
import time

WIN_COUNT = 4

# ==================== ZOBRIST HASHING ====================
# Initialize Zobrist hash tables for efficient transposition table keys
ZOBRIST_TABLE = {}

def init_zobrist_hashing(rows: int, cols: int):
    """Initialize Zobrist hash tables for board positions."""
    global ZOBRIST_TABLE
    random.seed(42)  # Deterministic for consistency
    
    ZOBRIST_TABLE = {
        'pieces': {},
        'player_to_move': random.randint(0, 2**63 - 1)
    }
    
    # Hash values for each piece type at each position
    for y in range(rows):
        for x in range(cols):
            pos = (x, y)
            ZOBRIST_TABLE['pieces'][pos] = {}
            
            # Different hash for each piece configuration
            piece_types = [
                ('circle', 'stone'),
                ('square', 'stone'), 
                ('circle', 'river', 'horizontal'),
                ('circle', 'river', 'vertical'),
                ('square', 'river', 'horizontal'),
                ('square', 'river', 'vertical'),
            ]
            
            for piece_type in piece_types:
                ZOBRIST_TABLE['pieces'][pos][piece_type] = random.randint(0, 2**63 - 1)

def zobrist_hash(board: List[List[Any]], current_player: str, rows: int, cols: int) -> int:
    """Calculate Zobrist hash for a board position."""
    if not ZOBRIST_TABLE:
        init_zobrist_hashing(rows, cols)
    
    hash_val = 0
    
    for y in range(rows):
        for x in range(cols):
            piece = board[y][x]
            if piece:
                if piece.side == 'stone':
                    key = (piece.owner, 'stone')
                else:  # river
                    key = (piece.owner, 'river', piece.orientation)
                
                if key in ZOBRIST_TABLE['pieces'][(x, y)]:
                    hash_val ^= ZOBRIST_TABLE['pieces'][(x, y)][key]
    
    # Include current player in hash
    if current_player == 'circle':
        hash_val ^= ZOBRIST_TABLE['player_to_move']
    
    return hash_val

# ==================== GAME UTILITIES ====================
# (Keeping existing utility functions)

def in_bounds(x: int, y: int, rows: int, cols: int) -> bool:
    """Check if coordinates are within board boundaries."""
    return 0 <= x < cols and 0 <= y < rows

def score_cols_for(cols: int) -> List[int]:
    """Get the column indices for scoring areas."""
    w = 4
    start = max(0, (cols - w) // 2)
    return list(range(start, start + w))

def top_score_row() -> int:
    """Get the row index for Circle's scoring area."""
    return 2

def bottom_score_row(rows: int) -> int:
    """Get the row index for Square's scoring area."""
    return rows - 3

def is_opponent_score_cell(x: int, y: int, player: str, rows: int, cols: int, score_cols: List[int]) -> bool:
    """Check if a cell is in the opponent's scoring area."""
    if player == "circle":
        return (y == bottom_score_row(rows)) and (x in score_cols)
    else:
        return (y == top_score_row()) and (x in score_cols)

def is_own_score_cell(x: int, y: int, player: str, rows: int, cols: int, score_cols: List[int]) -> bool:
    """Check if a cell is in the player's own scoring area."""
    if player == "circle":
        return (y == top_score_row()) and (x in score_cols)
    else:
        return (y == bottom_score_row(rows)) and (x in score_cols)

def get_opponent(player: str) -> str:
    """Get the opponent player identifier."""
    return "square" if player == "circle" else "circle"

# ==================== MOVE GENERATION ====================

def get_river_flow_destinations(board: List[List[Optional[Any]]],
                                rx: int, ry: int, sx: int, sy: int, player: str,
                                rows: int, cols: int, score_cols: List[int],
                                river_push: bool = False) -> List[Tuple[int, int]]:
    """
    Calculates all possible destinations for a piece flowing on a river.
    This logic is from the authoritative game engine.
    """
    destinations = []
    visited = set()
    queue = [(rx, ry)]
    while queue:
        x, y = queue.pop(0)
        if (x, y) in visited or not in_bounds(x, y, rows, cols): continue
        visited.add((x, y))
        cell = board[y][x]
        if river_push and x == rx and y == ry:
            cell = board[sy][sx]
        if cell is None:
            if not is_opponent_score_cell(x, y, player, rows, cols, score_cols):
                destinations.append((x, y))
            continue
        if cell.side != "river":
            continue
        dirs = [(1, 0), (-1, 0)] if cell.orientation == "horizontal" else [(0, 1), (0, -1)]
        for dx, dy in dirs:
            nx, ny = x + dx, y + dy
            while in_bounds(nx, ny, rows, cols):
                if is_opponent_score_cell(nx, ny, player, rows, cols, score_cols):
                    break
                next_cell = board[ny][nx]
                if next_cell is None:
                    destinations.append((nx, ny))
                    nx += dx
                    ny += dy
                    continue
                if nx == sx and ny == sy:
                    nx += dx
                    ny += dy
                    continue
                if next_cell.side == "river":
                    queue.append((nx, ny))
                    break
                break
    out = []
    seen = set()
    for d in destinations:
        if d not in seen:
            seen.add(d)
            out.append(d)
    return out

def generate_all_moves(board: List[List[Optional[Any]]],
                       player: str, rows: int, cols: int, score_cols: List[int]) -> List[Dict[str, Any]]:
    """
    A complete and correct move generator based on the official gameEngine logic.
    """
    moves = []
    for y_from in range(rows):
        for x_from in range(cols):
            p = board[y_from][x_from]
            if not p or p.owner != player: continue

            # --- Generate Moves, Pushes, and River Flows ---
            if p.side == "stone":
                # Stone-based actions
                for dx, dy in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
                    nx, ny = x_from + dx, y_from + dy
                    if not in_bounds(nx, ny, rows, cols): continue
                    if is_opponent_score_cell(nx, ny, player, rows, cols, score_cols): continue
                    
                    target = board[ny][nx]
                    if target is None:
                        moves.append({"action": "move", "from": [x_from, y_from], "to": [nx, ny]})
                    elif target.side == "river":
                        flow = get_river_flow_destinations(board, nx, ny, x_from, y_from, player, rows, cols, score_cols)
                        for d in flow:
                            moves.append({"action": "move", "from": [x_from, y_from], "to": list(d)})
                    else: # Target is a stone
                        px, py = nx + dx, ny + dy
                        if in_bounds(px, py, rows, cols) and board[py][px] is None and not is_opponent_score_cell(px, py, target.owner, rows, cols, score_cols):
                            moves.append({"action": "push", "from": [x_from, y_from], "to": [nx, ny], "pushed_to": [px, py]})
            
            # --- Generate Flips and Rotates ---
            if p.side == "stone":
                for ori in ("horizontal", "vertical"):
                    moves.append({"action": "flip", "from": [x_from, y_from], "orientation": ori})
            else: # River piece
                moves.append({"action": "flip", "from": [x_from, y_from]})
                moves.append({"action": "rotate", "from": [x_from, y_from]})

    return moves

def simulate_move(board: List[List[Any]], move: Dict[str, Any], player: str, rows: int, cols: int, score_cols: List[int]) -> Tuple[bool, Any]:
    """
    Simulate a move on a copy of the board.
    """
    try:
        from gameEngine import validate_and_apply_move
        board_copy = copy.deepcopy(board)
        success, message = validate_and_apply_move(board_copy, move, player, rows, cols, score_cols)
        return success, board_copy if success else message
    except ImportError:
        return True, copy.deepcopy(board)

# ==================== RIVER CONNECTIVITY ====================

def get_river_components(board: List[List[Any]], rows: int, cols: int) -> List[List[Tuple[int, int]]]:
    """
    Find connected components of rivers (regardless of owner, since both players can use them).
    Rivers are connected if adjacent in their flow directions.
    """
    visited = [[False for _ in range(cols)] for _ in range(rows)]
    components = []

    for y in range(rows):
        for x in range(cols):
            if board[y][x] and board[y][x].side == 'river' and not visited[y][x]:
                component = []
                queue = deque([(x, y)])
                visited[y][x] = True

                while queue:
                    cx, cy = queue.popleft()
                    component.append((cx, cy))
                    orientation = board[cy][cx].orientation
                    dirs = [(1, 0), (-1, 0)] if orientation == 'horizontal' else [(0, 1), (0, -1)]

                    for dx, dy in dirs:
                        nx, ny = cx + dx, cy + dy
                        if in_bounds(nx, ny, rows, cols) and board[ny][nx] and board[ny][nx].side == 'river' and not visited[ny][nx]:
                            visited[ny][nx] = True
                            queue.append((nx, ny))

                components.append(component)

    return components

# ==================== ENHANCED EVALUATION ====================

def enhanced_evaluate_board(board: List[List[Any]], player: str, rows: int, cols: int, score_cols: List[int]) -> float:
    """
    AGGRESSIVE evaluation: prioritises scoring stones, river highways, and forward pressure.
    Defensive factors (mobility, piece count) are almost entirely ignored.
    """
    opponent = get_opponent(player)

    # ---- Heavily offensive weight constants ----
    STONE_IN_GOAL      = 20000.0   # 2× original — dominate the objective
    STONE_THREAT       = 3000.0    # 3× — reward proximity to goal strongly
    ADVANCEMENT        = 200.0     # 2× — every step forward matters
    RIVER_VALUE        = 80.0      # 2× — rivers are attack highways
    RIVER_NEAR_GOAL    = 150.0     # 3× — a river close to goal is lethal
    RIVER_SPAN_BONUS   = 80.0      # 2× — long vertical highways
    STONE_NEAR_RIVER   = 60.0      # 2× — stones on a river = threatening
    CENTER_CONTROL     = 30.0      # unchanged
    RIVER_COMPONENT_BONUS = 30.0   # unchanged
    MOBILITY           = 5.0       # 4× reduced — we don't care about passive mobility
    CONTROL            = 10.0      # 5× reduced — ignore piece-count advantage

    score = 0.0

    my_target_goal_row = bottom_score_row(rows) if player == "square" else top_score_row()
    opponent_target_goal_row = top_score_row() if player == "square" else bottom_score_row(rows)
    goal_center_x = sum(score_cols) / len(score_cols)

    my_stones_in_goal = 0
    opponent_stones_in_goal = 0
    my_mobility = 0
    opponent_mobility = 0

    river_positions = [
        (x, y) for y in range(rows) for x in range(cols)
        if board[y][x] and board[y][x].side == 'river'
    ]

    for y in range(rows):
        for x in range(cols):
            piece = board[y][x]
            if not piece:
                continue

            if piece.owner == player:
                if piece.side == "stone":
                    if is_own_score_cell(x, y, player, rows, cols, score_cols):
                        my_stones_in_goal += 1
                        score += STONE_IN_GOAL
                    else:
                        distance_to_goal = abs(y - my_target_goal_row)
                        score += (rows - distance_to_goal) * ADVANCEMENT
                        # Prefer stones aligned with score columns
                        center_dist = abs(x - goal_center_x)
                        score -= center_dist * 5  # softer penalty than before
                        # Strong threat bonus when very close to goal
                        if distance_to_goal <= 3:
                            score += STONE_THREAT / (distance_to_goal + 0.5)
                        # Bonus for being next to a river (can slide fast)
                        adjacent_to_river = any(
                            in_bounds(x+dx, y+dy, rows, cols) and (x+dx, y+dy) in river_positions
                            for dx, dy in [(1,0),(-1,0),(0,1),(0,-1)]
                        )
                        if adjacent_to_river:
                            score += STONE_NEAR_RIVER

                elif piece.side == "river":
                    score += RIVER_VALUE
                    score += CENTER_CONTROL / (abs(x - cols//2) + 1)
                    goal_dist = abs(y - my_target_goal_row)
                    if goal_dist <= 4:
                        score += RIVER_NEAR_GOAL / (goal_dist + 0.5)

                piece_moves = len([
                    m for m in generate_all_moves(board, player, rows, cols, score_cols)
                    if m.get('from') == [x, y]
                ])
                my_mobility += piece_moves

            else:  # Opponent piece
                if piece.side == "stone":
                    if is_own_score_cell(x, y, opponent, rows, cols, score_cols):
                        opponent_stones_in_goal += 1
                        score -= STONE_IN_GOAL
                    else:
                        distance_to_opponent_goal = abs(y - opponent_target_goal_row)
                        score -= (rows - distance_to_opponent_goal) * ADVANCEMENT * 0.4  # reduced — attack not defend
                        if distance_to_opponent_goal <= 2:
                            score -= STONE_THREAT * 0.3 / (distance_to_opponent_goal + 0.5)
                        # Small penalty if opponent stone is near a river
                        adjacent_to_river = any(
                            in_bounds(x+dx, y+dy, rows, cols) and (x+dx, y+dy) in river_positions
                            for dx, dy in [(1,0),(-1,0),(0,1),(0,-1)]
                        )
                        if adjacent_to_river:
                            score -= STONE_NEAR_RIVER * 0.2

                elif piece.side == "river":
                    score -= RIVER_VALUE * 0.1  # barely penalise opponent rivers

                piece_moves = len([
                    m for m in generate_all_moves(board, opponent, rows, cols, score_cols)
                    if m.get('from') == [x, y]
                ])
                opponent_mobility += piece_moves

    # Win / loss hard stops
    if my_stones_in_goal >= WIN_COUNT:
        return float('inf')
    if opponent_stones_in_goal >= WIN_COUNT:
        return float('-inf')

    # Exponential bonus for stacking scoring pieces (2 or more stones in goal = danger zone)
    if my_stones_in_goal >= 2:
        score += my_stones_in_goal * my_stones_in_goal * 30000.0
    if opponent_stones_in_goal >= 2:
        score -= opponent_stones_in_goal * opponent_stones_in_goal * 30000.0

    # Minimal mobility / control influence
    score += my_mobility * MOBILITY
    score -= opponent_mobility * MOBILITY * 0.2

    my_pieces = sum(1 for y in range(rows) for x in range(cols) if board[y][x] and board[y][x].owner == player)
    opponent_pieces = sum(1 for y in range(rows) for x in range(cols) if board[y][x] and board[y][x].owner == opponent)
    score += (my_pieces - opponent_pieces) * CONTROL

    # River connectivity / highway bonuses
    components = get_river_components(board, rows, cols)
    for comp in components:
        size = len(comp)
        if size > 1:
            owners = [board[cy][cx].owner for cx, cy in comp]
            my_count = owners.count(player)
            opp_count = size - my_count
            score += size * RIVER_COMPONENT_BONUS * (my_count - 0.5 * opp_count) / size

            min_y = min(cy for cx, cy in comp)
            max_y = max(cy for cx, cy in comp)
            span_y = max_y - min_y + 1
            min_x = min(cx for cx, cy in comp)
            max_x = max(cx for cx, cy in comp)
            span_x = max_x - min_x + 1
            if span_y > span_x:
                score += span_y * RIVER_SPAN_BONUS          # vertical highway = fast delivery
            else:
                score += span_x * RIVER_SPAN_BONUS * 0.5

    return score

# ==================== OPENING BOOK ====================

def get_opening_moves(player: str, rows: int, cols: int, score_cols: List[int]) -> List[Dict[str, Any]]:
    """
    AGGRESSIVE opening: immediately rush the 2 central columns forward and flip to
    vertical rivers to create a highway straight to the opponent's scoring row.
    Priority order:
      1) Advance frontmost stones 2 rows toward goal (rows closest to own side)
      2) Flip frontmost advanced stones to vertical river (highway creation)
      3) Advance second wave
      4) Central horizontal flips only as last resort
    """
    opening_moves = []
    center = cols // 2
    # Focus on 4 centre scoring columns first, then expand outward
    priority_offsets = [0, -1, 1, -2, 2, -3, 3]

    if player == "circle":
        # circle starts near bottom (rows-5, rows-4), scores at TOP (row 2)
        # Frontmost row from circle's side = rows-5 (further from bottom edge)
        front_rows = [rows - 5, rows - 4]  # circle's starting rows
        # Step 1: advance frontmost pieces upward (toward row 2)
        for r in front_rows:
            for offset in priority_offsets:
                x = center + offset
                if 0 <= x < cols:
                    target_y = r - 1  # move one step toward top
                    if target_y >= 0:
                        opening_moves.append({"action": "move", "from": [x, r], "to": [x, target_y]})
        # Step 2: flip those frontmost pieces to vertical rivers (highway)
        for r in front_rows:
            for offset in priority_offsets:
                x = center + offset
                if 0 <= x < cols:
                    opening_moves.append({"action": "flip", "from": [x, r], "orientation": "vertical"})
        # Step 3: advance second wave
        for r in front_rows:
            for offset in priority_offsets:
                x = center + offset
                if 0 <= x < cols:
                    target_y = r - 2
                    if target_y >= 0:
                        opening_moves.append({"action": "move", "from": [x, r], "to": [x, target_y]})

    else:  # square
        # square starts near top (rows 3, 4), scores at BOTTOM (rows-3)
        front_rows = [3, 4]  # square's starting rows
        for r in front_rows:
            for offset in priority_offsets:
                x = center + offset
                if 0 <= x < cols:
                    target_y = r + 1
                    if target_y < rows:
                        opening_moves.append({"action": "move", "from": [x, r], "to": [x, target_y]})
        for r in front_rows:
            for offset in priority_offsets:
                x = center + offset
                if 0 <= x < cols:
                    opening_moves.append({"action": "flip", "from": [x, r], "orientation": "vertical"})
        for r in front_rows:
            for offset in priority_offsets:
                x = center + offset
                if 0 <= x < cols:
                    target_y = r + 2
                    if target_y < rows:
                        opening_moves.append({"action": "move", "from": [x, r], "to": [x, target_y]})

    return opening_moves

# ==================== BASE AGENT CLASS ====================

class BaseAgent(ABC):
    """
    Abstract base class for all agents.
    """
    
    def __init__(self, player: str):
        """Initialize agent with player identifier."""
        self.player = player
        self.opponent = get_opponent(player)
    
    @abstractmethod
    def choose(self, board: List[List[Any]], rows: int, cols: int, score_cols: List[int], current_player_time: float, opponent_time: float) -> Optional[Dict[str, Any]]:
        """
        Choose the best move for the current board state.
        """
        pass

# ==================== IMPROVED STUDENT AGENT ====================

class StudentAgent(BaseAgent):
    def __init__(self, player: str):
        super().__init__(player)
        self.transposition_table = {}
        self.max_depth = 4  # Reduced for speed
        self.move_history = collections.deque(maxlen=10)
        self.position_history = collections.deque(maxlen=6)
        self.move_count = 0
        self.time_limit = 0.9
        
        # Opening book
        self.opening_moves = []
        self.in_opening = True
        
    def _calculate_move_priority(self, move: Dict[str, Any], board: List[List[Any]],
                               player: str, rows: int, cols: int, score_cols: List[int]) -> float:
        """
        AGGRESSIVE move ordering:
          - Moves landing in own scoring area are evaluated first (highest priority).
          - Pushes that displace opponent stones from their goal get huge bonus.
          - Long river flows are prioritised (fast delivery).
          - Forward advancement is strongly rewarded.
          - Flip-to-vertical-river connecting to existing rivers is rewarded.
        """
        priority = 0.0
        action = move.get('action', '')
        my_goal_row = top_score_row() if player == "circle" else bottom_score_row(rows)
        opponent = get_opponent(player)

        # ---- Highest priority: move landing directly in own scoring area ----
        if 'to' in move and is_own_score_cell(move['to'][0], move['to'][1], player, rows, cols, score_cols):
            priority += 50000

        # ---- Push bonus ----
        if action == 'push':
            priority += 5000
            # Extra bonus: push displaces an opponent stone that is IN their scoring area
            if 'to' in move:
                tx, ty = move['to'][0], move['to'][1]
                target = board[ty][tx] if in_bounds(tx, ty, rows, cols) else None
                if target and target.owner == opponent and is_own_score_cell(tx, ty, opponent, rows, cols, score_cols):
                    priority += 8000  # remove opponent stone from their goal
            # Bonus if the pushed_to lands in our own score area
            if 'pushed_to' in move:
                px, py = move['pushed_to'][0], move['pushed_to'][1]
                if is_own_score_cell(px, py, player, rows, cols, score_cols):
                    priority += 5000

        # ---- Move forward bonus ----
        if action == 'move' and 'from' in move and 'to' in move:
            from_x, from_y = move['from']
            to_x, to_y = move['to']
            # Long river flows (Manhattan distance > 1) = fast delivery
            dist = abs(to_x - from_x) + abs(to_y - from_y)
            if dist > 1:
                priority += 800 * dist
            from_distance = abs(from_y - my_goal_row)
            to_distance = abs(to_y - my_goal_row)
            if to_distance < from_distance:
                priority += 1500 + (from_distance - to_distance) * 200
            elif to_distance == from_distance:
                priority += 100
            else:
                priority -= 300  # penalise moving away from goal

        # ---- Flip / Rotate ----
        if action in ['flip', 'rotate'] and 'from' in move:
            from_x, from_y = move['from']
            if action == 'flip' and 'orientation' in move:
                ori = move['orientation']
                priority += 300 if ori == 'vertical' else 150  # vertical = highway
                # Bonus for connecting to an existing river
                dirs = [(1, 0), (-1, 0)] if ori == 'horizontal' else [(0, 1), (0, -1)]
                for dx, dy in dirs:
                    nx, ny = from_x + dx, from_y + dy
                    if (in_bounds(nx, ny, rows, cols) and board[ny][nx] and
                            board[ny][nx].side == 'river' and board[ny][nx].orientation == ori):
                        priority += 400  # river chain extension
            elif action == 'flip':   # river → stone
                priority += 50
            elif action == 'rotate':
                piece = board[from_y][from_x]
                if piece and piece.side == 'river':
                    new_ori = 'vertical' if piece.orientation == 'horizontal' else 'horizontal'
                    priority += 250 if new_ori == 'vertical' else 100
                    dirs = [(1, 0), (-1, 0)] if new_ori == 'horizontal' else [(0, 1), (0, -1)]
                    for dx, dy in dirs:
                        nx, ny = from_x + dx, from_y + dy
                        if (in_bounds(nx, ny, rows, cols) and board[ny][nx] and
                                board[ny][nx].side == 'river' and board[ny][nx].orientation == new_ori):
                            priority += 400

        # ---- Centre column preference ----
        if 'from' in move:
            from_x = move['from'][0]
            priority += 60 / (abs(from_x - cols // 2) + 1)

        return priority
    
    def _detect_repetition(self, board_hash: int) -> bool:
        return self.position_history.count(board_hash) >= 2
    
    def _get_best_opening_move(self, board: List[List[Any]], rows: int, cols: int, 
                              score_cols: List[int]) -> Optional[Dict[str, Any]]:
        if not self.in_opening or self.move_count > 7:
            self.in_opening = False
            return None
            
        if not self.opening_moves:
            self.opening_moves = get_opening_moves(self.player, rows, cols, score_cols)
        
        valid_moves = generate_all_moves(board, self.player, rows, cols, score_cols)
        
        for opening_move in self.opening_moves:
            for valid_move in valid_moves:
                if (opening_move.get('action') == valid_move.get('action') and
                    opening_move.get('from') == valid_move.get('from') and
                    opening_move.get('to', []) == valid_move.get('to', []) and
                    opening_move.get('orientation') == valid_move.get('orientation')):
                    return opening_move
        
        self.in_opening = False
        return None

    def choose(self, board: List[List[Any]], rows: int, cols: int, score_cols: List[int], 
              current_player_time: float, opponent_time: float) -> Optional[Dict[str, Any]]:
        """
        Choose the best move using improved minimax with various optimizations.
        NEW: Adaptive time limit based on move count (more time early).
        """
        start_time = time.time()
        self.move_count += 1
        self.time_limit = 1.2 if self.move_count < 10 else 0.8  # Adaptive
        
        if not ZOBRIST_TABLE:
            init_zobrist_hashing(rows, cols)
        
        board_hash = zobrist_hash(board, self.player, rows, cols)
        self.position_history.append(board_hash)
        
        opening_move = self._get_best_opening_move(board, rows, cols, score_cols)
        if opening_move:
            return opening_move
        
        moves = generate_all_moves(board, self.player, rows, cols, score_cols)
        if not moves:
            return None
        
        non_repetitive_moves = []
        for move in moves:
            success, next_board = simulate_move(board, move, self.player, rows, cols, score_cols)
            if success:
                next_hash = zobrist_hash(next_board, get_opponent(self.player), rows, cols)
                if not self._detect_repetition(next_hash):
                    non_repetitive_moves.append(move)
        
        if non_repetitive_moves:
            moves = non_repetitive_moves
        
        moves.sort(key=lambda m: self._calculate_move_priority(m, board, self.player, rows, cols, score_cols), 
                  reverse=True)
        
        best_move = moves[0]
        best_score = float('-inf')

        # Separate scoring moves — always evaluated without branching cap
        scoring_moves = [
            m for m in moves
            if 'to' in m and is_own_score_cell(m['to'][0], m['to'][1], self.player, rows, cols, score_cols)
        ]
        non_scoring_moves = [m for m in moves if m not in scoring_moves]

        for depth in range(1, min(self.max_depth + 1, 5)):
            if time.time() - start_time > self.time_limit:
                break

            current_best = None
            alpha, beta = float('-inf'), float('inf')

            # Always evaluate ALL scoring moves first (no cap)
            candidate_moves = scoring_moves + non_scoring_moves[:min(10, len(non_scoring_moves))]

            for move in candidate_moves:
                if time.time() - start_time > self.time_limit:
                    break

                success, next_board = simulate_move(board, move, self.player, rows, cols, score_cols)
                if not success:
                    continue

                score = self._minimax(next_board, depth - 1, alpha, beta, False,
                                      rows, cols, score_cols, start_time)

                if score > best_score:
                    best_score = score
                    best_move = move
                    current_best = move

                alpha = max(alpha, score)
                if beta <= alpha:
                    break

            if current_best:
                best_move = current_best
        
        return best_move

    def _minimax(self, board: List[List[Any]], depth: int, alpha: float, beta: float, 
                maximizing_player: bool, rows: int, cols: int, score_cols: List[int],
                start_time: float) -> float:
        """
        Minimax with alpha-beta pruning and transposition table.
        NEW: Quiescence search if depth=0 but position is volatile (recent push or near score).
        """
        if time.time() - start_time > self.time_limit:
            return enhanced_evaluate_board(board, self.player, rows, cols, score_cols)
        
        board_hash = zobrist_hash(board, self.player if maximizing_player else self.opponent, rows, cols)
        tt_key = (board_hash, depth, maximizing_player)
        
        if tt_key in self.transposition_table:
            return self.transposition_table[tt_key]
        
        if depth == 0:
            # Quiescence: If volatile, search deeper for pushes/scores
            if self._is_volatile(board, rows, cols, score_cols):
                return self._quiescence(board, alpha, beta, maximizing_player, rows, cols, score_cols, start_time, quiescence_depth=0)
            else:
                eval_score = enhanced_evaluate_board(board, self.player, rows, cols, score_cols)
                self.transposition_table[tt_key] = eval_score
                return eval_score
        
        current_player = self.player if maximizing_player else self.opponent
        moves = generate_all_moves(board, current_player, rows, cols, score_cols)
        
        if not moves:
            eval_score = enhanced_evaluate_board(board, self.player, rows, cols, score_cols)
            self.transposition_table[tt_key] = eval_score
            return eval_score
        
        moves.sort(key=lambda m: self._calculate_move_priority(m, board, current_player, rows, cols, score_cols), 
                  reverse=True)
        
        if maximizing_player:
            max_eval = float('-inf')
            for move in moves[:10]:  # Reduced
                success, next_board = simulate_move(board, move, current_player, rows, cols, score_cols)
                if not success:
                    continue
                    
                eval_score = self._minimax(next_board, depth - 1, alpha, beta, False, 
                                         rows, cols, score_cols, start_time)
                max_eval = max(max_eval, eval_score)
                alpha = max(alpha, eval_score)
                
                if beta <= alpha or time.time() - start_time > self.time_limit:
                    break
            
            self.transposition_table[tt_key] = max_eval
            return max_eval
        else:
            min_eval = float('inf')
            for move in moves[:10]:  # Reduced
                success, next_board = simulate_move(board, move, current_player, rows, cols, score_cols)
                if not success:
                    continue
                    
                eval_score = self._minimax(next_board, depth - 1, alpha, beta, True, 
                                         rows, cols, score_cols, start_time)
                min_eval = min(min_eval, eval_score)
                beta = min(beta, eval_score)
                
                if beta <= alpha or time.time() - start_time > self.time_limit:
                    break
            
            self.transposition_table[tt_key] = min_eval
            return min_eval
    
    def _is_volatile(self, board: List[List[Any]], rows: int, cols: int, score_cols: List[int]) -> bool:
        """
        Check if position is volatile: near scores or pushes possible.
        """
        moves = generate_all_moves(board, self.player, rows, cols, score_cols)
        has_push = any(m['action'] == 'push' for m in moves)
        near_goal = any(abs(y - (top_score_row() if self.player == 'circle' else bottom_score_row(rows))) <= 2
                        for y in range(rows) for x in range(cols) if board[y][x] and board[y][x].owner == self.player and board[y][x].side == 'stone')
        return has_push or near_goal
    
    def _quiescence(self, board: List[List[Any]], alpha: float, beta: float,
                    maximizing_player: bool, rows: int, cols: int, score_cols: List[int],
                    start_time: float, quiescence_depth: int = 0, max_quiescence_depth: int = 4) -> float:
        """
        Quiescence search: Continue searching captures/pushes until quiet.
        FIXED: Added quiescence_depth to prevent infinite recursion.
        """
        if quiescence_depth > max_quiescence_depth:
            return enhanced_evaluate_board(board, self.player, rows, cols, score_cols)
        
        stand_pat = enhanced_evaluate_board(board, self.player, rows, cols, score_cols)
        if maximizing_player:
            if stand_pat >= beta:
                return beta
            alpha = max(alpha, stand_pat)
        else:
            if stand_pat <= alpha:
                return alpha
            beta = min(beta, stand_pat)
        
        current_player = self.player if maximizing_player else self.opponent
        moves = generate_all_moves(board, current_player, rows, cols, score_cols)
        # Volatile moves: pushes, long river flows, direct scoring moves, near-goal moves
        volatile_moves = [
            m for m in moves
            if m['action'] == 'push'
            or (
                m['action'] == 'move' and 'to' in m
                and (
                    abs(m['to'][0] - m['from'][0]) + abs(m['to'][1] - m['from'][1]) > 1
                    or is_own_score_cell(m['to'][0], m['to'][1], current_player, rows, cols, score_cols)
                )
            )
        ]

        if not volatile_moves:
            return stand_pat
        
        volatile_moves.sort(key=lambda m: self._calculate_move_priority(m, board, current_player, rows, cols, score_cols), reverse=True)
        volatile_moves = volatile_moves[:5]  # Limit for speed
        
        if maximizing_player:
            for move in volatile_moves:
                if time.time() - start_time > self.time_limit:
                    break
                success, next_board = simulate_move(board, move, current_player, rows, cols, score_cols)
                if not success:
                    continue
                score = self._quiescence(next_board, alpha, beta, False, rows, cols, score_cols, start_time, quiescence_depth + 1)
                alpha = max(alpha, score)
                if alpha >= beta:
                    return beta
            return alpha
        else:
            for move in volatile_moves:
                if time.time() - start_time > self.time_limit:
                    break
                success, next_board = simulate_move(board, move, current_player, rows, cols, score_cols)
                if not success:
                    continue
                score = self._quiescence(next_board, alpha, beta, True, rows, cols, score_cols, start_time, quiescence_depth + 1)
                beta = min(beta, score)
                if beta <= alpha:
                    return alpha
            return beta

# ==================== TESTING ====================

def test_student_agent():
    """Test the enhanced student agent."""
    print("Testing Enhanced StudentAgent...")
    
    try:
        from gameEngine import default_start_board, DEFAULT_ROWS, DEFAULT_COLS
        
        rows, cols = DEFAULT_ROWS, DEFAULT_COLS
        score_cols = score_cols_for(cols)
        board = default_start_board(rows, cols)
        
        # Test both players
        for player in ["circle", "square"]:
            agent = StudentAgent(player)
            move = agent.choose(board, rows, cols, score_cols, 1.0, 1.0)
            
            if move:
                print(f"✓ {player} agent generated move: {move}")
            else:
                print(f"✗ {player} agent returned no move")
    
    except ImportError:
        # Test without game engine
        for player in ["circle", "square"]:
            agent = StudentAgent(player)
            print(f"✓ {player} StudentAgent created successfully")

if __name__ == "__main__":
    test_student_agent()