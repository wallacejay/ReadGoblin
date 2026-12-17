"""
Low-level audio device, system playback volume, and speech loudness normalization utilities.

Provides:
- Immediate, thread-safe volume scaling via the Windows Multimedia API (winmm).
- Unified speech loudness normalization (active RMS gating, target loudness, true-peak limiting)
  to ensure all voices (Piper, Sherpa, SAPI, and user-provided custom models) sound equally balanced.
"""

from __future__ import annotations

import ctypes
import io
import sys
import threading
import wave

import numpy as np

# Thread-local storage for WASAPI audio session interfaces on Windows
_tls = threading.local()
_wasapi_supported: bool | None = None


def _get_wasapi_volume_interface():
    """
    Lazily initialize and return the WASAPI ISimpleAudioVolume interface for the current thread.

    Operates strictly within the process's own isolated audio session in the Windows Audio
    Mixer — never touches endpoint master volume or other applications.
    """
    global _wasapi_supported
    if sys.platform != "win32":
        _wasapi_supported = False
        return None

    if hasattr(_tls, "vol") and _tls.vol is not None:
        return _tls.vol

    try:
        import comtypes
        from comtypes import CLSCTX_INPROC_SERVER, GUID

        try:
            ctypes.windll.ole32.CoInitialize(None)
        except Exception:
            pass

        CLSID_MMDeviceEnumerator = GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}")
        IID_IMMDeviceEnumerator = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
        IID_IMMDevice = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
        IID_IAudioSessionManager = GUID("{BFA971F1-4D5E-40BB-935E-967039BFBEE4}")
        IID_ISimpleAudioVolume = GUID("{87CE5498-68D6-44E5-AC21-9E21270CE507}")

        class IMMDevice(comtypes.IUnknown):
            _iid_ = IID_IMMDevice

        class IMMDeviceEnumerator(comtypes.IUnknown):
            _iid_ = IID_IMMDeviceEnumerator

        class ISimpleAudioVolume(comtypes.IUnknown):
            _iid_ = IID_ISimpleAudioVolume

        class IAudioSessionManager(comtypes.IUnknown):
            _iid_ = IID_IAudioSessionManager

        IMMDeviceEnumerator._methods_ = [
            comtypes.COMMETHOD([], ctypes.HRESULT, "EnumAudioEndpoints"),
            comtypes.COMMETHOD(
                [],
                ctypes.HRESULT,
                "GetDefaultAudioEndpoint",
                (["in"], ctypes.c_int, "dataFlow"),
                (["in"], ctypes.c_int, "role"),
                (["out"], ctypes.POINTER(ctypes.POINTER(IMMDevice)), "ppEndpoint"),
            ),
        ]

        IMMDevice._methods_ = [
            comtypes.COMMETHOD(
                [],
                ctypes.HRESULT,
                "Activate",
                (["in"], ctypes.POINTER(GUID), "iid"),
                (["in"], ctypes.c_uint, "dwClsCtx"),
                (["in"], ctypes.c_void_p, "pActivationParams"),
                (["out"], ctypes.POINTER(ctypes.POINTER(comtypes.IUnknown)), "ppInterface"),
            )
        ]

        IAudioSessionManager._methods_ = [
            comtypes.COMMETHOD([], ctypes.HRESULT, "GetAudioSessionControl"),
            comtypes.COMMETHOD(
                [],
                ctypes.HRESULT,
                "GetSimpleAudioVolume",
                (["in"], ctypes.POINTER(GUID), "AudioSessionGuid"),
                (["in"], ctypes.c_uint, "StreamFlags"),
                (["out"], ctypes.POINTER(ctypes.POINTER(ISimpleAudioVolume)), "AudioVolume"),
            ),
        ]

        ISimpleAudioVolume._methods_ = [
            comtypes.COMMETHOD(
                [],
                ctypes.HRESULT,
                "SetMasterVolume",
                (["in"], ctypes.c_float, "fLevel"),
                (["in"], ctypes.POINTER(GUID), "EventContext"),
            ),
            comtypes.COMMETHOD(
                [],
                ctypes.HRESULT,
                "GetMasterVolume",
                (["out"], ctypes.POINTER(ctypes.c_float), "pfLevel"),
            ),
            comtypes.COMMETHOD(
                [],
                ctypes.HRESULT,
                "SetMute",
                (["in"], ctypes.c_bool, "bMute"),
                (["in"], ctypes.POINTER(GUID), "EventContext"),
            ),
            comtypes.COMMETHOD(
                [],
                ctypes.HRESULT,
                "GetMute",
                (["out"], ctypes.POINTER(ctypes.c_bool), "pbMute"),
            ),
        ]

        enum = comtypes.CoCreateInstance(
            CLSID_MMDeviceEnumerator,
            interface=IMMDeviceEnumerator,
            clsctx=CLSCTX_INPROC_SERVER,
        )
        endpoint = enum.GetDefaultAudioEndpoint(0, 1)  # eRender=0, eMultimedia=1
        mgr_unk = endpoint.Activate(ctypes.byref(IID_IAudioSessionManager), CLSCTX_INPROC_SERVER, None)
        mgr = mgr_unk.QueryInterface(IAudioSessionManager)
        _tls.vol = mgr.GetSimpleAudioVolume(None, 0)
        _wasapi_supported = True
        return _tls.vol
    except Exception:
        _tls.vol = None
        _wasapi_supported = False
        return None


