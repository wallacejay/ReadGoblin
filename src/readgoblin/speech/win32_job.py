"""
Windows Win32 Job Object management for child process lifecycle protection.

Purpose:
    Ensures child processes (such as piper.exe) are unconditionally terminated by
    the Windows kernel if the parent ReadGoblin process exits abruptly, crashes,
    or is terminated via Windows Task Manager (End Process).
"""

from __future__ import annotations

import ctypes
import logging
import sys
from typing import Any

logger = logging.getLogger(__name__)

# Win32 Constants
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
JobObjectExtendedLimitInformation = 9


class IO_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("ReadOperationCount", ctypes.c_uint64),
        ("WriteOperationCount", ctypes.c_uint64),
        ("OtherOperationCount", ctypes.c_uint64),
        ("ReadTransferCount", ctypes.c_uint64),
        ("WriteTransferCount", ctypes.c_uint64),
        ("OtherTransferCount", ctypes.c_uint64),
    ]


class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", ctypes.c_uint32),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", ctypes.c_uint32),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", ctypes.c_uint32),
        ("SchedulingClass", ctypes.c_uint32),
    ]


class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
        ("IoInfo", IO_COUNTERS),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryLimit", ctypes.c_size_t),
        ("PeakJobMemoryLimit", ctypes.c_size_t),
    ]


_GLOBAL_JOB_HANDLE: Any = None


def get_or_create_kill_on_close_job() -> Any:
    """
    Get or create a global Windows Job Object configured to kill all assigned processes on close.

    Returns:
        Job handle or None on non-Windows platforms or Win32 errors.
    """
    global _GLOBAL_JOB_HANDLE
    if sys.platform != "win32":
        return None

    if _GLOBAL_JOB_HANDLE is not None:
        return _GLOBAL_JOB_HANDLE

    try:
        kernel32 = ctypes.windll.kernel32
        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            logger.warning(f"Failed to create Windows Job Object: error {kernel32.GetLastError()}")
            return None

        info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE

        res = kernel32.SetInformationJobObject(
            job,
            JobObjectExtendedLimitInformation,
            ctypes.byref(info),
            ctypes.sizeof(info),
        )
        if not res:
            logger.warning(f"Failed to set Job Object info: error {kernel32.GetLastError()}")
            kernel32.CloseHandle(job)
            return None

        _GLOBAL_JOB_HANDLE = job
        return _GLOBAL_JOB_HANDLE
    except (OSError, AttributeError, RuntimeError) as e:
        logger.warning(f"Error configuring Win32 Job Object: {e}")
        return None


def assign_process_to_job(proc_handle: Any) -> bool:
    """
    Assign a subprocess handle to the global kill-on-close Job Object.

    Args:
        proc_handle: Process handle from subprocess.Popen._handle.

    Returns:
        True if successfully assigned, False otherwise.
    """
    if sys.platform != "win32" or proc_handle is None:
        return False

    job = get_or_create_kill_on_close_job()
    if not job:
        return False

    try:
        kernel32 = ctypes.windll.kernel32
        res = kernel32.AssignProcessToJobObject(job, proc_handle)
        return bool(res)
    except (OSError, AttributeError, RuntimeError) as e:
        logger.debug(f"AssignProcessToJobObject error: {e}")
        return False
