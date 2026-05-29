from __future__ import annotations

import shutil
import subprocess
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from ...core.i18n import LocalizedError
from .fs_utils import clean_loc2_files, ensure_dir, is_workshop_path

ProgressCb = Optional[Callable[[int, int, str], None]]


def _unique_stash_path(stash_dir: Path, original_name: str) -> Path:
    base = stash_dir / f"{original_name}.{uuid.uuid4().hex}.autocp_bak"
    return base


def _project_root_dir() -> Path:
    # .../translate_helper/operations/autocp/runner.py -> repo root
    return Path(__file__).resolve().parents[3]


def _inject_resources_colours_to_source_mod(
    source_mod: Path,
    *,
    keep_injected_colours: bool,
) -> Tuple[Path, Optional[Path]]:
    src_colours = (_project_root_dir() / "resources" / "colours").resolve()
    if not src_colours.exists() or not src_colours.is_dir():
        raise LocalizedError(
            "autocp_resources_colours_not_found",
            default="resources/colours が見つかりません: {path}",
            path=src_colours,
        )

    dst_colours = (source_mod / "colours").resolve()
    if keep_injected_colours:
        shutil.copytree(src_colours, dst_colours, dirs_exist_ok=True)
        return dst_colours, None

    backup: Optional[Path] = None
    if dst_colours.exists():
        backup = (source_mod / f"colours.autocp_bak.{uuid.uuid4().hex}").resolve()
        dst_colours.rename(backup)
    shutil.copytree(src_colours, dst_colours)
    return dst_colours, backup


def _loc2_name_candidates(target_lang: str) -> List[str]:
    base = str(target_lang or "").strip()
    key = base.lower()
    aliases = {
        "japanese": ["japanese", "ja", "jp"],
        "ja": ["japanese", "ja", "jp"],
        "jp": ["japanese", "jp", "ja"],
        "english": ["english", "en"],
        "en": ["english", "en"],
        "french": ["french", "fr"],
        "fr": ["french", "fr"],
        "spanish": ["spanish", "es"],
        "es": ["spanish", "es"],
        "koreana": ["koreana", "ko", "kr", "korean"],
        "ko": ["koreana", "ko", "kr", "korean"],
        "kr": ["koreana", "kr", "ko", "korean"],
        "korean": ["koreana", "korean", "ko", "kr"],
        "tchinese": ["tchinese", "zh-tw", "zh_tw"],
        "zh-tw": ["tchinese", "zh-tw", "zh_tw"],
        "zh_tw": ["tchinese", "zh_tw", "zh-tw"],
        "schinese": ["schinese", "zh-cn", "zh_cn"],
        "zh-cn": ["schinese", "zh-cn", "zh_cn"],
        "zh_cn": ["schinese", "zh_cn", "zh-cn"],
    }
    names: List[str] = []
    for token in aliases.get(key, [base or "japanese", "japanese"]):
        t = str(token or "").strip()
        if not t:
            continue
        if not t.lower().endswith(".loc2"):
            t = f"{t}.loc2"
        if t not in names:
            names.append(t)
    return names


def _resolve_loc2_output_name(prefix: str, target_loc2_name: str) -> str:
    text = str(prefix or "").strip()
    target_name = str(target_loc2_name or "japanese.loc2").strip() or "japanese.loc2"
    if not target_name.lower().endswith(".loc2"):
        target_name = f"{target_name}.loc2"
    target_stem = Path(target_name).stem
    if not text:
        return target_name
    for ch in '\\/:*?"<>|':
        text = text.replace(ch, "_")
    text = text.strip()
    if not text:
        return target_name
    if text.lower().endswith(".loc2"):
        return text
    return f"{text}_{target_stem}.loc2"