def is_process_volume_supported() -> bool:
    """
    Check if real-time process audio session volume is supported by the current OS environment.

    Returns:
        True on Windows when WASAPI ISimpleAudioVolume is available; False on other platforms and
        whenever volume falls back to digital PCM sample scaling.
    """
    global _wasapi_supported
    if sys.platform == "win32":
        if _wasapi_supported is None:
            _get_wasapi_volume_interface()
        return bool(_wasapi_supported)
    return False


def set_process_audio_volume(volume: float) -> bool:
    """
    Adjust the process's playback volume in real-time without altering system master volume.

    Purpose:
        Applies instantaneous volume changes to active playback buffers without waiting
        for sentence boundaries. Controls the dedicated audio session of ReadGoblin
        isolated from all other system applications (e.g. Spotify, YouTube).

    Args:
        volume: Float gain from 0.0 (silent) to 1.0 (full scale).

    Returns:
        True if volume was successfully set via audio session API, False otherwise.
    """
    vol = max(0.0, min(1.0, float(volume)))
    if sys.platform == "win32":
        try:
            vol_interface = _get_wasapi_volume_interface()
            if vol_interface is not None:
                vol_interface.SetMasterVolume(vol, None)
                return True
        except Exception:
            _tls.vol = None
            try:
                vol_interface = _get_wasapi_volume_interface()
                if vol_interface is not None:
                    vol_interface.SetMasterVolume(vol, None)
                    return True
            except Exception:
                pass
    return False


def get_process_audio_volume() -> float:
    """
    Retrieve current process playback volume level (0.0 to 1.0).

    Returns:
        Float volume level, or 1.0 if unsupported.
    """
    if sys.platform == "win32":
        try:
            vol_interface = _get_wasapi_volume_interface()
            if vol_interface is not None:
                return float(vol_interface.GetMasterVolume())
        except Exception:
            pass
    return 1.0


def set_system_playback_volume(volume: float) -> None:
    """
    Set process playback volume (backward-compatibility alias).

    Args:
        volume: Float gain from 0.0 to 1.0.
    """
    set_process_audio_volume(volume)


def restore_playback_volume() -> None:
    """
    Restore process audio output volume to 100%.

    Purpose:
        Clean-up helper invoked on application shutdown, ensuring the process
        audio session remains unattenuated for future runs.
    """
    set_process_audio_volume(1.0)


def normalize_speech_samples(
    samples: np.ndarray,
    target_rms: float = 0.145,
    max_peak: float = 0.92,
) -> np.ndarray:
    """
    Normalize speech audio samples to a consistent perceived loudness.

    Purpose:
        Equalizes speech loudness across all neural and system voices (including
        unknown custom models dropped in by users). Employs active speech gating
        to discard non-speech pauses from RMS calculation, computes ideal linear gain,
        and applies true-peak headroom limiting to prevent digital clipping.

    Args:
        samples: 1D NumPy array of audio samples (float32, nominally in [-1.0, 1.0]).
        target_rms: Desired active-speech RMS level (default: 0.145 ~ -16.8 dBFS).
        max_peak: Maximum allowed true-peak amplitude (default: 0.92 ~ -0.7 dBFS).

    Returns:
        Loudness-normalized float32 NumPy array.
    """
    if len(samples) == 0:
        return samples

    if samples.dtype != np.float32:
        samples = samples.astype(np.float32)

    abs_samples = np.abs(samples)
    current_peak = float(np.max(abs_samples))
    if current_peak < 1e-4:
        return samples  # Digital silence or near-zero signal

    # Active speech gating: gate out frames with energy < 5% of peak or < 0.005
    silence_thresh = max(0.005, current_peak * 0.05)
    active_mask = abs_samples > silence_thresh
    active_samples = samples[active_mask]

    if len(active_samples) > 10:
        active_rms = float(np.sqrt(np.mean(active_samples**2)))
    else:
        active_rms = float(np.sqrt(np.mean(samples**2)))

    if active_rms < 1e-4:
        return samples

    desired_gain = target_rms / active_rms
    # Clamp gain within [-14 dB, +18 dB] (0.20x to 8.0x) to prevent noise boost
    clamped_gain = max(0.20, min(8.0, desired_gain))

    scaled = samples * clamped_gain
    new_peak = float(np.max(np.abs(scaled)))
    if new_peak > max_peak:
        scaled = scaled * (max_peak / new_peak)

    return scaled.astype(np.float32)


