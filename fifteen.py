import pyautogui
import cv2
import numpy as np
import os
import time
import tracemalloc
import psutil
from itertools import combinations
pyautogui.FAILSAFE = True

# ================== SETTINGS ==================
start_x = 527
start_y = 303
cell_size = 32
rows = 15
cols = 15
shared_border = 1
step = cell_size - shared_border
start_x = start_x - step
start_y = start_y - step
capture_rows = rows + 1
capture_cols = cols + 1
moves = [] 
certainty = [[False]*cols for _ in range(rows)]

fleet_limits = {
    1: 5,
    2: 4,
    3: 3,
    4: 2,
    5: 1
}

template_dir = "input/template/cells"
capture_dir = "grid_captures"
threshold = 0.85

RUN_PUZZLES = 1   # how many puzzles to solve
startover_template_path = "input/template/ui/new.png"
startover_threshold = 0.9
# ==============================================

def load_templates(template_dir):
    templates = {}
    for file in os.listdir(template_dir):
        if file.endswith(".png"):
            name = file.replace(".png", "")
            path = os.path.join(template_dir, file)
            templates[name] = cv2.imread(path, cv2.IMREAD_COLOR)
    return templates

def match_cell(cell_img, templates):
    best_match = "unknown"
    best_score = 0

    for name, tmpl in templates.items():
        res = cv2.matchTemplate(cell_img, tmpl, cv2.TM_CCOEFF_NORMED)
        _, score, _, _ = cv2.minMaxLoc(res)
        if score > best_score:
            best_score = score
            best_match = name

    if best_score < threshold:
        return "unknown"
    return best_match

def click_start_over():
    print("Looking for Start Over button...")

    screenshot = pyautogui.screenshot()
    screen_img = cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)

    res = cv2.matchTemplate(screen_img, startover_template, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(res)

    if max_val < startover_threshold:
        print("Start Over button not found.")
        return False

    h, w = startover_template.shape[:2]
    center_x = max_loc[0] + w // 2
    center_y = max_loc[1] + h // 2

    pyautogui.moveTo(center_x, center_y, duration=0.2)
    pyautogui.click()
    print("Clicked Start Over.")

    time.sleep(3.0)  # wait for new puzzle to load
    return True

def rebuild_puzzle_from_screen():
    global board, grid, row_limits, col_limits, certainty, moves

    print("Rebuilding puzzle state from screen...")

    raw = capture_board()
    board = raw

    col_limits = []
    row_limits = []
    new_grid = []

    for r, row in enumerate(board):
        if r == 0:
            for cell in row[1:]:
                col_limits.append(int(cell.replace('r','')))
        else:
            row_limits.append(int(row[0].replace('c','')))
            new_grid.append(row[1:])

    grid = [[normalize(c) for c in row] for row in new_grid]

    rows_local = len(grid)
    cols_local = len(grid[0])

    certainty = [[False]*cols_local for _ in range(rows_local)]
    moves.clear()

    print("Puzzle state rebuilt.")
    print_grid()


# Load templates once
templates = load_templates(template_dir)
startover_template = cv2.imread(startover_template_path, cv2.IMREAD_COLOR)

# Create capture directory
os.makedirs(capture_dir, exist_ok=True)

# Store board
board = []

print("Capturing and reconstructing board...")

for row in range(capture_rows):
    row_data = []
    for col in range(capture_cols):
    
        x = start_x + col * step
        y = start_y + row * step

        # Extra outward offset for outer row/column
        if row == 0:
            y -= 3
        if col == 0:
            x -= 3

        # Capture screen cell
        screenshot = pyautogui.screenshot(region=(x, y, cell_size, cell_size))
        cell_img = cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)

        # Save captured cell image
        filename = f"cell_r{row+1}_c{col+1}.png"
        save_path = os.path.join(capture_dir, filename)
        cv2.imwrite(save_path, cell_img)

        # Match template
        tile_name = match_cell(cell_img, templates)
        row_data.append(tile_name)

        print(f"Cell ({row+1},{col+1}) -> {tile_name}")

    board.append(row_data)

print("\n=== RECONSTRUCTED BOARD ===")
for r in board:
    print(r)

# ================== PARSE BOARD ==================

col_limits = []
row_limits = []
grid = []

for r, row in enumerate(board):
    if r == 0:
        for cell in row[1:]:
            col_limits.append(int(cell.replace('r','')))
    else:
        row_limits.append(int(row[0].replace('c','')))
        grid.append(row[1:])

rows = len(grid)
cols = len(grid[0])

def normalize(cell):
    mapping = {
        "water": ".",
        "blank": " ",
        "unknown": " ",

        "sub": "S",

        "head_up": "^",
        "head_down": "v",
        "head_left": "<",
        "head_right": ">",

        "body": "B"
    }
    return mapping.get(cell, " ")

def is_ship(cell):
    return cell in ("S", "^", "v", "<", ">", "B")

def ship_can_grow(ship):
    ship = sorted(ship)

    # Determine orientation
    rows_same = all(r == ship[0][0] for r,c in ship)
    cols_same = all(c == ship[0][1] for r,c in ship)

    if rows_same:  # horizontal
        r = ship[0][0]
        left_end  = min(c for r,c in ship)
        right_end = max(c for r,c in ship)

        if left_end-1 >= 0 and grid[r][left_end-1] == " ":
            return True
        if right_end+1 < cols and grid[r][right_end+1] == " ":
            return True

    elif cols_same:  # vertical
        c = ship[0][1]
        top_end    = min(r for r,c in ship)
        bottom_end = max(r for r,c in ship)

        if top_end-1 >= 0 and grid[top_end-1][c] == " ":
            return True
        if bottom_end+1 < rows and grid[bottom_end+1][c] == " ":
            return True

    return False