class LocalizationTimeoutError(RuntimeError):
    def __init__(
        self,
        *,
        timeout_sec: int,
        cwd: Path,
        stdout: str,
        stderr: str,
        elapsed_sec: float,
    ) -> None:
        self.timeout_sec = int(timeout_sec)
        self.cwd = Path(cwd)
        self.stdout = stdout or ""
        self.stderr = stderr or ""
        self.elapsed_sec = float(elapsed_sec)
        super().__init__(
            "localization.exe timed out\n"
            f"timeout={self.timeout_sec}s\n"
            f"elapsed={self.elapsed_sec:.1f}s\n"
            f"cwd={self.cwd}"
        )


class LocalizationPromptWaitError(RuntimeError):
    def __init__(
        self,
        *,
        cwd: Path,
        stdout: str,
        stderr: str,
        elapsed_sec: float,
    ) -> None:
        self.cwd = Path(cwd)
        self.stdout = stdout or ""
        self.stderr = stderr or ""
        self.elapsed_sec = float(elapsed_sec)
        super().__init__(
            "localization.exe entered a prompt-wait state\n"
            f"elapsed={self.elapsed_sec:.1f}s\n"
            f"cwd={self.cwd}"
        )


def _read_timeout_stream(value) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    try:
        return value.decode("utf-8", errors="replace")
    except Exception:
        return str(value)


