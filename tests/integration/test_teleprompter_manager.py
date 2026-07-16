import pytest
import customtkinter as ctk
from apps.desktop.teleprompter import TeleprompterManager, TeleprompterOverlay

def test_teleprompter_manager_lifecycle():
    """Verify TeleprompterManager start, stop, script update, and active checking."""
    root = ctk.CTk()
    root.withdraw()
    
    manager = TeleprompterManager(root)
    assert manager.is_running() is False
    
    # 1. Set script
    script_text = "Slide 1\n--- slide ---\nSlide 2"
    manager.set_script(script_text)
    assert manager.current_text == script_text
    
    # 2. Start manager
    manager.start()
    assert manager.is_running() is True
    assert isinstance(manager.overlay, TeleprompterOverlay)
    
    # 3. Jump to slide
    manager.jump_to_slide(2)
    
    # 4. Stop manager
    manager.stop()
    assert manager.is_running() is False
    assert manager.overlay is None
    
    root.destroy()