def get_ship_cells(r, c, visited_local):
    stack = [(r,c)]
    cells = []
    visited_local.add((r,c))

    while stack:
        cr,cc = stack.pop()
        cells.append((cr,cc))

        for dr,dc in [(-1,0),(1,0),(0,-1),(0,1)]:
            nr,nc = cr+dr, cc+dc
            if 0<=nr<rows and 0<=nc<cols:
                if (nr,nc) not in visited_local and is_ship(grid[nr][nc]):
                    visited_local.add((nr,nc))
                    stack.append((nr,nc))
    return cells

def count_finished_ships():
    visited_local = set()
    counts = {}

    for r in range(rows):
        for c in range(cols):
            if is_ship(grid[r][c]) and (r,c) not in visited_local:
                ship = get_ship_cells(r,c,visited_local)
                size = len(ship)

                # assume finished if no blank at ends
                finished = True
                for sr,sc in ship:
                    for dr,dc in [(-1,0),(1,0),(0,-1),(0,1)]:
                        nr,nc = sr+dr, sc+dc
                        if 0<=nr<rows and 0<=nc<cols:
                            if grid[nr][nc] == " ":
                                finished = False
                if finished:
                    counts[size] = counts.get(size,0)+1
    return counts

def count_existing_ships_by_size():
    visited_local = set()
    counts = {}

    for r in range(rows):
        for c in range(cols):
            if (r,c) in visited_local or not is_ship(grid[r][c]):
                continue

            ship = get_ship_cells(r, c, visited_local)

            # Only count FINISHED ships
            if ship_can_grow(ship):
                continue

            size = len(ship)
            counts[size] = counts.get(size, 0) + 1

    return counts

def force_ship_growth(ship):
    changed = False
    ship = sorted(ship)

    rows_same = all(r == ship[0][0] for r,c in ship)
    cols_same = all(c == ship[0][1] for r,c in ship)

    if rows_same:  # horizontal
        r = ship[0][0]
        left_end  = min(c for r,c in ship)
        right_end = max(c for r,c in ship)

        left_open  = left_end-1 >= 0 and grid[r][left_end-1] == " "
        right_open = right_end+1 < cols and grid[r][right_end+1] == " "

        # Only one direction possible
        if left_open and not right_open:
            changed |= set_cell(r, left_end-1, "B")
        elif right_open and not left_open:
            changed |= set_cell(r, right_end+1, "B")

    elif cols_same:  # vertical
        c = ship[0][1]
        top_end    = min(r for r,c in ship)
        bottom_end = max(r for r,c in ship)

        top_open    = top_end-1 >= 0 and grid[top_end-1][c] == " "
        bottom_open = bottom_end+1 < rows and grid[bottom_end+1][c] == " "

        # Only one direction possible
        if top_open and not bottom_open:
            changed |= set_cell(top_end-1, c, "B")
        elif bottom_open and not top_open:
            changed |= set_cell(bottom_end+1, c, "B")

    return changed

def infer_completed_ships_by_length():
    changed = False
    visited_local = set()
    existing_counts = count_existing_ships_by_size()
    print(existing_counts)

    for r in range(rows):
        for c in range(cols):
            if (r,c) in visited_local or not is_ship(grid[r][c]):
                continue

            ship = get_ship_cells(r,c,visited_local)
            for cell in ship:
                visited_local.add(cell)

            size = len(ship)

            if size == 1:
                # Only real submarines should be surrounded
                r0,c0 = ship[0]
                if grid[r0][c0] == "S":   # confirmed submarine
                    changed |= surround_entire_ship(ship)
                continue

            # If ship physically blocked → finished
            if not ship_can_grow(ship):
                changed |= surround_entire_ship(ship)
                continue

            # If all ships of this size already exist,
            # this ship must grow (cannot be finalized)
            if existing_counts.get(size,0) >= fleet_limits.get(size,0):
                grew = force_ship_growth(ship)
                if grew:
                    changed = True
                    continue

    return changed

def surround_entire_ship(ship_cells):
    changed = False
    dirs = [(-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)]

    for r,c in ship_cells:
        for dr,dc in dirs:
            nr,nc = r+dr,c+dc
            if 0<=nr<rows and 0<=nc<cols:
                if grid[nr][nc] == " ":
                    changed |= set_cell(nr,nc,".")
    return changed

grid = [[normalize(c) for c in row] for row in grid]

for r in range(rows):
    for c in range(cols):
        if grid[r][c] in ("S","^","v","<",">","B"):
            certainty[r][c] = True

def save_board(filename):
    with open(filename, "w") as f:
        f.write("COL " + " ".join(map(str,col_limits)) + "\n")
        for r in range(rows):
            f.write(f"{row_limits[r]} " + " ".join(grid[r]) + "\n")

save_board("board_state.txt")
print("Board saved to board_state.txt")

def count_ships_row(r):
    return sum(1 for c in grid[r] if is_ship(c))

def count_ships_col(c):
    return sum(1 for r in range(rows) if is_ship(grid[r][c]))