def normalize_speech_audio(
    wav_bytes: bytes,
    target_rms: float = 0.145,
    max_peak: float = 0.92,
) -> bytes:
    """
    Normalize 16-bit PCM WAV audio bytes to target perceived speech loudness.

    Purpose:
        Direct drop-in normalizer for speech synthesizers (Piper, Sherpa, pyttsx3).
        Decodes WAV frames, applies active-speech loudness normalization and anti-clipping
        peak limiting, and re-encodes into compliant 16-bit PCM WAV bytes.

    Args:
        wav_bytes: Input WAV binary data.
        target_rms: Desired active speech RMS level.
        max_peak: Maximum peak ceiling.

    Returns:
        Normalized WAV bytes. Returns original bytes if input is invalid or empty.
    """
    if not wav_bytes or len(wav_bytes) < 44 or not wav_bytes.startswith(b"RIFF"):
        return wav_bytes

    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as r:
            params = r.getparams()
            n_frames = r.getnframes()
            if n_frames == 0:
                return wav_bytes
            sampwidth = r.getsampwidth()
            frames = r.readframes(n_frames)

        if sampwidth == 2:
            raw_pcm = np.frombuffer(frames, dtype=np.int16)
            samples = raw_pcm.astype(np.float32) / 32768.0
        elif sampwidth == 4:
            raw_pcm = np.frombuffer(frames, dtype=np.int32)
            samples = raw_pcm.astype(np.float32) / 2147483648.0
        else:
            return wav_bytes

        norm_samples = normalize_speech_samples(samples, target_rms=target_rms, max_peak=max_peak)
        int16_samples = np.clip(norm_samples * 32767.0, -32768.0, 32767.0).astype(np.int16)

        out_io = io.BytesIO()
        with wave.open(out_io, "wb") as w:
            w.setparams(params)
            w.setsampwidth(2)  # Ensure standard 16-bit output
            w.writeframes(int16_samples.tobytes())
        return out_io.getvalue()
    except Exception:
        return wav_bytes


def scale_pcm_volume(wav_bytes: bytes, volume: float) -> bytes:
    """
    Scale volume gain of WAV audio data using high-performance vectorized NumPy processing.

    Purpose:
        Replaces deprecated and removed stdlib audioop.mul (removed in Python 3.13)
        with zero-overhead vectorized sample multiplication. Avoids slow pure-Python
        loops, scaling hundreds of thousands of audio samples in microseconds.

    Args:
        wav_bytes: Input binary WAV data.
        volume: Volume gain from 0.0 to 1.0 (clamped).

    Returns:
        Volume-scaled binary WAV data.
    """
    if not wav_bytes or len(wav_bytes) < 44 or not wav_bytes.startswith(b"RIFF"):
        return wav_bytes
    if volume >= 0.999:
        return wav_bytes
    vol = max(0.0, min(1.0, float(volume)))
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as r:
            params = r.getparams()
            frames = r.readframes(r.getnframes())
            sampwidth = r.getsampwidth()

        if sampwidth == 2:
            pcm = np.frombuffer(frames, dtype=np.int16)
            scaled = np.clip(pcm.astype(np.float32) * vol, -32768.0, 32767.0).astype(np.int16)
            scaled_frames = scaled.tobytes()
        elif sampwidth == 4:
            pcm = np.frombuffer(frames, dtype=np.int32)
            scaled = np.clip(pcm.astype(np.float64) * vol, -2147483648.0, 2147483647.0).astype(np.int32)
            scaled_frames = scaled.tobytes()
        else:
            return wav_bytes

        out_io = io.BytesIO()
        with wave.open(out_io, "wb") as w:
            w.setparams(params)
            w.writeframes(scaled_frames)
        return out_io.getvalue()
    except Exception:
        return wav_bytes
