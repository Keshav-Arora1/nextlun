import pytest
from apps.desktop.config import Config

def test_config_constants():
    """Verify that all configuration constants are defined, have correct types and sane values."""
    assert hasattr(Config, "FPS")
    assert isinstance(Config.FPS, int)
    assert 10 <= Config.FPS <= 120
    
    assert hasattr(Config, "PRESET")
    assert isinstance(Config.PRESET, str)
    assert Config.PRESET in ["ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow", "slower", "veryslow"]
    
    assert hasattr(Config, "WS_HOST")
    assert isinstance(Config.WS_HOST, str)
    assert len(Config.WS_HOST) > 0
    
    assert hasattr(Config, "WS_PORT")
    assert isinstance(Config.WS_PORT, int)
    assert 1024 <= Config.WS_PORT <= 65535
    
    assert hasattr(Config, "FONT_FAMILY")
    assert isinstance(Config.FONT_FAMILY, str)
    
    assert hasattr(Config, "FONT_SIZE")
    assert isinstance(Config.FONT_SIZE, int)
    assert Config.FONT_SIZE > 0
    
    assert hasattr(Config, "OVERLAY_COLOR")
    assert isinstance(Config.OVERLAY_COLOR, str)
    assert Config.OVERLAY_COLOR.startswith("#")
    assert len(Config.OVERLAY_COLOR) in [4, 7, 9]