def blanks_row(r):
    return [c for c in range(cols) if grid[r][c] == " "]

def blanks_col(c):
    return [r for r in range(rows) if grid[r][c] == " "]

def surround_submarines():
    changed = False
    dirs = [(-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)]

    for r in range(rows):
        for c in range(cols):
            if grid[r][c] == "S":
                for dr,dc in dirs:
                    nr,nc = r+dr,c+dc
                    if 0<=nr<rows and 0<=nc<cols:
                        if grid[nr][nc] == " ":
                            changed |= set_cell(nr,nc,".")
    return changed

def extend_heads():
    changed = False

    directions = {
    "^": (1,0),   # extend DOWN
    "v": (-1,0),  # extend UP
    "<": (0,1),   # extend RIGHT
    ">": (0,-1)   # extend LEFT
    }

    for r in range(rows):
        for c in range(cols):
            cell = grid[r][c]
            if cell in directions:
                dr,dc = directions[cell]
                nr,nc = r+dr,c+dc
                if 0<=nr<rows and 0<=nc<cols:
                    if grid[nr][nc] == " ":
                        changed |= set_cell(nr,nc,"B")
    return changed

def surround_ships():
    changed = False
    diagonals = [(-1,-1), (-1,1), (1,-1), (1,1)]

    for r in range(rows):
        for c in range(cols):
            if is_ship(grid[r][c]):
                for dr, dc in diagonals:
                    nr, nc = r+dr, c+dc
                    if 0<=nr<rows and 0<=nc<cols:
                        if grid[nr][nc] == " ":
                            changed |= set_cell(nr, nc, ".")
    return changed

def surround_heads():
    changed = False

    head_rules = {
        "^": [(-1,0),(0,-1),(0,1),(-1,-1),(-1,1)],
        "v": [(1,0),(0,-1),(0,1),(1,-1),(1,1)],
        "<": [(0,-1),(-1,0),(1,0),(-1,-1),(1,-1)],
        ">": [(0,1),(-1,0),(1,0),(-1,1),(1,1)]
    }

    for r in range(rows):
        for c in range(cols):
            cell = grid[r][c]
            if cell in head_rules:
                for dr,dc in head_rules[cell]:
                    nr,nc = r+dr,c+dc
                    if 0<=nr<rows and 0<=nc<cols:
                        if grid[nr][nc] == " ":
                            changed |= set_cell(nr,nc,".")

    return changed

def row_rules():
    changed = False
    for r in range(rows):
        ships = count_ships_row(r)
        blanks = blanks_row(r)

        # Row already satisfied → rest water
        if ships == row_limits[r]:
            for c in blanks:
                if grid[r][c] == " ":
                    changed |= set_cell(r, c, ".")

        # All blanks must be ships
        elif ships + len(blanks) == row_limits[r]:
            for c in blanks:
                if grid[r][c] == " ":
                    changed |= set_cell(r, c, "B")
    return changed

def col_rules():
    changed = False
    for c in range(cols):
        ships = count_ships_col(c)
        blanks = blanks_col(c)

        # Column already satisfied → rest water
        if ships == col_limits[c]:
            for r in blanks:
                if grid[r][c] == " ":
                    changed |= set_cell(r, c, ".")

        # All blanks must be ships
        elif ships + len(blanks) == col_limits[c]:
            for r in blanks:
                if grid[r][c] == " ":
                    changed |= set_cell(r, c, "B")
    return changed

def count_open_in_direction(r, c, dr, dc):
    length = 0
    nr, nc = r + dr, c + dc
    while 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc] == " ":
        length += 1
        nr += dr
        nc += dc
    return length

