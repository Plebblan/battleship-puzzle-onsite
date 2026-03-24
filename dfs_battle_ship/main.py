import re
import time
import os
import matplotlib.pyplot as plt
from matplotlib.patches import Wedge, Rectangle, Circle
from utils import *
import psutil

def get_battleship_data(url):
    process = psutil.Process(os.getpid())
    mem_start = process.memory_info().rss / 1024 / 1024  # MB
    time_start = time.time()
    # Cấu hình để giữ trình duyệt mở sau khi chạy xong
    chrome_options = Options()
    chrome_options.add_experimental_option("detach", True) 
    
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=chrome_options)
    driver.get(url)
    
    print("Đang đợi trang web tải dữ liệu...")
    time.sleep(3) 
    
    soup = BeautifulSoup(driver.page_source, 'html.parser')
    game_div = soup.find('div', id='game')
    all_divs = [d for d in game_div.find_all('div', class_='cell') if 'counter' not in d.get('class', [])]
    
    # 1. Lấy Grid chuẩn từ Task
    task_v = [d for d in all_divs if 'task' in d.get('class', []) and 'v' in d.get('class', [])]
    task_h = [d for d in all_divs if 'task' in d.get('class', []) and 'h' in d.get('class', [])]

    def get_px(style, attr):
        m = re.search(fr'{attr}:\s*(\d+)px', style)
        return int(m.group(1)) if m else 0

    all_lefts = sorted(list(set([get_px(d['style'], 'left') for d in task_v])))
    all_tops = sorted(list(set([get_px(d['style'], 'top') for d in task_h])))
    
    # Lấy tọa độ ô chơi đầu tiên làm mốc Grid chuẩn
    play_cells = [d for d in all_divs if 'task' not in d.get('class', [])]
    play_cells.sort(key=lambda d: (get_px(d['style'], 'top'), get_px(d['style'], 'left')))
    
    start_top = get_px(play_cells[0]['style'], 'top')
    start_left = get_px(play_cells[0]['style'], 'left')

    size = len(all_lefts)
    grid_tops = [start_top + (i * 31) for i in range(size)] 
    grid_lefts = [start_left + (i * 31) for i in range(size)]

    row_hints, col_hints = [0]*size, [0]*size
    fixed_map = {}
    fixed_cells = []
    inventory_counts = {}

    def get_idx(val, target_list):
        return min(range(len(target_list)), key=lambda i: abs(target_list[i] - val))

    for d in all_divs:
        cls = d.get('class', [])
        cls_s = " ".join(cls)
        style = d.get('style', '')
        l_px, t_px = get_px(style, 'left'), get_px(style, 'top')

        if 'task' in cls:
            val = int(d.text) if d.text.isdigit() else 0
            if 'v' in cls: col_hints[get_idx(l_px, all_lefts)] = val
            else: row_hints[get_idx(t_px, all_tops)] = val
        else:
            r, c = get_idx(t_px, grid_tops), get_idx(l_px, grid_lefts)
            
            # Kiểm tra ô nằm trong Grid hay Inventory
            if 0 <= r < size and 0 <= c < size and t_px < (grid_tops[-1] + 20):
                # QUÉT CELL ON LOCK
                is_locked = 'locked' in cls or 'cell-on' in cls
                part = None
                if 'cell-x' in cls_s: part = 'WATER'
                elif 'ship-single' in cls_s: part = 'SINGLE'
                elif 'ship-t' in cls_s: part = 'TOP'
                elif 'ship-b' in cls_s: part = 'BOTTOM'
                elif 'ship-l' in cls_s: part = 'LEFT'
                elif 'ship-r' in cls_s: part = 'RIGHT'
                elif 'ship' in cls_s: part = 'MIDDLE'

                if part and is_locked: 
                    fixed_map[(r, c)] = (part, is_locked)
                    if is_locked:

                        fixed_cells.append(f"{part} at {r} , {c} is lock")

            
            else:
                helper_cls = [c for c in cls if 'ship_helper_' in c]
                if helper_cls and 'check' in cls:
                    ship_len = int(helper_cls[0].split('_')[-1])
                    inventory_counts[ship_len] = inventory_counts.get(ship_len, 0) + 1

    time_data_fetched = time.time()

    # --- PHẦN 2: QUÁ TRÌNH GIẢI (DFS) ---
    dfs_start = time.time()
    print("Giải thuật bắt đầu")
    grid = [[0 for _ in range(size)] for _ in range(size)]
    r_sums = [0] * size
    c_sums = [0] * size

    # Cập nhật r_sums/c_sums từ các ô fixed_map ban đầu (nếu có)
    for (r, c), info in fixed_map.items():
        if info[0] != 'WATER':
            grid[r][c] = 1
            r_sums[r] += 1
            c_sums[c] += 1
        
    if dfs(size, fixed_map, inventory_counts, row_hints, col_hints, grid, 0, 0, r_sums, c_sums, True):
        print("\n--- KẾT QUẢ ---")
        for row in grid: print(row)
    else:
        print("\nKhông tìm thấy lời giải.")

        
    dfs_end = time.time()
    mem_end = process.memory_info().rss / 1024 / 1024 # MB
    # In kết quả tổng hợp
    print(f"\n" + "!"*30)
    print(f"THÔNG SỐ HIỆU NĂNG:")
    print(f"1. Tổng thời gian chạy: {dfs_end - time_start:.2f} giây")
    print(f"   - Trong đó quét web: {time_data_fetched - time_start:.2f} giây")
    print(f"   - Trong đó thuật toán giải: {dfs_end - dfs_start:.6f} giây")
    print(f"2. Bộ nhớ RAM Python tiêu tốn thêm: {mem_end - mem_start:.2f} MB")
    print(f"3. Tổng RAM hiện tại (Python): {mem_end:.2f} MB")
    print("!"*30)
    
    print("\n" + "="*30)
    print(f"KÍCH THƯỚC BÀN CỜ: {size}x{size}")
    print(f"Gợi ý Hàng (Row Hints): {row_hints}")
    print(f"Gợi ý Cột (Col Hints): {col_hints}")
    
    print("\n--- Ô CỐ ĐỊNH (CELL-ON LOCK) ---")
    if not fixed_cells: print("Không có ô nào bị khóa.")
    for cell in fixed_cells: print(cell)

    print("\n--- DANH SÁCH TÀU CẦN TÌM (INVENTORY) ---")
    for s_type, count in sorted(inventory_counts.items(), reverse=True):
        print(f"Tàu loại {s_type} ô: số lượng là {count}")
    print("="*30)
    print("\nTrình duyệt vẫn đang mở để bạn đối chiếu. Nhấn Ctrl+C để kết thúc.")
    # visualize_results(size, row_hints, col_hints, fixed_map, grid) # 'grid' ở đây là grid đã giải xong

if __name__ == "__main__":
    URL = "https://www.puzzle-battleships.com/?size=7" 
    get_battleship_data(URL)