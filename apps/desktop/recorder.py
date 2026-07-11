import subprocess
import os
import sys
import logging
import datetime
import time
from config import Config

logger = logging.getLogger("Nextlun.Recorder")

class FFmpegRecorder:
    def __init__(self):
        self._process = None
        self._is_recording = False
        self.last_output_file = ""

    @property
    def is_recording(self) -> bool:
        return self._is_recording

    def start(self, use_pip: bool = True) -> None:
        """
        Starts the FFmpeg recording subprocess.
        Automatically handles audio input and optional webcam PIP compositing.
        """
        if self._is_recording:
            return

        # Fail-Fast check for FFmpeg installation
        try:
            subprocess.run(["ffmpeg", "-version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except FileNotFoundError:
            raise RuntimeError("FFmpeg executable not found in system PATH. Ensure FFmpeg is installed.")

        # Create recordings folder and generate timestamped output path
        recordings_dir = os.path.join(os.getcwd(), "recordings")
        os.makedirs(recordings_dir, exist_ok=True)
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        self.last_output_file = os.path.join(recordings_dir, f"recording_{timestamp}.mp4")

        # Compile FFmpeg arguments
        cmd = self._build_ffmpeg_command(self.last_output_file, use_pip=use_pip, include_audio=True)
        
        logger.info("Executing FFmpeg recording command: %s", " ".join(cmd))
        
        try:
            self._process = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                bufsize=1,
                universal_newlines=True
            )
            
            # Brief wait to ensure the process did not instantly crash (e.g. missing audio device)
            time.sleep(0.8)
            if self._process.poll() is not None:
                # Capture the error output
                err_log = self._process.stderr.read()
                logger.warning("Recording with audio failed (might be missing mic). Error: %s", err_log.strip())
                logger.info("Attempting fail-safe fallback: Retrying recording in video-only mode...")
                
                # Retry command without audio input
                fallback_cmd = self._build_ffmpeg_command(self.last_output_file, use_pip=use_pip, include_audio=False)
                self._process = subprocess.Popen(
                    fallback_cmd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL
                )
                
            self._is_recording = True
            logger.info("Recording successfully started. Output path: %s", self.last_output_file)
            
        except Exception as e:
            self._is_recording = False
            self._process = None
            logger.error("Failed to start FFmpeg recording process: %s", e)
            raise RuntimeError(f"Failed to initiate FFmpeg recording: {e}")

    def _build_ffmpeg_command(self, output_path: str, use_pip: bool, include_audio: bool) -> list:
        cmd = ["ffmpeg", "-y"]
        
        # 1. Video Input (Desktop screen grab)
        if sys.platform == "win32":
            cmd += ["-f", "gdigrab", "-framerate", str(Config.FPS), "-i", "desktop"]
        elif sys.platform == "darwin":
            cmd += ["-f", "avfoundation", "-framerate", str(Config.FPS), "-i", "1"]
        else:
            cmd += ["-f", "x11grab", "-framerate", str(Config.FPS), "-i", ":0.0"]

        # 2. Optional Picture-in-Picture Webcam (from local avatar TCP server)
        if use_pip:
            cmd += [
                "-f", "rawvideo",
                "-pix_fmt", "bgr24",
                "-s", "320x240",
                "-i", "tcp://127.0.0.1:8888"
            ]

        # 3. Optional Audio Input (Default microphone)
        if include_audio:
            if sys.platform == "win32":
                cmd += ["-f", "dshow", "-i", "audio=default"]
            elif sys.platform == "darwin":
                cmd += ["-f", "avfoundation", "-i", ":0"]
            else:
                cmd += ["-f", "alsa", "-i", "default"]

        # 4. Filters & Mapping
        # Map video stream(s)
        if use_pip:
            # Overlays PIP (320x240) in bottom-right corner with 20px padding
            cmd += ["-filter_complex", "[0:v][1:v]overlay=W-w-20:H-h-20[out]", "-map", "[out]"]
            audio_index = "2" if include_audio else None
        else:
            cmd += ["-map", "0:v"]
            audio_index = "1" if include_audio else None

        # Map audio stream if active
        if include_audio and audio_index:
            cmd += ["-map", f"{audio_index}:a"]

        # 5. Output encoding parameters (Low overhead H.264 presets)
        cmd += [
            "-c:v", "libx264",
            "-preset", Config.PRESET,
            "-tune", "zerolatency",
            "-pix_fmt", "yuv420p"
        ]
        
        if include_audio:
            cmd += ["-c:a", "aac", "-b:a", "128k"]
            
        cmd.append(output_path)
        return cmd

    def stop(self) -> None:
        """
        Stops the capture process cleanly by sending 'q' to FFmpeg.
        """
        if not self._is_recording or not self._process:
            return

        logger.info("Stopping capture process safely...")
        try:
            # Send 'q' to stdin to write trailer and finalize mp4 container gracefully
            self._process.stdin.write("q\n")
            self._process.stdin.flush()
            self._process.wait(timeout=5.0)
        except subprocess.TimeoutExpired:
            logger.warning("FFmpeg did not shutdown in time. Forcing termination.")
            self._process.kill()
        except Exception as e:
            logger.error("Error finalizing FFmpeg process: %s", e)
            if self._process:
                self._process.kill()
        finally:
            self._process = None
            self._is_recording = False
            logger.info("Recording process stopped.")