def extend_lonely_bodies_safe():
    changed = False

    for r in range(rows):
        for c in range(cols):

            # Must be a BODY and must be CONFIRMED
            if grid[r][c] != "B" or not certainty[r][c]:
                continue

            # Count orthogonal ship neighbors
            neighbors = 0
            for dr,dc in [(-1,0),(1,0),(0,-1),(0,1)]:
                nr,nc = r+dr,c+dc
                if 0<=nr<rows and 0<=nc<cols and is_ship(grid[nr][nc]):
                    neighbors += 1

            # If already part of ship, skip
            if neighbors == 2:
                continue

            elif neighbors == 1:
                if r > 0 and is_ship(grid[r-1][c]):          # neighbor UP → extend DOWN
                    if r < rows-1 and grid[r+1][c] == " ":
                        changed |= set_cell(r+1, c, "B")
                    elif r < rows-1:
                        changed |= set_cell(r+1, c, ".")
                    continue

                if r < rows-1 and is_ship(grid[r+1][c]):     # neighbor DOWN → extend UP
                    if r > 0 and grid[r-1][c] == " ":
                        changed |= set_cell(r-1, c, "B")
                    elif r > 0:
                        changed |= set_cell(r-1, c, ".")
                    continue

                if c > 0 and is_ship(grid[r][c-1]):          # neighbor LEFT → extend RIGHT
                    if c < cols-1 and grid[r][c+1] == " ":
                        changed |= set_cell(r, c+1, "B")
                    elif c < cols-1:
                        changed |= set_cell(r, c+1, ".")
                    continue

                if c < cols-1 and is_ship(grid[r][c+1]):     # neighbor RIGHT → extend LEFT
                    if c > 0 and grid[r][c-1] == " ":
                        changed |= set_cell(r, c-1, "B")
                    elif c > 0:
                        changed |= set_cell(r, c-1, ".")
                    continue

            up = grid[r-1][c] if r>0 else "."
            down = grid[r+1][c] if r<rows-1 else "."
            left = grid[r][c-1] if c>0 else "."
            right = grid[r][c+1] if c<cols-1 else "."

            # --- Capacity checks ---
            left_len  = count_open_in_direction(r,c,0,-1)
            right_len = count_open_in_direction(r,c,0,1)
            up_len    = count_open_in_direction(r,c,-1,0)
            down_len  = count_open_in_direction(r,c,1,0)

            row_ship_count = count_ships_row(r)
            col_ship_count = count_ships_col(c)

            row_capacity_left = row_limits[r] - row_ship_count
            col_capacity_left = col_limits[c] - col_ship_count

            horizontal_allowed_by_capacity = row_capacity_left >= 2
            vertical_allowed_by_capacity   = col_capacity_left >= 2

            horizontal_possible = (left_len >= 1 and right_len >= 1
                       and horizontal_allowed_by_capacity)

            vertical_possible   = (up_len >= 1 and down_len >= 1
                                and vertical_allowed_by_capacity)

            # --- If horizontal impossible → surround sides ---
            if not horizontal_possible:
                if left == " ":
                    changed |= set_cell(r, c-1, ".")
                if right == " ":
                    changed |= set_cell(r, c+1, ".")

            # --- If vertical impossible → surround top/bottom ---
            if not vertical_possible:
                if up == " ":
                    changed |= set_cell(r-1, c, ".")
                if down == " ":
                    changed |= set_cell(r+1, c, ".")

            # --- If only one direction possible → force extend ---
            if horizontal_possible and not vertical_possible:
                if left == " ":
                    changed |= set_cell(r, c-1, "B")
                if right == " ":
                    changed |= set_cell(r, c+1, "B")

            elif vertical_possible and not horizontal_possible:
                if up == " ":
                    changed |= set_cell(r-1, c, "B")
                if down == " ":
                    changed |= set_cell(r+1, c, "B")

    return changed

def estimate_max_merge_size(ship):
    visited = set(ship)
    frontier = list(ship)
    blanks = set()
    ships = [ship]

    while frontier:
        r,c = frontier.pop()

        for dr,dc in [(-1,0),(1,0),(0,-1),(0,1)]:
            nr,nc = r+dr,c+dc
            if not (0<=nr<rows and 0<=nc<cols):
                continue
            if (nr,nc) in visited:
                continue

            visited.add((nr,nc))

            if grid[nr][nc] == " ":
                blanks.add((nr,nc))
                frontier.append((nr,nc))

            elif is_ship(grid[nr][nc]):
                other = get_ship_cells(nr,nc,set())
                ships.append(other)
                frontier.extend(other)

    total_ship_cells = sum(len(s) for s in ships)
    connector_blanks = len(blanks)

    return total_ship_cells + connector_blanks

def enforce_fleet_blocking_rule():
    changed = False
    visited_global = set()
    finished_counts = count_finished_ships()

    # Determine largest ship still allowed
    remaining_sizes = [
        size for size in fleet_limits
        if finished_counts.get(size,0) < fleet_limits[size]
    ]
    if not remaining_sizes:
        return False
    max_allowed_size = max(remaining_sizes)

    for r in range(rows):
        for c in range(cols):

            if (r,c) in visited_global or not is_ship(grid[r][c]):
                continue

            ship = get_ship_cells(r,c,visited_global)
            for cell in ship:
                visited_global.add(cell)

            size = len(ship)

            # Skip finished ships
            if not ship_can_grow(ship):
                continue

            # --- NEW: estimate maximum merge size ---
            max_merge_size = estimate_max_merge_size(ship)

            # If even maximum theoretical merge too small → block
            if max_merge_size <= size or max_merge_size > max_allowed_size:
                continue

            # If no ship of any larger possible size is allowed
            possible_growth_sizes = range(size+1, max_merge_size+1)
            growth_allowed = False
            for s in possible_growth_sizes:
                if finished_counts.get(s,0) < fleet_limits.get(s,0):
                    growth_allowed = True
                    break

            if not growth_allowed:
                changed |= surround_entire_ship(ship)

    return changed

def prevent_illegal_ship_merges():
    changed = False
    max_ship_size = max(fleet_limits.keys())

    for r in range(rows):
        for c in range(cols):
            if grid[r][c] != " ":
                continue

            adjacent_ships = []
            visited_local = set()

            # Collect distinct adjacent ships
            for dr,dc in [(-1,0),(1,0),(0,-1),(0,1)]:
                nr,nc = r+dr,c+dc
                if 0<=nr<rows and 0<=nc<cols and is_ship(grid[nr][nc]):
                    if (nr,nc) not in visited_local:
                        ship = get_ship_cells(nr,nc,visited_local)
                        for cell in ship:
                            visited_local.add(cell)
                        adjacent_ships.append(ship)

            if len(adjacent_ships) >= 2:
                merged_size = 1 + sum(len(ship) for ship in adjacent_ships)

                # Core rule: merged ship would be too large
                if merged_size > max_ship_size:
                    changed |= set_cell(r,c,".")
                    continue

    return changed

def cell_allows_horizontal(r,c):
    if grid[r][c] == ".":
        return False
    if grid[r][c] in ("^","v"):
        return False
    return True

def cell_allows_vertical(r,c):
    if grid[r][c] == ".":
        return False
    if grid[r][c] in ("<",">"):
        return False
    return True

