"""Bounded retry of transient Windows file errors, with the detail kept for the launcher's log.

On Windows a virus scanner, the search indexer or a cloud-sync client can hold a freshly written file for a moment: renaming over it or
reading it fails with a sharing violation or an access error that goes away by itself.  The launcher's workers used to treat such an
error as final (a Host Load delivery abandoned, a recovery save lost).  ``retry`` runs one file operation a few times, only for those
errors, and records what it retried (error numbers, never a file name or save content); ``drain`` hands the records to the launcher's
log.  Anything else (a missing file, a refused path, a ValueError from a validation) is raised at once and unchanged: this module never
retries or masks an integrity failure.
"""
import errno
from collections import deque
import os
import time

# ERROR_ACCESS_DENIED (an open handle from a scanner or sync client), ERROR_SHARING_VIOLATION, ERROR_LOCK_VIOLATION.
WINERRORS = (5, 32, 33)
POSIX_ERRNOS = (errno.EAGAIN, errno.EBUSY, errno.EINTR)
# CPython opens a file on Windows with the C runtime's _wopen, which reports every failure through errno: a sharing violation (a scanner
# or sync client holding the file) arrives as PermissionError(errno=EACCES) with no winerror.  Where that is the form, it is transient too
# (bounded by the caller's attempts, so a real permission problem is still refused after the retries).  Never on POSIX.
WINDOWS = os.name == 'nt'
ATTEMPTS = 6
PAUSE = 0.05          # seconds, times the attempt number: about 0.75 s in all
EVENTS = deque(maxlen=64)


def transient(error):
    """True for an OSError that a short wait can cure (a Windows sharing, lock or access violation, or EAGAIN/EBUSY/EINTR)."""
    if not isinstance(error, OSError) or isinstance(error, (FileNotFoundError, NotADirectoryError, IsADirectoryError, FileExistsError)):
        return False
    winerror = getattr(error, 'winerror', None)
    if winerror is not None:
        return winerror in WINERRORS
    return error.errno in POSIX_ERRNOS or (WINDOWS and error.errno == errno.EACCES)


def describe(error):
    """The error's type, numbers and system message; never its file name (which can name a player's save)."""
    if isinstance(error, OSError):
        numbers = ''.join(f' {key}={value}' for key, value in (('winerror', getattr(error, 'winerror', None)), ('errno', error.errno))
                          if value is not None)
        return (type(error).__name__ + numbers + (': ' + str(error.strerror)[:160] if error.strerror else ''))[:240]
    return (type(error).__name__ + ': ' + str(error)[:200])[:240]


def drain():
    """The retry records since the last call, oldest first."""
    result = list(EVENTS)
    EVENTS.clear()
    return result


def retry(operation, action, *, attempts=ATTEMPTS, pause=PAUSE, sleep=None):
    """Return action(); run it again (up to ``attempts`` times in all) after a transient OSError, raising the last error unchanged.

    ``operation`` names what is being done (a fixed word, recorded with each retry)."""
    sleep = sleep or time.sleep
    for attempt in range(1, attempts + 1):
        try:
            result = action()
        except OSError as error:
            if not transient(error):
                raise
            EVENTS.append(dict(status='retrying-transient-io' if attempt < attempts else 'gave-up-transient-io', operation=operation,
                               detail=describe(error), attempt=attempt, attempts=attempts))
            if attempt == attempts:
                raise
            sleep(pause * attempt)
        else:
            if attempt > 1:
                EVENTS.append(dict(status='recovered-transient-io', operation=operation, attempt=attempt, attempts=attempts))
            return result
