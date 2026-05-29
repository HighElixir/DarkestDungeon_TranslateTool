from __future__ import annotations

from pathlib import Path
from typing import Callable, List, Tuple

from ..core.i18n import LocalizedError


class ValidationError(LocalizedError, ValueError):
    pass


def localize_validation_error(
    exc: Exception,
    translate: Callable[..., str],
) -> str:
    if isinstance(exc, LocalizedError):
        return translate(exc.key, default=exc.default, **exc.kwargs)
    return str(exc)


def infer_mod_dir_from_xml_path(xml_path: str) -> str:
    p = Path(xml_path).resolve()
    if p.suffix.lower() != ".xml":
        return ""
    if p.parent.name.lower() != "localization":
        return ""
    return str(p.parent.parent)


def infer_mod_dirs_if_empty(
    target_xml_path: str,
    source_xml_path: str,
    translated_mod_dir: str,
    source_mod_dir: str,
) -> Tuple[str, str]:
    translated_mod = translated_mod_dir.strip()
    source_mod = source_mod_dir.strip()

    if not translated_mod:
        translated_mod = infer_mod_dir_from_xml_path(target_xml_path.strip())
    if not source_mod:
        source_mod = infer_mod_dir_from_xml_path(source_xml_path.strip())
    return translated_mod, source_mod


def validate_common_inputs(
    target_file: str,
    target_lang: str,
    source_file: str,
    source_lang: str,
) -> Tuple[str, str, str, str]:
    tgt = target_file.strip()
    src = source_file.strip()
    tgt_lang = target_lang.strip()
    src_lang = source_lang.strip()

    if not tgt or not Path(tgt).exists():
        raise ValidationError(
            "target_file",
            default="target_file が未指定か、存在しないよ！",
        )
    if not src or not Path(src).exists():
        raise ValidationError(
            "source_file_missing_or_not_exists",
            default="source_file が未指定か、存在しないよ！",
        )
    if not tgt_lang:
        raise ValidationError(
            "target_lang_is_empty_alert",
            default="target_lang が空だよ！",
        )
    if not src_lang:
        raise ValidationError(
            "source_lang_please_set",
            default="source_lang を指定してね！",
        )

    return tgt, tgt_lang, src, src_lang


def validate_autocp_inputs(
    dd_root: str,
    translated_mod_dir: str,
    source_mod_dir: str,
    target_xml_path: str = "",
    source_xml_path: str = "",
) -> Tuple[str, str, str]:
    dd = dd_root.strip()
    translated_mod, source_mod = infer_mod_dirs_if_empty(
        target_xml_path, source_xml_path, translated_mod_dir, source_mod_dir
    )

    if not dd:
        raise ValidationError(
            "dd_dir_please_set",
            default="DDフォルダを指定してね！",
        )
    if not translated_mod:
        raise ValidationError(
            "translated_mod_dir_please_set",
            default="翻訳modフォルダを指定してね！",
        )
    if not source_mod:
        raise ValidationError(
            "source_mod_dir_please_set",
            default="元modフォルダを指定してね！",
        )

    dd_path = Path(dd)
    translated_path = Path(translated_mod)
    source_path = Path(source_mod)

    if not dd_path.exists():
        raise ValidationError(
            "dd_root_not_exists",
            default="DDフォルダが存在しないよ！\n{path}",
            path=dd,
        )
    if not translated_path.exists():
        raise ValidationError(
            "translated_mod_dir_not_exists",
            default="翻訳modフォルダが存在しないよ！\n{path}",
            path=translated_mod,
        )
    if not source_path.exists():
        raise ValidationError(
            "source_mod_dir_not_exists",
            default="元modフォルダが存在しないよ！\n{path}",
            path=source_mod,
        )

    return dd, translated_mod, source_mod


def validate_localization_xml_dir(mod_dir: str, label: str) -> Tuple[Path, List[Path]]:
    mod_path = Path(mod_dir.strip())
    if not mod_path.exists() or not mod_path.is_dir():
        raise ValidationError(
            "mod_dir_not_exists_or_not_directory",
            default="{label} が存在しないかフォルダではありません:\n{path}",
            label=label,
            path=mod_path,
        )

    loc_dir = mod_path / "localization"
    if not loc_dir.exists() or not loc_dir.is_dir():
        raise ValidationError(
            "localization_dir_not_found",
            default="{label} に localization フォルダがありません:\n{path}",
            label=label,
            path=loc_dir,
        )

    xml_files = sorted(loc_dir.glob("*.xml"))
    if not xml_files:
        raise ValidationError(
            "localization_xml_not_found",
            default="{label}/localization に XML がありません:\n{path}",
            label=label,
            path=loc_dir,
        )

    return loc_dir, xml_files