def largest_remaining_ship():
    finished = count_finished_ships()
    for size in sorted(fleet_limits.keys(), reverse=True):
        if finished.get(size,0) < fleet_limits[size]:
            return size
    return None

def measure_horizontal_span(r,c):
    span = []
    cc = c
    while cc < cols and cell_allows_horizontal(r,cc):
        span.append((r,cc))
        cc += 1
    return span

def measure_vertical_span(r,c):
    span = []
    rr = r
    while rr < rows and cell_allows_vertical(rr,c):
        span.append((rr,c))
        rr += 1
    return span

def generate_windows(span, size):
    span = sorted(span)
    windows = []
    for i in range(len(span) - size + 1):
        windows.append(span[i:i+size])
    return windows

def window_respects_existing_ships(window):
    window_set = set(window)

    # Determine orientation
    rows_set = {r for r,c in window}
    cols_set = {c for r,c in window}
    horizontal = len(rows_set) == 1
    vertical = len(cols_set) == 1

    for r,c in window:
        if not is_ship(grid[r][c]):
            continue

        # For ship cells inside window, OK
        # But ensure the ship doesn't extend OUTSIDE window

        if horizontal:
            # Check left/right continuity
            for dc in (-1,1):
                nc = c + dc
                if 0 <= nc < cols and is_ship(grid[r][nc]) and (r,nc) not in window_set:
                    return False

        if vertical:
            # Check up/down continuity
            for dr in (-1,1):
                nr = r + dr
                if 0 <= nr < rows and is_ship(grid[nr][c]) and (nr,c) not in window_set:
                    return False

    return True

def rows_that_can_fit(size):
    valid_rows = []

    for r in range(rows):
        longest = 0
        current = 0

        for c in range(cols):
            if cell_allows_horizontal(r,c):
                current += 1
                longest = max(longest, current)
            else:
                current = 0

        if longest >= size:
            valid_rows.append(r)

    return valid_rows

def cols_that_can_fit(size):
    valid_cols = []

    for c in range(cols):
        longest = 0
        current = 0

        for r in range(rows):
            if cell_allows_vertical(r,c):
                current += 1
                longest = max(longest, current)
            else:
                current = 0

        if longest >= size:
            valid_cols.append(c)

    return valid_cols

def get_finished_ship_cells():
    visited = set()
    finished_cells = set()

    for r in range(rows):
        for c in range(cols):
            if (r,c) in visited or not is_ship(grid[r][c]):
                continue

            ship = get_ship_cells(r,c,visited)
            if not ship_can_grow(ship):
                finished_cells.update(ship)

    return finished_cells

def find_longest_ship_slots(size):
    candidates = []

    rows_fit = rows_that_can_fit(size)
    cols_fit = cols_that_can_fit(size)

    # If only one row works → ship must be horizontal there
    force_row = len(rows_fit) == 1

    # If only one column works → ship must be vertical there
    force_col = len(cols_fit) == 1

    # ---------------- HORIZONTAL SCAN ----------------
    row_iter = rows_fit if force_row else range(rows)

    for r in row_iter:
        c = 0
        while c < cols:
            if not cell_allows_horizontal(r,c):
                c += 1
                continue

            span = measure_horizontal_span(r,c)
            if len(span) >= size:
                windows = generate_windows(span, size)
                largest = largest_remaining_ship()
                if largest and size < largest:
                    windows = [w for w in windows
                        if not any(cell in largest_ship_reserved for cell in w)]
                windows = [w for w in windows if window_respects_existing_ships(w)]

                finished_cells = get_finished_ship_cells()
                windows = [w for w in windows if not all(cell in finished_cells for cell in w)]
                candidates.extend(windows)

            c += len(span) if span else 1

    # ---------------- VERTICAL SCAN ----------------
    col_iter = cols_fit if force_col else range(cols)

    for c in col_iter:
        r = 0
        while r < rows:
            if not cell_allows_vertical(r,c):
                r += 1
                continue

            span = measure_vertical_span(r,c)
            if len(span) >= size:
                windows = generate_windows(span, size)
                largest = largest_remaining_ship()
                if largest and size < largest:
                    windows = [w for w in windows
                        if not any(cell in largest_ship_reserved for cell in w)]
                windows = [w for w in windows if window_respects_existing_ships(w)]

                finished_cells = get_finished_ship_cells()
                windows = [w for w in windows if not all(cell in finished_cells for cell in w)]
                candidates.extend(windows)

            r += len(span) if span else 1

    return candidates

def clone_state():
    return (
        [row[:] for row in grid],
        [row[:] for row in certainty]
    )

def simulate_ship_placement(slot):
    global grid, certainty

    # Save real state
    real_grid, real_certainty = clone_state()

    # Place ship on TEMP board
    for r,c in slot:
        grid[r][c] = "B"

    # Run logic to see if contradictions appear
    contradiction = detect_contradictions()

    # Restore real board
    grid = real_grid
    certainty = real_certainty

    return not contradiction

def detect_contradictions():

    # Row overflow
    for r in range(rows):
        if count_ships_row(r) > row_limits[r]:
            return True

    # Column overflow
    for c in range(cols):
        if count_ships_col(c) > col_limits[c]:
            return True

    # Fleet overflow
    finished = count_finished_ships()
    for size,count in finished.items():
        if count > fleet_limits.get(size,0):
            return True

    return False

