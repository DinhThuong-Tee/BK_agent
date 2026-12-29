"""Microsoft Office, when it is on this computer (docs/computer_files.md «Xem trước»): a Word, PowerPoint or Excel file as a
PDF, so its pages are shown as Office shows them, and a file of an old format (.doc, .ppt, .xls) as one of now.

A hidden Office of its own opens a copy in a temporary folder, for reading, with macros and links to other files off. Office
is driven by Windows PowerShell, which every Windows has; the paths go to it as environment variables, never as part of the
script. Without Office, or when it does not answer, the caller shows the text instead."""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from app.core.documents.ooxml import Unreadable

logger = logging.getLogger(__name__)
SECONDS = 75
REST = 600  # after Office failed to answer, do not make the student wait for it again for this long
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MODERN = {".doc": ".docx", ".ppt": ".pptx", ".xls": ".xlsx"}
_PROGRAMS = {".docx": "Word", ".doc": "Word", ".pptx": "PowerPoint", ".ppt": "PowerPoint", ".xlsx": "Excel", ".xls": "Excel"}
_FORMATS = {("Word", ".docx"): 16, ("PowerPoint", ".pptx"): 24, ("Excel", ".xlsx"): 51}
MISSING = "Máy này không có Microsoft {program}, nên app không {doing}."
_one = threading.Lock()  # one Office at a time: PowerPoint has only one, and the computer is the student's
_failed: dict[str, float] = {}

_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$in = $env:BK_IN; $out = $env:BK_OUT; $format = [int]$env:BK_FORMAT
$app = New-Object -ComObject "$($env:BK_PROGRAM).Application"
try {
  try { $app.AutomationSecurity = 3 } catch {}
  switch ($env:BK_PROGRAM) {
    'Word' {
      $app.Visible = $false; $app.DisplayAlerts = 0
      $app.Options.UpdateLinksAtOpen = $false
      $doc = $app.Documents.Open($in, $false, $true, $false, 'x', 'x', $false, 'x', 'x')
      if ($format) { $doc.SaveAs2($out, $format) } else { $doc.ExportAsFixedFormat($out, 17) }
      $doc.Close([ref]0)
    }
    'Excel' {
      $app.Visible = $false; $app.DisplayAlerts = $false; $app.AskToUpdateLinks = $false; $app.EnableEvents = $false
      $doc = $app.Workbooks.Open($in, 0, $true, 5, 'x', 'x', $true)
      $app.CalculateFull()
      if ($format) { $doc.SaveAs($out, $format) } else { $doc.ExportAsFixedFormat(0, $out) }
      $doc.Close($false)
    }
    'PowerPoint' {
      $app.DisplayAlerts = 1
      $doc = $app.Presentations.Open($in, -1, 0, 0)
      if ($format) { $doc.SaveAs($out, $format) } else { $doc.SaveAs($out, 32) }
      $doc.Close()
    }
  }
} finally {
  if ($env:BK_PROGRAM -eq 'PowerPoint') { if ($app.Presentations.Count -eq 0) { $app.Quit() } }
  elseif ($env:BK_PROGRAM -eq 'Word') { $app.Quit([ref]0) } else { $app.Quit() }
  [void][Runtime.InteropServices.Marshal]::ReleaseComObject($app)
}
"""
# After no answer: the Office this module started, never one the student has open. It began after we did, was started by a
# program ("-Embedding", "/automation") and has no window.
_END = r"""
$since = [DateTimeOffset]::FromUnixTimeSeconds([long]$env:BK_SINCE).LocalDateTime
Get-CimInstance Win32_Process -Filter "Name='$($env:BK_EXE)'" | Where-Object {
  $_.CreationDate -ge $since -and $_.CommandLine -match '(?i)[-/](embedding|automation)' -and (Get-Process -Id $_.ProcessId).MainWindowHandle -eq 0
} | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
"""
_EXE = {"Word": "WINWORD.EXE", "Excel": "EXCEL.EXE", "PowerPoint": "POWERPNT.EXE"}


def _installed(program: str) -> bool:
    if sys.platform != "win32":
        return False
    import winreg

    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, rf"{program}.Application\CLSID"))
        return True
    except OSError:
        return False


def available(suffix: str) -> bool:
    """Whether Office on this computer opens such a file, and did answer lately."""
    program = _PROGRAMS.get(suffix)
    return bool(program) and _installed(program) and time.monotonic() >= _failed.get(program, 0)


def _powershell(script: str, seconds: float, **values: str) -> subprocess.CompletedProcess:
    return subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], env={**os.environ, **values},
                          creationflags=NO_WINDOW, stdin=subprocess.DEVNULL, capture_output=True, timeout=seconds, check=False)


def _made(data: bytes, suffix: str, wanted: str) -> bytes:
    program = _PROGRAMS[suffix]
    if not available(suffix):
        raise Unreadable(MISSING.format(program=program, doing="mở được tệp này"))
    with _one, tempfile.TemporaryDirectory(prefix="bk-agent-", ignore_cleanup_errors=True) as folder:
        source, target = Path(folder) / f"tep{suffix}", Path(folder) / f"ket-qua{wanted}"
        source.write_bytes(data)
        since = int(time.time()) - 1
        try:
            done = _powershell(_SCRIPT, SECONDS, BK_IN=str(source), BK_OUT=str(target), BK_PROGRAM=program,
                               BK_FORMAT=str(_FORMATS.get((program, wanted), 0)))
        except subprocess.TimeoutExpired:
            logger.warning("%s did not answer in %s s", program, SECONDS)
            _failed[program] = time.monotonic() + REST
            try:
                _powershell(_END, 20, BK_SINCE=str(since), BK_EXE=_EXE[program])
            except (OSError, subprocess.SubprocessError):
                logger.warning("could not end the hidden %s", program, exc_info=True)
            raise Unreadable(f"Microsoft {program} trên máy không trả lời.") from None
        except OSError:
            raise Unreadable(f"Không gọi được Microsoft {program} trên máy.") from None
        if not target.is_file():
            logger.warning("%s made no file: %s", program, done.stderr.decode("utf-8", "replace")[:300])
            raise Unreadable(f"Microsoft {program} không mở được tệp này (có mật khẩu hoặc bị hỏng).")
        return target.read_bytes()


def as_pdf(data: bytes, suffix: str) -> bytes:
    return _made(data, suffix, ".pdf")


def modern(data: bytes, suffix: str) -> bytes:
    """A .doc, .ppt or .xls as a .docx, .pptx or .xlsx."""
    return _made(data, suffix, MODERN[suffix])
