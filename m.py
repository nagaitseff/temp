import ctypes, random, sys, time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001

class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

class _U(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT)]

class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]

class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

def idle_seconds():
    lii = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
    if not user32.GetLastInputInfo(ctypes.byref(lii)):
        return 0.0
    # dwTime — 32-битный счётчик, поэтому маска, а не прямое вычитание
    return ((kernel32.GetTickCount() - lii.dwTime) & 0xFFFFFFFF) / 1000.0

def jiggle():
    dx, dy = random.choice([(1,0),(-1,0),(0,1),(0,-1),(2,1),(-1,-2),(1,1)])
    inp = INPUT(type=INPUT_MOUSE, u=_U(mi=MOUSEINPUT(dx, dy, 0, MOUSEEVENTF_MOVE, 0, 0)))
    return user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

if "--test" in sys.argv:
    before = idle_seconds()
    n = jiggle()
    print(f"до: idle={before:.1f}s, SendInput вернул {n}, после: idle={idle_seconds():.1f}s")
    sys.exit(0)

DURATION   = 8 * 3600      # сколько работать
GAP_MIN    = 12            # минимальный интервал между движениями, сек
GAP_MAX    = 110           # максимальный — с запасом до 2 минут
IDLE_MIN   = 30            # двигать, только если вы сами молчите N секунд

start = time.monotonic()
deadline = start + DURATION
next_move = start + random.uniform(3, 15)
moves = 0

print(f"старт, до {time.strftime('%H:%M', time.localtime(time.time() + DURATION))}, Ctrl+C для выхода")
try:
    while True:
        now = time.monotonic()
        if now >= deadline:
            break
        if now >= next_move:
            idle = idle_seconds()
            if idle >= IDLE_MIN:
                n = jiggle()
                moves += 1
                print(f"{time.strftime('%H:%M:%S')} простой {idle:4.0f}с -> {n}")
            next_move = now + random.uniform(GAP_MIN, GAP_MAX)
        time.sleep(0.5)
except KeyboardInterrupt:
    pass

print(f"стоп. движений: {moves}, прошло {time.monotonic() - start:.0f}с")