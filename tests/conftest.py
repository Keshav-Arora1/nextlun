import sys
import os
from unittest.mock import MagicMock, patch

# Mock keyboard module to prevent permission/import issues on Linux/CI
mock_keyboard = MagicMock()
sys.modules['keyboard'] = mock_keyboard

# Mock ctypes.windll on non-Windows platforms
import ctypes
from ctypes import wintypes
if not hasattr(ctypes, "WINFUNCTYPE"):
    ctypes.WINFUNCTYPE = ctypes.CFUNCTYPE

if not hasattr(ctypes, "windll"):
    class MockWindll:
        def __init__(self):
            # Create sub-mocks for the standard DLLs
            self.user32 = MagicMock()
            self.gdi32 = MagicMock()
            self.kernel32 = MagicMock()
            
            # Setup specific user32 return values to avoid crashes in standard operations
            self.user32.GetSystemMetrics.side_effect = lambda code: {
                76: 0,     # SM_XVIRTUALSCREEN
                77: 0,     # SM_YVIRTUALSCREEN
                78: 1920,  # SM_CXVIRTUALSCREEN
                79: 1080   # SM_CYVIRTUALSCREEN
            }.get(code, 0)
            
            # Setup GetDC and ReleaseDC mocks
            self.user32.GetDC.return_value = 123
            self.user32.ReleaseDC.return_value = 1
            
            # Setup GetDeviceCaps to return 96 DPI (DPI scale = 1.0)
            self.gdi32.GetDeviceCaps.side_effect = lambda hdc, index: 96 if index == 88 else 0
            
            # Setup handle returning functions
            self.gdi32.CreateCompatibleDC.return_value = 456
            self.gdi32.CreateDIBSection.return_value = 789
            self.gdi32.SelectObject.return_value = 101112
            
        def __getattr__(self, name):
            return MagicMock()
            
    ctypes.windll = MockWindll()

# Ensure apps directory is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "apps")))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "apps", "desktop")))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Inject Win32 structures and mock objects to allow overlays.py and win_api.py
# to function properly under Windows-simulation tests on Linux
import apps.desktop.overlays as overlays
import apps.desktop.win_api as win_api

# Inject user32/gdi32/kernel32
overlays.user32 = ctypes.windll.user32
overlays.gdi32 = ctypes.windll.gdi32
win_api.user32 = ctypes.windll.user32

# Inject Win32 constants
overlays.WH_KEYBOARD_LL = 13
overlays.WH_MOUSE_LL = 14

# Inject Win32 ctypes structures
class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]
class SIZE(ctypes.Structure):
    _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]
class RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG)
    ]
class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_byte),
        ("BlendFlags", ctypes.c_byte),
        ("SourceConstantAlpha", ctypes.c_byte),
        ("AlphaFormat", ctypes.c_byte)
    ]
class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD)
    ]
class BITMAPINFO(ctypes.Structure):
    _fields_ = [
        ("bmiHeader", BITMAPINFOHEADER),
        ("bmiColors", wintypes.DWORD * 3)
    ]
class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG))
    ]
class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG))
    ]
class WINDOWPLACEMENT(ctypes.Structure):
    _fields_ = [
        ("length", wintypes.UINT),
        ("flags", wintypes.UINT),
        ("showCmd", wintypes.UINT),
        ("ptMinPosition", POINT),
        ("ptMaxPosition", POINT),
        ("rcNormalPosition", RECT)
    ]

# Inject structs
overlays.POINT = POINT
overlays.SIZE = SIZE
overlays.RECT = RECT
overlays.BLENDFUNCTION = BLENDFUNCTION
overlays.BITMAPINFOHEADER = BITMAPINFOHEADER
overlays.BITMAPINFO = BITMAPINFO
overlays.KBDLLHOOKSTRUCT = KBDLLHOOKSTRUCT
overlays.MSLLHOOKSTRUCT = MSLLHOOKSTRUCT
overlays.WINDOWPLACEMENT = WINDOWPLACEMENT

# Inject HOOKPROC and WNDENUMPROC callbacks
overlays.HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
overlays.WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

import pytest

@pytest.fixture
def patch_win32_platform():
    """Fixture to temporarily simulate running on Windows."""
    with patch("sys.platform", "win32"):
        yield

@pytest.fixture
def mock_user32():
    return ctypes.windll.user32

@pytest.fixture
def mock_gdi32():
    return ctypes.windll.gdi32

@pytest.fixture
def mock_kernel32():
    return ctypes.windll.kernel32