def force_place_ship(slot, size):
    changed = False
    slot = sorted(slot)[:size]

    for r,c in slot:
        if grid[r][c] == " ":
            changed |= set_cell(r,c,"B")
    return changed

def detect_contradictions_sim(sim_grid):

    # Row overflow
    for r in range(rows):
        count = sum(1 for c in range(cols) if is_ship(sim_grid[r][c]))
        if count > row_limits[r]:
            return True

    # Column overflow
    for c in range(cols):
        count = sum(1 for r in range(rows) if is_ship(sim_grid[r][c]))
        if count > col_limits[c]:
            return True

    return False

def combinational_ship_pruning(size, legal_slots):
    changed = False

    finished = count_finished_ships()
    remaining = fleet_limits[size] - finished.get(size, 0)

    print("Finished ships:", count_finished_ships())
    print("Fleet limits:", fleet_limits)

    P = len(legal_slots)
    R = remaining

    # DIRECT FILL RULE: exactly enough slots
    if P == R:
        print(f"Direct fill: placing all {R} ships of size {size}")
        changed = False
        for slot in legal_slots:
            changed |= force_place_ship(slot, size)
        return changed

    if R <= 0 or P < R or P > 7:
        return False

    # Corridor protection
    largest = largest_remaining_ship()
    if largest and size < largest:
        legal_slots = [
            slot for slot in legal_slots
            if not any(cell in largest_ship_reserved for cell in slot)
        ]
        P = len(legal_slots)
        if P <= R:
            return False

    print(f"Combinational pruning for size {size}: {R} ships among {P} slots")

    valid_combos = []

    for combo in combinations(range(P), R):
        sim_grid = [row[:] for row in grid]

        for idx in combo:
            for r,c in legal_slots[idx]:
                sim_grid[r][c] = "B"

        if not detect_contradictions_sim(sim_grid):
            valid_combos.append(set(combo))

    if not valid_combos:
        return False

    forced_indices = set.intersection(*valid_combos)

    for idx in forced_indices:
        changed |= force_place_ship(legal_slots[idx], size)

    if changed:
        print("Combinational pruning placed guaranteed ships.")

    return changed

def reserve_corridor_for_largest_ship():
    global largest_ship_reserved
    largest_ship_reserved.clear()
    longest = largest_remaining_ship()
    if not longest:
        return False

    slots = find_longest_ship_slots(longest)

    # Deduplicate
    uniq = []
    seen = set()
    for s in slots:
        key = tuple(sorted(s))
        if key not in seen:
            seen.add(key)
            uniq.append(s)

    legal = [s for s in uniq if simulate_ship_placement(s)]

    if len(legal) != 2:
        return False

    s1, s2 = legal

    rows1 = {r for r,c in s1}
    rows2 = {r for r,c in s2}
    cols1 = {c for r,c in s1}
    cols2 = {c for r,c in s2}

    # Same column corridor
    if len(cols1) == 1 and len(cols2) == 1 and cols1 == cols2:
        c = next(iter(cols1))
        union = set(s1) | set(s2)
        rows_union = sorted(r for r,_ in union)

        # Check contiguous
        if rows_union == list(range(min(rows_union), max(rows_union)+1)):
            reserve_cells_for_largest_ship(union, longest)
            return True

    # Same row corridor
    if len(rows1) == 1 and len(rows2) == 1 and rows1 == rows2:
        r = next(iter(rows1))
        union = set(s1) | set(s2)
        cols_union = sorted(c for _,c in union)

        if cols_union == list(range(min(cols_union), max(cols_union)+1)):
            reserve_cells_for_largest_ship(union, longest)
            return True

    return False

largest_ship_reserved = set()

def reserve_cells_for_largest_ship(cells, size):
    global largest_ship_reserved
    largest_ship_reserved |= set(cells)
    print(f"Reserved corridor for size-{size} ship:", cells)

def longest_ship_heuristic():
    # Try ship sizes from largest to smallest
    finished = count_finished_ships()

    sizes_desc = sorted(fleet_limits.keys(), reverse=True)

    for size in sizes_desc:
        if finished.get(size,0) >= fleet_limits[size]:
            continue  # already placed all of this size

        slots = find_longest_ship_slots(size)

        # Deduplicate slots
        unique_slots = []
        seen = set()
        for slot in slots:
            key = tuple(sorted(slot))
            if key not in seen:
                seen.add(key)
                unique_slots.append(slot)

        legal_slots = []
        for slot in unique_slots:
            if simulate_ship_placement(slot):
                legal_slots.append(slot)
                print(slot)

        # MULTI-PLACEMENT PRUNING
        if len(legal_slots) >= 2:
            if combinational_ship_pruning(size, legal_slots):
                return True

        # ONLY ONE LEGAL SPOT → PLACE FULL SHIP
        if len(legal_slots) == 1:
            print(f"Only one legal size-{size} placement found.")
            return force_place_ship(legal_slots[0], size)

        # TWO LEGAL SPOTS → PLACE OVERLAP
        if len(legal_slots) == 2:
            overlap = set(legal_slots[0]).intersection(set(legal_slots[1]))
            if overlap:
                print(f"Two legal size-{size} placements → placing overlap cells.")
                changed = False
                for r,c in overlap:
                    if grid[r][c] == " ":
                        changed |= set_cell(r,c,"B")
                if changed:
                    return True

    return False