def _terminate_process_tree(proc: subprocess.Popen) -> None:
    """Best-effort kill for localization.exe and any spawned child process."""
    try:
        subprocess.run(
            ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except Exception:
        pass
    try:
        proc.kill()
    except Exception:
        pass


def _write_autocp_stream_logs(
    log_dir: Path,
    *,
    reason: str,
    stdout: str,
    stderr: str,
) -> Tuple[Path, Path]:
    log_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    token = uuid.uuid4().hex[:8]
    out_path = log_dir / f"autocp_{reason}_{stamp}_{token}_stdout.log"
    err_path = log_dir / f"autocp_{reason}_{stamp}_{token}_stderr.log"
    out_path.write_text(stdout or "", encoding="utf-8")
    err_path.write_text(stderr or "", encoding="utf-8")
    return out_path, err_path


def _contains_prompt_wait(text: str) -> bool:
    t = str(text or "").lower()
    if not t:
        return False
    needles = (
        "press any key",
        "\u4f55\u304b\u30ad\u30fc\u3092\u62bc\u3057\u3066\u304f\u3060\u3055\u3044",
        "\u7d9a\u884c\u3059\u308b\u306b\u306f\u4f55\u304b\u30ad\u30fc\u3092\u62bc\u3057\u3066\u304f\u3060\u3055\u3044",
        "enter \u3092\u62bc\u3057\u3066\u304f\u3060\u3055\u3044",
        "press enter",
    )
    return any(n in t for n in needles)


def _extract_error_hint(stdout: str, stderr: str, cwd: Path) -> Tuple[str, str, str]:
    blob = f"{stdout or ''}\n{stderr or ''}"
    lines = [ln.strip() for ln in blob.splitlines() if ln.strip()]
    first_error = ""
    for ln in lines:
        low = ln.lower()
        if ("error" in low) or ("failed" in low) or ("exception" in low) or ("line" in low):
            first_error = ln
            break
    if not first_error and lines:
        first_error = lines[0]

    hint_xml = ""
    hint_line = ""

    # absolute path first
    m_abs = re.search(r"([A-Za-z]:[\\/][^\r\n\"']+?\.xml)", blob, re.IGNORECASE)
    if m_abs:
        p = Path(m_abs.group(1)).resolve()
        if p.exists():
            hint_xml = str(p)

    # fallback: relative xml name in output
    if not hint_xml:
        for m_rel in re.finditer(r"([A-Za-z0-9_\-./\\ ]+?\.xml)", blob, re.IGNORECASE):
            raw = m_rel.group(1).strip().strip("\"'")
            if not raw:
                continue
            cand = Path(raw)
            if not cand.is_absolute():
                cand = (cwd / cand).resolve()
            if cand.exists():
                hint_xml = str(cand)
                break

    m_line = re.search(r"(?:line|\u884c)\s*[:=]?\s*(\d+)", blob, re.IGNORECASE)
    if not m_line:
        m_line = re.search(r"\((\d+)\)", blob)
    if m_line:
        hint_line = str(m_line.group(1))

    return first_error, hint_xml, hint_line


def _execute_localization(exe_path: Path, cwd: Path, timeout_sec: int) -> Tuple[int, str, str, float]:
    started = time.perf_counter()
    proc = subprocess.Popen(
        [str(exe_path)],
        cwd=str(cwd),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    out_chunks: List[str] = []
    err_chunks: List[str] = []
    wait_detected = False
    timed_out = False
    out_lock = threading.Lock()
    err_lock = threading.Lock()

    def _reader(stream, sink: List[str], lock: threading.Lock) -> None:
        try:
            while True:
                line = stream.readline()
                if line == "":
                    break
                with lock:
                    sink.append(line)
        except Exception:
            return

    t_out = threading.Thread(target=_reader, args=(proc.stdout, out_chunks, out_lock), daemon=True)
    t_err = threading.Thread(target=_reader, args=(proc.stderr, err_chunks, err_lock), daemon=True)
    t_out.start()
    t_err.start()

    # Some localization.exe builds wait for Enter on validation error. Send one upfront.
    try:
        if proc.stdin:
            proc.stdin.write("\n")
            proc.stdin.flush()
            proc.stdin.close()
    except Exception:
        pass

    while True:
        if proc.poll() is not None:
            break
        with out_lock:
            out_now = "".join(out_chunks[-20:])
        with err_lock:
            err_now = "".join(err_chunks[-20:])
        if _contains_prompt_wait(out_now) or _contains_prompt_wait(err_now):
            wait_detected = True
            _terminate_process_tree(proc)
            break
        elapsed = time.perf_counter() - started
        if elapsed >= timeout_sec:
            timed_out = True
            _terminate_process_tree(proc)
            break
        time.sleep(0.1)

    try:
        proc.wait(timeout=5)
    except Exception:
        _terminate_process_tree(proc)
    t_out.join(timeout=2)
    t_err.join(timeout=2)

    with out_lock:
        stdout = "".join(out_chunks)
    with err_lock:
        stderr = "".join(err_chunks)
    elapsed = time.perf_counter() - started

    if wait_detected:
        raise LocalizationPromptWaitError(
            cwd=cwd,
            stdout=stdout or "",
            stderr=stderr or "",
            elapsed_sec=elapsed,
        )
    if timed_out:
        raise LocalizationTimeoutError(
            timeout_sec=timeout_sec,
            cwd=cwd,
            stdout=stdout or "",
            stderr=stderr or "",
            elapsed_sec=elapsed,
        )
    return int(proc.returncode or 0), stdout or "", stderr or "", elapsed


def run_autocp_localization(
    translated_mod_dir: str,
    source_mod_dir: str,
    dd_root_dir: str,
    loc2_prefix: str = "",
    target_lang: str = "japanese",
    progress_cb: ProgressCb = None,
    exe_timeout_sec: int = 180,
    keep_injected_colours: bool = True,
) -> Dict[str, str]:
    run_started = time.perf_counter()
    translated_mod = Path(translated_mod_dir).resolve()
    source_mod = Path(source_mod_dir).resolve()
    dd_root = Path(dd_root_dir).resolve()

    ensure_dir(
        translated_mod,
        "translated_mod_dir_not_exists_or_not_directory",
        default="翻訳modフォルダが存在しないかフォルダではありません: {path}",
    )
    ensure_dir(
        source_mod,
        "source_mod_dir_not_exists_or_not_directory",
        default="元modフォルダが存在しないかフォルダではありません: {path}",
    )
    ensure_dir(
        dd_root,
        "dd_root_dir_not_exists_or_not_directory",
        default="DDフォルダが存在しないかフォルダではありません: {path}",
    )

    translated_loc = translated_mod / "localization"
    source_loc = source_mod / "localization"
    ensure_dir(
        translated_loc,
        "translated_mod_localization_dir_not_found",
        default="翻訳mod/localization が存在しないかフォルダではありません: {path}",
    )
    ensure_dir(
        source_loc,
        "source_mod_localization_dir_not_found",
        default="元mod/localization が存在しないかフォルダではありません: {path}",
    )

    exe_path = dd_root / "_windows" / "win32" / "localization.exe"
    if not exe_path.exists():
        raise LocalizedError(
            "autocp_localization_exe_not_found",
            default="localization.exe が見つかりません: {path}",
            path=exe_path,
        )

    steam_mode = is_workshop_path(source_mod)

    work_loc = translated_loc
    dst_loc = source_loc
    copied_xml_paths: List[Path] = []
    renamed_existing: List[Tuple[Path, Path]] = []
    stash_dir: Optional[Path] = None
    injected_colours_dir: Optional[Path] = None
    injected_colours_backup: Optional[Path] = None
    logs_dir = (translated_mod / "_autocp_logs").resolve()
    timeout_sec = int(exe_timeout_sec)
    if timeout_sec <= 0:
        raise LocalizedError(
            "autocp_exe_timeout_sec_min",
            default="exe_timeout_sec は1以上を指定してください: {value}",
            value=exe_timeout_sec,
        )

    def update_stage(done: int, total: int, message: str) -> None:
        if progress_cb:
            progress_cb(done, total, message)

    update_stage(1, 6, "AutoCp: input validation complete")

    try:
        if steam_mode:
            update_stage(2, 6, "AutoCp: copying resources/colours for workshop mode...")
            injected_colours_dir, injected_colours_backup = _inject_resources_colours_to_source_mod(
                source_mod,
                keep_injected_colours=bool(keep_injected_colours),
            )

        update_stage(3, 6, "AutoCp: copying XML...")
        xml_files = sorted(work_loc.glob("*.xml"))
        if not xml_files:
            raise LocalizedError(
                "translated_mod_localization_xml_not_found",
                default="翻訳mod/localization に XML がありません: {path}",
                path=work_loc,
            )

        for src in xml_files:
            dst = dst_loc / src.name
            existed = dst.exists()
            if existed:
                if stash_dir is None:
                    stash_dir = (dd_root / "mods" / "tmp_localization_work" / "_collision_stash").resolve()
                    stash_dir.mkdir(parents=True, exist_ok=True)
                bak = _unique_stash_path(stash_dir, dst.name)
                dst.rename(bak)
                renamed_existing.append((bak, dst))
            shutil.copy2(src, dst)
            copied_xml_paths.append(dst)

        update_stage(4, 6, f"AutoCp: running localization.exe... (timeout={timeout_sec}s)")
        try:
            rc, stdout, stderr, exe_elapsed = _execute_localization(
                exe_path=exe_path,
                cwd=dst_loc,
                timeout_sec=timeout_sec,
            )
        except LocalizationPromptWaitError as e:
            out_log, err_log = _write_autocp_stream_logs(
                logs_dir,
                reason="promptwait",
                stdout=e.stdout,
                stderr=e.stderr,
            )
            first_error, hint_xml, hint_line = _extract_error_hint(e.stdout, e.stderr, e.cwd)
            raise LocalizedError(
                "autocp_localization_prompt_wait",
                default="localization.exe が入力待ち状態になりました（XML不備の可能性）\nelapsed={elapsed}\ncwd={cwd}\nstdout_log={stdout_log}\nstderr_log={stderr_log}\nfirst_error={first_error}\nhint_xml={hint_xml}\nhint_line={hint_line}",
                elapsed=f"{e.elapsed_sec:.1f}s",
                cwd=e.cwd,
                stdout_log=out_log,
                stderr_log=err_log,
                first_error=first_error,
                hint_xml=hint_xml,
                hint_line=hint_line,
            ) from e
        except LocalizationTimeoutError as e:
            out_log, err_log = _write_autocp_stream_logs(
                logs_dir,
                reason="timeout",
                stdout=e.stdout,
                stderr=e.stderr,
            )
            first_error, hint_xml, hint_line = _extract_error_hint(e.stdout, e.stderr, e.cwd)
            raise LocalizedError(
                "autocp_localization_timeout",
                default="localization.exe がタイムアウトしました\ntimeout={timeout}\nelapsed={elapsed}\ncwd={cwd}\nstdout_log={stdout_log}\nstderr_log={stderr_log}\nfirst_error={first_error}\nhint_xml={hint_xml}\nhint_line={hint_line}",
                timeout=f"{e.timeout_sec}s",
                elapsed=f"{e.elapsed_sec:.1f}s",
                cwd=e.cwd,
                stdout_log=out_log,
                stderr_log=err_log,
                first_error=first_error,
                hint_xml=hint_xml,
                hint_line=hint_line,
            ) from e
        if rc != 0:
            out_log, err_log = _write_autocp_stream_logs(
                logs_dir,
                reason="failed",
                stdout=stdout,
                stderr=stderr,
            )
            first_error, hint_xml, hint_line = _extract_error_hint(stdout, stderr, dst_loc)
            raise LocalizedError(
                "autocp_localization_failed",
                default="localization.exe が失敗しました\nexit_code={exit_code}\nelapsed={elapsed}\nstdout_log={stdout_log}\nstderr_log={stderr_log}\nfirst_error={first_error}\nhint_xml={hint_xml}\nhint_line={hint_line}",
                exit_code=rc,
                elapsed=f"{exe_elapsed:.1f}s",
                stdout_log=out_log,
                stderr_log=err_log,
                first_error=first_error,
                hint_xml=hint_xml,
                hint_line=hint_line,
            )

        loc2_src = None
        resolved_loc2_name = ""
        for name in _loc2_name_candidates(target_lang):
            cand = dst_loc / name
            if cand.exists():
                loc2_src = cand
                resolved_loc2_name = name
                break
        if loc2_src is None:
            expected = ", ".join(_loc2_name_candidates(target_lang))
            raise LocalizedError(
                "autocp_target_loc2_not_generated",
                default="target向けloc2が生成されませんでした: {path}\ntarget_lang={target_lang}\ncandidates={candidates}",
                path=dst_loc,
                target_lang=target_lang,
                candidates=expected,
            )

        update_stage(5, 6, "AutoCp: copying results back to translated_mod...")
        loc2_dst = translated_loc / _resolve_loc2_output_name(loc2_prefix, resolved_loc2_name)
        shutil.copy2(loc2_src, loc2_dst)

        update_stage(6, 6, "AutoCp: cleaning up...")
        total_elapsed = time.perf_counter() - run_started
        return {
            "output_loc2": str(loc2_dst),
            "steam_mode": "1" if steam_mode else "0",
            "tmp_dir": "",
            "elapsed_sec": f"{total_elapsed:.3f}",
            "exe_elapsed_sec": f"{exe_elapsed:.3f}",
        }
    finally:
        try:
            for p in copied_xml_paths:
                if p.exists():
                    p.unlink()
            for bak, orig in renamed_existing:
                if bak.exists():
                    bak.rename(orig)
            if dst_loc.exists():
                clean_loc2_files(dst_loc)
            if stash_dir and stash_dir.exists():
                shutil.rmtree(stash_dir, ignore_errors=True)
            if steam_mode and not keep_injected_colours:
                if injected_colours_dir and injected_colours_dir.exists():
                    shutil.rmtree(injected_colours_dir, ignore_errors=True)
                if injected_colours_backup and injected_colours_backup.exists():
                    injected_colours_backup.rename(source_mod / "colours")
        except Exception:
            # Cleanup failure should not mask the primary execution error.
            pass
