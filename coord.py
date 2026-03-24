import pyautogui
import time

print("Move your mouse to see coordinates. Press Ctrl+C to stop.")

try:
    while True:
        x, y = pyautogui.position()
        print(f"X: {x:4d}  Y: {y:4d}", end="\r")
        time.sleep(0.1)
except KeyboardInterrupt:
    print("\nStopped.")