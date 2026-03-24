from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager
from bs4 import BeautifulSoup

import time
import os
step_count = 0
def visualize_grid(grid, r, c, step_count):
    # Xóa màn hình Console để tạo hiệu ứng ghi đè (Windows: 'cls', Linux/Mac: 'clear')
    os.system('cls' if os.name == 'nt' else 'clear')
    
    print(f"--- DEMO BATTLESHIP DFS (Step: {step_count}) ---")
    print(f"Đang kiểm tra ô: ({r}, {c})\n")
    
    for row_idx, row in enumerate(grid):
        row_str = ""
        for col_idx, cell in enumerate(row):
            if row_idx == r and col_idx == c:
                row_str += "-" # Ô đang xét
            elif cell == 1:
                row_str += "o" # Tàu
            elif cell == 0:
                row_str += "~" # Nước
        print(row_str)
    print("|||||||||||||")
    time.sleep(0.1) 

def check_current_step(r, c, size, grid, row_hints, col_hints, fix_map, r_sums , c_sums):
    # 1. KIỂM TRA HÀNG (ROW)
    row_sum = r_sums[r]
    
    if row_sum > row_hints[r]: 
        return False
    # Chốt chặn: Nếu là ô cuối hàng mà số tàu không bằng đúng gợi ý
    if c == size - 1 and row_sum != row_hints[r]: 
        return False
    
    rem_cols = size - 1 - c
    if row_sum + rem_cols < row_hints[r]:
        return False

    # 2. KIỂM TRA CỘT (COL)
    col_sum = c_sums[c]
    if col_sum > col_hints[c]: 
        return False
    if r == size - 1 and col_sum != col_hints[c]: 
        return False
    
    rem_rows = size - 1 - r
    if col_sum + rem_rows < col_hints[c]:
        return False

    # 3. BATTLESHIP RULES
    if grid[r][c] == 1:
        # không dính chéo 
        for dr, dc in [(-1, -1), (-1, 1)]:
            nr, nc = r + dr, c + dc
            if 0 <= nr < size and 0 <= nc < size:
                if grid[nr][nc] == 1: return False
        
        # không tạo góc vuông (chữ L) hoặc khối 2x2
        if r > 0 and c > 0 and grid[r-1][c] == 1 and grid[r][c-1] == 1:
            return False

    # 4. SHAPE CONSTRAINTS
    curr_fix = fix_map.get((r, c))
    above_fix = fix_map.get((r-1, c))
    left_fix = fix_map.get((r, c-1))

    if grid[r][c] == 1: # Nhánh đặt Tàu
        if curr_fix:
            p = curr_fix[0]
            if p == 'TOP' and r > 0 and grid[r-1][c] == 1: return False
            if p == 'LEFT' and c > 0 and grid[r][c-1] == 1: return False
            if p == 'BOTTOM' and r > 0 and grid[r-1][c] == 0: return False
            if p == 'RIGHT' and c > 0 and grid[r][c-1] == 0: return False
            if p == 'SINGLE':
                if r > 0 and grid[r-1][c] == 1: return False
                if c > 0 and grid[r][c-1] == 1: return False
    
    else: # Nhánh đặt Nước
        if curr_fix and curr_fix[0] != 'WATER': return False
        
        # Nếu ô TRÊN/TRÁI yêu cầu có phần nối tiếp mà ta đặt nước -> SAI
        if above_fix:
            if above_fix[0] == 'TOP': return False
            if above_fix[0] == 'MIDDLE':
                if r > 1 and grid[r-2][c] == 1: return False # Tàu dọc
        if left_fix:
            if left_fix[0] == 'LEFT': return False
            if left_fix[0] == 'MIDDLE':
                if c > 1 and grid[r][c-2] == 1: return False # Tàu ngang

    return True

def check_final_inventory(grid, inventory_count):
    """Sử dụng thuật toán rotten apple để đếm chính xác số lượng tàu từng loại"""
    size = len(grid)
    visited = [[False for _ in range(size)] for _ in range(size)]
    found_ships = {}

    for r in range(size):
        for c in range(size):
            if grid[r][c] == 1 and not visited[r][c]:
                ship_size = 0
                stack = [(r, c)]
                visited[r][c] = True
                while stack:
                    curr_r, curr_c = stack.pop()
                    ship_size += 1
                    for dr, dc in [(0, 1), (1, 0), (0, -1), (-1, 0)]:
                        nr, nc = curr_r + dr, curr_c + dc
                        if 0 <= nr < size and 0 <= nc < size and \
                           grid[nr][nc] == 1 and not visited[nr][nc]:
                            visited[nr][nc] = True
                            stack.append((nr, nc))
                found_ships[ship_size] = found_ships.get(ship_size, 0) + 1

    all_lens = set(found_ships.keys()) | set(inventory_count.keys())
    for length in all_lens:
        if found_ships.get(length, 0) != inventory_count.get(length, 0):
            return False
    return True

def dfs(size, fix_map, inventory_count, row_hints, col_hints, grid, r, c, r_sums = [], c_sums = [], is_demo = False):
    global step_count
    step_count += 1
    if is_demo and step_count < 20:
        visualize_grid(grid, r, c, step_count)
    if r == size:
        return check_final_inventory(grid, inventory_count)
    next_c = (c + 1) % size
    next_r = r + 1 if next_c == 0 else r

    fixed_info = fix_map.get((r, c))
    # Ưu tiên giá trị dựa trên gợi ý
    if row_hints[r] == 0 or col_hints[c] == 0:
        possible_vals = [0]
    elif fixed_info:
        possible_vals = [0] if fixed_info[0] == 'WATER' else [1]
    else:
        # Nếu hàng đã đủ tàu, chỉ thử 0. Ngược lại thử 1 rồi 0.
        if r_sums[r] >= row_hints[r]:
            possible_vals = [0]
        else:
            possible_vals = [1, 0]

    for val in possible_vals:
        grid[r][c] = val
        if val == 1 and not fixed_info:
            r_sums[r] += 1
            c_sums[c] += 1
        if check_current_step(r, c, size, grid, row_hints, col_hints, fix_map, r_sums, c_sums):
            if dfs(size, fix_map, inventory_count, row_hints, col_hints, grid, next_r, next_c, r_sums, c_sums, is_demo):
                return True
        # Backtrack
        if val == 1 and not fixed_info:
            r_sums[r] -= 1
            c_sums[c] -= 1
        if not fixed_info:
            grid[r][c] = 0
    return False

