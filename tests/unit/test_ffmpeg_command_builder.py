import sys
import pytest
from unittest.mock import patch
from apps.desktop.recorder import FFmpegRecorder

@pytest.mark.parametrize("platform, expected_video_input, expected_audio_input", [
    ("win32", ["-f", "gdigrab", "-i", "desktop"], ["-f", "dshow", "-i", "audio=default"]),
    ("darwin", ["-f", "avfoundation", "-i", "1"], ["-f", "avfoundation", "-i", ":0"]),
    ("linux", ["-f", "x11grab", "-i", ":0.0"], ["-f", "alsa", "-i", "default"]),
])
def test_ffmpeg_command_builder_basic(platform, expected_video_input, expected_audio_input):
    """Verify standard ffmpeg command builder on win32, mac, and linux."""
    with patch("sys.platform", platform):
        recorder = FFmpegRecorder()
        
        # Scenario 1: Basic screen recording without PIP, with audio
        cmd = recorder._build_ffmpeg_command("out.mp4", use_pip=False, include_audio=True)
        assert cmd[0] == "ffmpeg"
        
        # Check video input
        for val in expected_video_input:
            assert val in cmd
            
        # Check audio input
        for val in expected_audio_input:
            assert val in cmd
            
        # Check layout maps
        assert "-map" in cmd
        assert "0:v" in cmd
        assert "1:a" in cmd
        assert "out.mp4" == cmd[-1]

@pytest.mark.parametrize("platform", ["win32", "darwin", "linux"])
def test_ffmpeg_command_builder_pip_no_audio(platform):
    """Verify command builder with webcam PIP enabled but no audio."""
    with patch("sys.platform", platform):
        recorder = FFmpegRecorder()
        cmd = recorder._build_ffmpeg_command("out.mp4", use_pip=True, include_audio=False)
        
        # Check rawvideo TCP input is registered
        assert "-f" in cmd
        assert "rawvideo" in cmd
        assert "tcp://127.0.0.1:8888" in cmd
        
        # Check filter complex
        assert "-filter_complex" in cmd
        assert "[0:v][1:v]overlay=W-w-20:H-h-20[out]" in cmd
        assert "-map" in cmd
        assert "[out]" in cmd
        assert not any(":a" in x for x in cmd)
