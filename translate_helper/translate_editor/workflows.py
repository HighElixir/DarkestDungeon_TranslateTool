from __future__ import annotations

from typing import Dict, Optional

from ..gui.validators import validate_autocp_inputs
from ..operations import run_autocp_localization


def run_translate_editor_autocp(
    dd_root: str,
    translated_mod_dir: str,
    source_mod_dir: str,
    target_xml_path: str = "",
    source_xml_path: str = "",
    loc2_prefix: str = "",
    target_lang: str = "japanese",
    progress_cb=None,
    exe_timeout_sec: int = 180,
    keep_injected_colours: bool = True,
) -> Dict[str, str]:
    dd_root, translated_mod_dir, source_mod_dir = validate_autocp_inputs(
        dd_root=dd_root,
        translated_mod_dir=translated_mod_dir,
        source_mod_dir=source_mod_dir,
        target_xml_path=target_xml_path,
        source_xml_path=source_xml_path,
    )
    return run_autocp_localization(
        translated_mod_dir=translated_mod_dir,
        source_mod_dir=source_mod_dir,
        dd_root_dir=dd_root,
        loc2_prefix=loc2_prefix,
        target_lang=target_lang,
        progress_cb=progress_cb,
        exe_timeout_sec=exe_timeout_sec,
        keep_injected_colours=bool(keep_injected_colours),
    )
