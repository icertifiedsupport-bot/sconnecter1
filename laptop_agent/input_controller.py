"""Remote mouse, keyboard, and system action handlers for Windows and macOS."""

import platform
import subprocess
import pyautogui

# Disable corner failsafe so remote cursor movement never crashes the agent
pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0

SYSTEM_OS = platform.system()


def handle_mouse_move(dx: float, dy: float) -> None:
    """Move mouse cursor relative to its current position."""
    move_x = int(round(dx))
    move_y = int(round(dy))
    if move_x != 0 or move_y != 0:
        pyautogui.moveRel(move_x, move_y, duration=0)


def handle_mouse_click(button: str, dy: float = 0.0) -> None:
    """Handle left, right, double click, drag-lock down/up, and scroll events."""
    if button == "left":
        pyautogui.click(button="left")
    elif button == "right":
        pyautogui.click(button="right")
    elif button == "double":
        pyautogui.doubleClick(button="left")
    elif button == "down":
        pyautogui.mouseDown(button="left")
    elif button == "up":
        pyautogui.mouseUp(button="left")
    elif button == "scroll":
        clicks = int(round(dy))
        if clicks != 0:
            pyautogui.scroll(clicks)


def handle_tap_screen(
    x_norm: float,
    y_norm: float,
    monitor_rect: dict | None = None,
    double: bool = False,
) -> None:
    """Click (or double-click) at normalized (0..1) coordinates on the primary monitor."""
    x_clamped = max(0.0, min(1.0, float(x_norm)))
    y_clamped = max(0.0, min(1.0, float(y_norm)))

    if monitor_rect:
        target_x = int(monitor_rect["left"] + x_clamped * monitor_rect["width"])
        target_y = int(monitor_rect["top"] + y_clamped * monitor_rect["height"])
    else:
        screen_w, screen_h = pyautogui.size()
        target_x = int(x_clamped * screen_w)
        target_y = int(y_clamped * screen_h)

    if double:
        pyautogui.doubleClick(x=target_x, y=target_y, button="left")
    else:
        pyautogui.click(x=target_x, y=target_y, button="left")


def handle_keyboard_type(text: str) -> None:
    """Type arbitrary text string."""
    if text:
        pyautogui.write(text, interval=0.01)


def handle_keyboard_key(key: str) -> None:
    """Press special keys or hotkey combinations."""
    k = (key or "").strip().lower()
    hotkey_map = {
        "ctrl+c": ("ctrl", "c") if SYSTEM_OS != "Darwin" else ("command", "c"),
        "ctrl+v": ("ctrl", "v") if SYSTEM_OS != "Darwin" else ("command", "v"),
        "ctrl+x": ("ctrl", "x") if SYSTEM_OS != "Darwin" else ("command", "x"),
        "ctrl+z": ("ctrl", "z") if SYSTEM_OS != "Darwin" else ("command", "z"),
        "ctrl+a": ("ctrl", "a") if SYSTEM_OS != "Darwin" else ("command", "a"),
        "alt+tab": ("alt", "tab") if SYSTEM_OS != "Darwin" else ("command", "tab"),
        "alt+f4": ("alt", "f4"),
    }
    if k in hotkey_map:
        pyautogui.hotkey(*hotkey_map[k])
        return

    single_map = {
        "enter": "enter",
        "backspace": "backspace",
        "tab": "tab",
        "esc": "esc",
        "win": "win" if SYSTEM_OS == "Windows" else "command",
        "ctrl": "ctrl",
        "alt": "alt",
        "space": "space",
        "up": "up",
        "down": "down",
        "left": "left",
        "right": "right",
    }
    if k in single_map:
        pyautogui.press(single_map[k])


def handle_system_action(action: str) -> None:
    """Execute system-level power or volume actions."""
    act = (action or "").strip().lower()

    if act == "volume_up":
        pyautogui.press("volumeup")
    elif act == "volume_down":
        pyautogui.press("volumedown")
    elif act == "mute":
        pyautogui.press("volumemute")
    elif act == "lock":
        if SYSTEM_OS == "Windows":
            subprocess.run(["rundll32.exe", "user32.dll,LockWorkStation"], check=False)
        elif SYSTEM_OS == "Darwin":
            subprocess.run(["pmset", "displaysleepnow"], check=False)
    elif act == "sleep":
        if SYSTEM_OS == "Windows":
            subprocess.run(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"], check=False)
        elif SYSTEM_OS == "Darwin":
            subprocess.run(["pmset", "sleepnow"], check=False)
