"""Поддержание активности RDP-сеанса небольшим движением курсора."""

import argparse
import ctypes
import random
import sys
import time
from ctypes import wintypes


DURATION = 8 * 60 * 60
IDLE_MIN = 30
IDLE_MAX = 110
CHECK_INTERVAL = 0.5
RETRY_INTERVAL = 5
SM_REMOTESESSION = 0x1000
RDP_WINDOW = "TscShellContainerClass"
RDP_INPUT_WINDOW = "IHWindowClass"
MOUSEEVENTF_MOVE = 0x0001
MOUSE_STEP = 2


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class INPUT(ctypes.Structure):
    # MOUSEINPUT имеет те же размер и выравнивание, что и union в Win32 INPUT.
    _fields_ = [("type", wintypes.DWORD), ("mi", MOUSEINPUT)]


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


class WindowsInput:
    def __init__(self):
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._get_tick_count = self._bind(kernel32.GetTickCount, wintypes.DWORD)
        self._get_last_input = self._bind(
            user32.GetLastInputInfo, wintypes.BOOL, ctypes.POINTER(LASTINPUTINFO)
        )
        self._send_input = self._bind(
            user32.SendInput, wintypes.UINT,
            wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int
        )
        self._get_foreground = self._bind(user32.GetForegroundWindow, wintypes.HWND)
        self._get_class = self._bind(
            user32.GetClassNameW, ctypes.c_int,
            wintypes.HWND, wintypes.LPWSTR, ctypes.c_int
        )
        self._get_cursor = self._bind(
            user32.GetCursorPos, wintypes.BOOL, ctypes.POINTER(wintypes.POINT)
        )
        self._window_at = self._bind(user32.WindowFromPoint, wintypes.HWND, wintypes.POINT)
        self._is_child = self._bind(
            user32.IsChild, wintypes.BOOL, wintypes.HWND, wintypes.HWND
        )
        self._monitor_at = self._bind(
            user32.MonitorFromPoint, wintypes.HMONITOR, wintypes.POINT, wintypes.DWORD
        )
        get_metric = self._bind(user32.GetSystemMetrics, ctypes.c_int, ctypes.c_int)
        self.remote_session = bool(get_metric(SM_REMOTESESSION))
        self._direction = 1

    @staticmethod
    def _bind(function, return_type, *argument_types):
        function.restype = return_type
        function.argtypes = argument_types
        return function

    def idle_seconds(self):
        info = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
        ctypes.set_last_error(0)
        if not self._get_last_input(ctypes.byref(info)):
            raise OSError(f"GetLastInputInfo: Win32={ctypes.get_last_error()}")
        # Оба счётчика 32-битные и обнуляются при переполнении.
        return ((self._get_tick_count() - info.dwTime) & 0xFFFFFFFF) / 1000.0

    def window_class(self, window):
        name = ctypes.create_unicode_buffer(256)
        if window:
            self._get_class(window, name, len(name))
        return name.value

    def move(self):
        foreground = self._get_foreground()
        if not self.remote_session and self.window_class(foreground) != RDP_WINDOW:
            return False, "Переключитесь в окно классического клиента RDP (mstsc)."

        cursor = wintypes.POINT()
        if not self._get_cursor(ctypes.byref(cursor)):
            return False, "Не удалось получить положение курсора."

        if self.remote_session:
            dx = self._step_on_monitor(cursor)
        else:
            dx = self._step_in_client(cursor, foreground)

        if dx == 0:
            return False, "Переместите курсор ближе к центру удалённого рабочего стола."
        if not self.remote_session and self._get_foreground() != foreground:
            return False, "Окно RDP потеряло фокус."

        event = INPUT(0, MOUSEINPUT(dx, 0, 0, MOUSEEVENTF_MOVE, 0, 0))
        ctypes.set_last_error(0)
        if self._send_input(1, ctypes.byref(event), ctypes.sizeof(event)) != 1:
            error = ctypes.get_last_error()
            detail = f"Win32={error}" if error else "Windows не указала причину"
            return False, f"SendInput не принял движение. {detail}."

        self._direction = -1 if dx > 0 else 1
        return True, ""

    def _step_on_monitor(self, cursor):
        for dx in (self._direction * MOUSE_STEP, -self._direction * MOUSE_STEP):
            if self._monitor_at(wintypes.POINT(cursor.x + dx, cursor.y), 0):
                return dx
        return 0

    def _step_in_client(self, cursor, foreground):
        window = self._window_at(cursor)
        if self.window_class(window) != RDP_INPUT_WINDOW:
            return 0
        if not self._is_child(foreground, window):
            return 0
        for dx in (self._direction * MOUSE_STEP, -self._direction * MOUSE_STEP):
            destination = wintypes.POINT(cursor.x + dx, cursor.y)
            if self._window_at(destination) == window:
                return dx
        return 0


def test_move(win_input):
    print("Через 5 секунд проверю одно движение мыши.", flush=True)
    if not win_input.remote_session:
        print("Переключитесь в mstsc и оставьте курсор внутри удалённого рабочего стола.")
    time.sleep(5)
    before = win_input.idle_seconds()
    moved, message = win_input.move()
    if not moved:
        print(message)
        return 1
    time.sleep(0.25)
    after = win_input.idle_seconds()
    print(f"SendInput принял движение. Простой в текущем сеансе: {before:.1f} → {after:.1f} с.")
    return 0


def run(win_input):
    deadline = time.monotonic() + DURATION
    next_attempt = 0
    idle_target = random.randint(IDLE_MIN, IDLE_MAX)
    last_status = ""
    moves = 0
    print("Старт на 8 часов. Ctrl+C для остановки.", flush=True)
    try:
        while (now := time.monotonic()) < deadline:
            idle = win_input.idle_seconds()
            wait = max(idle_target - idle, next_attempt - now)
            if wait > 0:
                time.sleep(min(CHECK_INTERVAL, wait, deadline - now))
                continue

            moved, message = win_input.move()
            if moved:
                moves += 1
                idle_target = random.randint(IDLE_MIN, IDLE_MAX)
                # Учитываем своё движение, даже если Windows не сбросит счётчик простоя.
                next_attempt = time.monotonic() + idle_target
                last_status = ""
                print(
                    f"{time.strftime('%H:%M:%S')} Простой {idle:.1f} с. "
                    f"Движение принято. Следующий интервал {idle_target} с.",
                    flush=True,
                )
            else:
                next_attempt = now + RETRY_INTERVAL
                if message != last_status:
                    print(message, flush=True)
                    last_status = message
    except KeyboardInterrupt:
        pass
    print(f"Стоп. Движений: {moves}.")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test", action="store_true", help="проверить одно движение")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.exit(1, "Скрипт работает в Windows.\n")
    win_input = WindowsInput()
    mode = "внутри удалённого сеанса" if win_input.remote_session else "локальный mstsc"
    print(f"Режим: {mode}.", flush=True)
    try:
        return test_move(win_input) if args.test else run(win_input)
    except OSError as error:
        print(error, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