def eliminate_using_dual_longest_alignment():
    changed = False
    longest = largest_remaining_ship()
    if not longest:
        return False

    slots = find_longest_ship_slots(longest)

    unique = []
    seen = set()
    for s in slots:
        key = tuple(sorted(s))
        if key not in seen:
            seen.add(key)
            unique.append(s)

    legal = [s for s in unique if simulate_ship_placement(s)]

    if len(legal) != 2:
        return False

    s1, s2 = legal

    def is_horizontal(slot):
        rows = {r for r,c in slot}
        return len(rows) == 1

    def is_vertical(slot):
        cols = {c for r,c in slot}
        return len(cols) == 1

    # ---------------- SAME ROW ----------------
    if is_horizontal(s1) and is_horizontal(s2):
        row1 = next(iter(r for r,c in s1))
        row2 = next(iter(r for r,c in s2))

        if row1 == row2:
            r = row1
            allowed = set(s1) | set(s2)

            ships_known = count_ships_row(r)
            capacity = row_limits[r]

            # CAPACITY-TIGHT CHECK
            if ships_known + longest == capacity:
                for c in range(cols):
                    if grid[r][c] == " " and (r,c) not in allowed:
                        changed |= set_cell(r,c,".")

    # ---------------- SAME COLUMN ----------------
    if is_vertical(s1) and is_vertical(s2):
        col1 = next(iter(c for r,c in s1))
        col2 = next(iter(c for r,c in s2))

        if col1 == col2:
            c = col1
            allowed = set(s1) | set(s2)

            ships_known = count_ships_col(c)
            capacity = col_limits[c]

            # CAPACITY-TIGHT CHECK
            if ships_known + longest == capacity:
                for r in range(rows):
                    if grid[r][c] == " " and (r,c) not in allowed:
                        changed |= set_cell(r,c,".")

    return changed

def find_blank_regions():
    visited = set()
    regions = []

    for r in range(rows):
        for c in range(cols):
            if grid[r][c] != " " or (r,c) in visited:
                continue

            stack = [(r,c)]
            region = []
            visited.add((r,c))

            while stack:
                cr,cc = stack.pop()
                region.append((cr,cc))

                for dr,dc in [(-1,0),(1,0),(0,-1),(0,1)]:
                    nr,nc = cr+dr, cc+dc
                    if 0<=nr<rows and 0<=nc<cols:
                        if grid[nr][nc] == " " and (nr,nc) not in visited:
                            visited.add((nr,nc))
                            stack.append((nr,nc))

            regions.append(region)

    return regions

def max_ship_fit_in_region(region):
    region_set = set(region)
    max_len = 1

    # Horizontal scan
    for r,c in region:
        length = 1
        cc = c+1
        while (r,cc) in region_set:
            length += 1
            cc += 1
        max_len = max(max_len, length)

    # Vertical scan
    for r,c in region:
        length = 1
        rr = r+1
        while (rr,c) in region_set:
            length += 1
            rr += 1
        max_len = max(max_len, length)

    return max_len

def all_ships_up_to_size_finished(size):
    finished = count_finished_ships()

    for s in fleet_limits:
        if s <= size:
            if finished.get(s,0) < fleet_limits[s]:
                return False
    return True

def fill_dead_holes():
    changed = False
    regions = find_blank_regions()

    for region in regions:
        max_fit = max_ship_fit_in_region(region)

        if all_ships_up_to_size_finished(max_fit):
            for r,c in region:
                changed |= set_cell(r,c,".")

    return changed

def print_grid():
    print("\n     " + " ".join(f"{c}" for c in col_limits))
    print("   +" + "--"*cols + "-+")
    for r in range(rows):
        row_str = " ".join(grid[r])
        print(f"{row_limits[r]:2} | {row_str} |")
    print("   +" + "--"*cols + "-+")

def cell_to_screen(r, c):
    # r,c are REAL board coords starting at 0
    screen_x = start_x + (c + 1) * step
    screen_y = start_y + (r + 1) * step
    return screen_x + cell_size//2, screen_y + cell_size//2

def apply_moves():
    for r, c, action in moves:
        x, y = cell_to_screen(r, c)
        pyautogui.moveTo(x, y, duration=0.05)

        if action == "ship":
            pyautogui.click(button='left')
        else:
            pyautogui.click(button='right')

        time.sleep(0.02)  # prevent input flooding

def set_cell(r, c, value):
    if grid[r][c] != value:
        grid[r][c] = value
        certainty[r][c] = False  # solver placements uncertain

        if value in ("S","^","v","<",">","B"):
            if (r, c, "ship") not in moves:
                moves.append((r, c, "ship"))
        elif value == ".":
            if (r, c, "water") not in moves:
                moves.append((r, c, "water"))
        return True
    return False

def solve_one_iteration():
    changed = False
    changed |= surround_ships()
    changed |= surround_heads()
    changed |= row_rules()
    changed |= col_rules()
    changed |= surround_submarines()
    changed |= extend_heads()
    changed |= extend_lonely_bodies_safe()
    changed |= prevent_illegal_ship_merges() 
    changed |= infer_completed_ships_by_length()
    changed |= enforce_fleet_blocking_rule()
    changed |= fill_dead_holes()  

    if not changed:
        changed |= reserve_corridor_for_largest_ship()
        changed |= longest_ship_heuristic()
        changed |= eliminate_using_dual_longest_alignment()

    if not changed:
        if dfs_finish_board():
            return True

    return changed

