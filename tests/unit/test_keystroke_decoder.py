import pytest
import time
from unittest.mock import MagicMock, patch
from apps.desktop.overlays import KeystrokeVisualizer

def test_keystroke_visualizer_decode_vk():
    """Verify decoding of virtual key codes into normal and shifted variants."""
    controller = MagicMock()
    vis = KeystrokeVisualizer(controller)
    
    # 1. Alphabet
    vis.shift_pressed = False
    assert vis.decode_vk(0x41) == "a"
    vis.shift_pressed = True
    assert vis.decode_vk(0x41) == "A"
    
    # 2. Numbers
    vis.shift_pressed = False
    assert vis.decode_vk(0x31) == "1"
    vis.shift_pressed = True
    assert vis.decode_vk(0x31) == "!"
    
    # 3. OEM keys
    vis.shift_pressed = False
    assert vis.decode_vk(0xBB) == "="
    vis.shift_pressed = True
    assert vis.decode_vk(0xBB) == "+"

def test_keystroke_visualizer_modifiers_and_compounds():
    """Verify state tracking of modifiers and generation of compound hotkeys (Ctrl+Shift+A)."""
    controller = MagicMock()
    vis = KeystrokeVisualizer(controller)
    
    # Press Ctrl
    vis.add_key(0x11, is_down=True)
    assert vis.ctrl_pressed is True
    
    # Press Shift
    vis.add_key(0x10, is_down=True)
    assert vis.shift_pressed is True
    
    # Press 'K'
    vis.add_key(0x4B, is_down=True)
    assert len(vis.buffer) == 1
    assert vis.buffer[0] == "[Ctrl+Shift+K]"
    
    # Release Ctrl
    vis.add_key(0x11, is_down=False)
    assert vis.ctrl_pressed is False
    
    # Press 'K' again (should only have Shift)
    vis.add_key(0x4B, is_down=True)
    assert len(vis.buffer) == 2
    assert vis.buffer[1] == "K"

def test_keystroke_visualizer_backspace_and_clearing():
    """Verify that Backspace pops the buffer and Esc/Enter clear it."""
    controller = MagicMock()
    vis = KeystrokeVisualizer(controller)
    
    # Add a, b, c
    vis.add_key(0x41, is_down=True)
    vis.add_key(0x42, is_down=True)
    vis.add_key(0x43, is_down=True)
    assert vis.buffer == ["a", "b", "c"]
    
    # Backspace (VK_BACK = 0x08)
    vis.add_key(0x08, is_down=True)
    assert vis.buffer == ["a", "b"]
    
    # Enter (VK_RETURN = 0x0D) -> clears
    vis.add_key(0x0D, is_down=True)
    assert vis.buffer == []

def test_keystroke_visualizer_max_buffer():
    """Verify that the buffer rolls over after exceeding max_buffer_size."""
    controller = MagicMock()
    vis = KeystrokeVisualizer(controller)
    vis.max_buffer_size = 3
    
    vis.add_key(0x31, is_down=True) # 1
    vis.add_key(0x32, is_down=True) # 2
    vis.add_key(0x33, is_down=True) # 3
    assert vis.buffer == ["1", "2", "3"]
    
    vis.add_key(0x34, is_down=True) # 4
    assert vis.buffer == ["2", "3", "4"]

@patch("sys.platform", "win32")
@patch("ctypes.windll.user32.GetForegroundWindow")
@patch("ctypes.windll.user32.GetWindowTextLengthW")
@patch("ctypes.windll.user32.GetWindowTextW")
def test_keystroke_visualizer_private_window(mock_get_text_w, mock_get_len_w, mock_get_fg, patch_win32_platform):
    """Verify that keystrokes are silently dropped when the teleprompter window has focus."""
    controller = MagicMock()
    controller.get_teleprompter_hwnd.return_value = 555
    
    # Foreground window is the teleprompter (hwnd = 555)
    mock_get_fg.return_value = 555
    
    vis = KeystrokeVisualizer(controller)
    vis.add_key(0x41, is_down=True) # press A
    
    assert len(vis.buffer) == 0, "Keystroke should be dropped when teleprompter has focus"
    
    # Foreground window is another window, but its title contains "Nextlun Teleprompter"
    mock_get_fg.return_value = 666
    title_str = "Nextlun Teleprompter window title"
    mock_get_len_w.return_value = len(title_str)
    
    # Setup unicode buffer value
    def mock_get_text_impl(hwnd, buf, size):
        buf.value = title_str
        return len(title_str)
    mock_get_text_w.side_effect = mock_get_text_impl
    
    vis.add_key(0x41, is_down=True)
    assert len(vis.buffer) == 0, "Keystroke should be dropped when window title matches Nextlun Teleprompter"
