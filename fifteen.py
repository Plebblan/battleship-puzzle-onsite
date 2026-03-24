import pyautogui
import cv2
import numpy as np
import os
import time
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

    if rows_same:  # horizontal ship
        r = ship[0][0]
        left_end  = min(c for r,c in ship)
        right_end = max(c for r,c in ship)

        if left_end-1 >= 0 and grid[r][left_end-1] == " ":
            changed |= set_cell(r, left_end-1, "B")
        if right_end+1 < cols and grid[r][right_end+1] == " ":
            changed |= set_cell(r, right_end+1, "B")

    elif cols_same:  # vertical ship
        c = ship[0][1]
        top_end    = min(r for r,c in ship)
        bottom_end = max(r for r,c in ship)

        if top_end-1 >= 0 and grid[top_end-1][c] == " ":
            changed |= set_cell(top_end-1, c, "B")
        if bottom_end+1 < rows and grid[bottom_end+1][c] == " ":
            changed |= set_cell(bottom_end+1, c, "B")

    return changed

def infer_completed_ships_by_length():
    changed = False
    visited_local = set()
    existing_counts = count_existing_ships_by_size()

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
            if existing_counts.get(size,0) > fleet_limits.get(size,0):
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

def enforce_fleet_blocking_rule():
    changed = False

    finished_counts = count_finished_ships()
    visited_local = set()

    for r in range(rows):
        for c in range(cols):

            if (r,c) in visited_local or not is_ship(grid[r][c]):
                continue

            ship = get_ship_cells(r,c,visited_local)
            for cell in ship:
                visited_local.add(cell)

            size = len(ship)

            # Skip finished ships
            if not ship_can_grow(ship):
                continue

            next_size = size + 1

            # If no ships of next size allowed, or already all placed
            if fleet_limits.get(next_size, 0) == 0:
                changed |= surround_entire_ship(ship)
                continue

            if finished_counts.get(next_size, 0) >= fleet_limits.get(next_size, 0):
                changed |= surround_entire_ship(ship)

    return changed

def prevent_illegal_ship_merges():
    changed = False

    for r in range(rows):
        for c in range(cols):
            if grid[r][c] != " ":
                continue

            adjacent_ships = []
            visited_local = set()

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

                if fleet_limits.get(merged_size,0) == 0:
                    changed |= set_cell(r,c,".")
                    continue

                finished_counts = count_finished_ships()
                if finished_counts.get(merged_size,0) >= fleet_limits.get(merged_size,0):
                    changed |= set_cell(r,c,".")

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
    while cc>=0 and cell_allows_horizontal(r,cc):
        span.append((r,cc))
        cc-=1
    cc = c+1
    while cc<cols and cell_allows_horizontal(r,cc):
        span.append((r,cc))
        cc+=1
    return span

def measure_vertical_span(r,c):
    span = []
    rr = r
    while rr>=0 and cell_allows_vertical(rr,c):
        span.append((rr,c))
        rr-=1
    rr = r+1
    while rr<rows and cell_allows_vertical(rr,c):
        span.append((rr,c))
        rr+=1
    return span

def generate_windows(span, size):
    span = sorted(span)
    windows = []
    for i in range(len(span) - size + 1):
        windows.append(span[i:i+size])
    return windows

def find_longest_ship_slots(size):
    candidates = []

    # Horizontal scan
    for r in range(rows):
        c = 0
        while c < cols:
            if not cell_allows_horizontal(r,c):
                c+=1
                continue

            span = measure_horizontal_span(r,c)
            if len(span) >= size:
                windows = generate_windows(span, size)
                candidates.extend(windows)
            c += len(span) if span else 1

    # Vertical scan
    for c in range(cols):
        r = 0
        while r < rows:
            if not cell_allows_vertical(r,c):
                r+=1
                continue

            span = measure_vertical_span(r,c)
            if len(span) >= size:
                windows = generate_windows(span, size)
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

def longest_ship_heuristic():
    size = largest_remaining_ship()
    if not size:
        return False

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

    # ONLY ONE LEGAL SPOT → PLACE
    if len(legal_slots) == 1:
        print(f"Only one legal size-{size} placement found.")
        return force_place_ship(legal_slots[0], size)

    return False

def solve():
    iteration = 0
    while True:
        iteration += 1
        changed = False
        changed |= surround_ships()
        changed |= row_rules()
        changed |= col_rules()

        if not changed:
            break
    print(f"Solved in {iteration} iterations")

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

    if not changed:
        changed |= longest_ship_heuristic()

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
for puzzle_index in range(RUN_PUZZLES):
    print(f"\n===== PUZZLE {puzzle_index+1} / {RUN_PUZZLES} =====")
    while True:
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