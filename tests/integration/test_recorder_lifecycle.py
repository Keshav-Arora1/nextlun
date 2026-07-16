import pytest
import subprocess
from unittest.mock import MagicMock, patch
from apps.desktop.recorder import FFmpegRecorder

@patch("apps.desktop.recorder.subprocess.run")
@patch("apps.desktop.recorder.subprocess.Popen")
def test_recorder_start_and_stop(mock_popen, mock_run):
    """Verify that FFmpegRecorder starts the subprocess and stops it by writing 'q' to stdin."""
    # 1. Setup mock process
    mock_process = MagicMock()
    mock_process.poll.return_value = None  # Process is running
    mock_popen.return_value = mock_process
    
    recorder = FFmpegRecorder()
    assert recorder.is_recording is False
    
    # 2. Start recording
    recorder.start(use_pip=False)
    assert recorder.is_recording is True
    assert recorder._process == mock_process
    
    mock_popen.assert_called_once()
    cmd_args = mock_popen.call_args[0][0]
    assert cmd_args[0] == "ffmpeg"
    
    # 3. Stop recording
    # Stop should write 'q' to stdin to stop FFmpeg cleanly
    recorder.stop()
    assert recorder.is_recording is False
    assert recorder._process is None
    
    mock_process.stdin.write.assert_called_with("q\n")
    mock_process.stdin.flush.assert_called()
    mock_process.wait.assert_called_once()

@patch("apps.desktop.recorder.subprocess.run")
def test_recorder_ffmpeg_missing(mock_run):
    """Verify that if ffmpeg binary is missing, start() raises a RuntimeError gracefully."""
    mock_run.side_effect = FileNotFoundError("No such file or directory: 'ffmpeg'")
    
    recorder = FFmpegRecorder()
    with pytest.raises(RuntimeError) as exc_info:
        recorder.start(use_pip=False)
        
    assert "FFmpeg executable not found" in str(exc_info.value)
    assert recorder.is_recording is False
    assert recorder._process is None