def board_solved():
    for r in range(rows):
        if count_ships_row(r) != row_limits[r]:
            return False
    for c in range(cols):
        if count_ships_col(c) != col_limits[c]:
            return False

    finished = count_finished_ships()
    for size,limit in fleet_limits.items():
        if finished.get(size,0) != limit:
            return False

    return True

def find_first_blank():
    for r in range(rows):
        for c in range(cols):
            if grid[r][c] == " ":
                return r,c
    return None

def safe_to_place_ship(r,c):
    grid[r][c] = "B"
    bad = detect_contradictions()
    grid[r][c] = " "
    return not bad

def safe_to_place_water(r,c):
    grid[r][c] = "."
    bad = detect_contradictions()
    grid[r][c] = " "
    return not bad

def dfs_solve():
    if board_solved():
        return True

    blank = find_first_blank()
    if not blank:
        return False

    r,c = blank

    # Try SHIP
    if safe_to_place_ship(r,c):
        grid[r][c] = "B"
        if dfs_solve():
            return True
        grid[r][c] = " "

    # Try WATER
    if safe_to_place_water(r,c):
        grid[r][c] = "."
        if dfs_solve():
            return True
        grid[r][c] = " "

    return False

def dfs_finish_board():
    global grid

    print("Starting DFS finish...")

    saved_grid = [row[:] for row in grid]

    if dfs_solve():
        print("DFS found solution.")
        return apply_solution_as_moves(saved_grid)
    else:
        print("DFS failed. Restoring board.")
        grid = saved_grid
        return False
    
def apply_solution_as_moves(old_grid):
    changed = False
    for r in range(rows):
        for c in range(cols):
            if old_grid[r][c] != grid[r][c]:
                # ONLY apply ship placements
                if grid[r][c] in ("B","S","^","v","<",">"):
                    moves.append((r,c,"ship"))
                    changed = True
    return changed

def capture_board():
    new_board = []

    for row in range(capture_rows):
        row_data = []
        for col in range(capture_cols):
        
            x = start_x + col * step
            y = start_y + row * step

            if row == 0: y -= 3
            if col == 0: x -= 3

            screenshot = pyautogui.screenshot(region=(x, y, cell_size, cell_size))
            cell_img = cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)
            tile_name = match_cell(cell_img, templates)
            row_data.append(tile_name)

        new_board.append(row_data)

    return new_board

def normalize_board(raw_board):
    norm = []

    # Skip header row
    for row in raw_board[1:]:
        norm_row = []

        # Skip left header column
        for cell in row[1:]:
            norm_row.append(normalize(cell))

        norm.append(norm_row)

    return norm

def reconcile_board(new_grid):
    changed = False

    min_rows = min(len(grid), len(new_grid))
    min_cols = min(len(grid[0]), len(new_grid[0]))

    for r in range(min_rows):
        for c in range(min_cols):
            old = grid[r][c]
            new = new_grid[r][c]

            if new == " ":
                continue

            if grid[r][c] != new:
                grid[r][c] = new
                certainty[r][c] = True   # screen-confirmed
                changed = True
            else:
                pass

            if old != new:
                grid[r][c] = new
                changed = True

    return changed

print_grid()
# ================= PERFORMANCE MONITOR =================
process = psutil.Process(os.getpid())

start_time = time.perf_counter()
tracemalloc.start()

ram_samples = []
# =======================================================
for puzzle_index in range(RUN_PUZZLES):
    print(f"\n===== PUZZLE {puzzle_index+1} / {RUN_PUZZLES} =====")
    while True:
        # Performance sampling
        current, peak = tracemalloc.get_traced_memory()
        ram_samples.append(process.memory_info().rss)
        moves.clear()
        changed = solve_one_iteration()

        if not moves:
            moves.clear()
            print("No more logical moves.")
            break

        print(f"Applying {len(moves)} moves...")
        # moves[:] = list(set(moves))
        apply_moves()

        print("Re-capturing board...")
        raw = capture_board()
        new_grid = normalize_board(raw)
        reconcile_board(new_grid)

        print("Board updated from screen.")
        print_grid()
        
    if puzzle_index < RUN_PUZZLES - 1:
        time.sleep(2.0)
        success = click_start_over()
        if not success:
            print("Stopping automation (button not found).")
            break

        # Re-capture fresh board
        print("Capturing new puzzle...")
        time.sleep(3.0)  # allow board animation to finish
        rebuild_puzzle_from_screen()
print("\n=== SOLVED ===")
print_grid()
save_board("board_solved.txt")
print("Solved board saved to board_solved.txt")
# ================= PERFORMANCE REPORT =================
end_time = time.perf_counter()
current, peak = tracemalloc.get_traced_memory()
tracemalloc.stop()

total_time = end_time - start_time
peak_ram_mb = peak / (1024 * 1024)
avg_ram_mb = (sum(ram_samples) / len(ram_samples)) / (1024 * 1024) if ram_samples else 0
final_ram_mb = process.memory_info().rss / (1024 * 1024)

print("\n=== PERFORMANCE REPORT ===")
print(f"Total runtime: {total_time:.3f} seconds")
print(f"Peak RAM usage (tracemalloc): {peak_ram_mb:.2f} MB")
print(f"Final RAM usage (RSS): {final_ram_mb:.2f} MB")
print(f"Average RAM usage (RSS samples): {avg_ram_mb:.2f} MB")
print("================================")
# ======================================================