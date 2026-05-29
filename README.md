# DD TranslateHelper

Darkest Dungeon の `localization/*.xml` を扱うための補助ツールです。

いまの主用途は `translateEditor` です。

- source / target XML の比較
- target 直接編集
- 不足キー挿入
- ルール置換
- 機械翻訳
- AutoCp / loc2 補助
- TSV / TMX 出力

## 起動

リポジトリ直下で次のどちらかを使います。

- `start_translate_helper.bat`
- `python APP.py`

## translateEditor の基本

### 読み込みモード

- `個別`
  - 指定した `target XML / source XML` の組だけを読み込みます。
- `全XML`
  - source / target 両方の `localization` 直下 XML を全件対象にします。
  - 同名 XML はそのまま対応付けます。
  - source 側にしか無い XML は `missing_target` として見えます。
  - target 側にしか無い XML は `missing_source` として見えます。

### 保存

- `Ctrl+S`
  - 編集保存
- `Ctrl+Shift+S`
  - 別名保存
- 未保存のまま再読込 / 作業スペース切替 / アプリ終了をすると、
  `保存 / 保存せず続行 / キャンセル` を確認します。

### 不足キー挿入

- `missing_target` 行を target XML に追加できます。
- 追加時の target 初期値は空文字ではなく、
  **source 側の原語テキスト** をそのまま入れます。

## ショートカット

- `F1` ヘルプ
- `F5` translateEditor フォルダ再読込
- `F6` compare 実行
- `F7` AutoCp 実行
- `F8` TSV / TMX 出力
- `Alt+M` 現在行を機械翻訳
- `Alt+G` 現在行を Google 翻訳で開く
- `Ctrl+Shift+M` 全対象を機械翻訳

## テスト

例:

```powershell
python -m pytest -q
```

## 未実装メモ: file_pair_map.json

将来的に、`target` 側のファイル名を自由にしつつ、
どの `source` XML を対応元にするかを明示したい場合は
`file_pair_map.json` を入れる方針を想定しています。

最小仕様の案:

```json
{
  "ui_ja_custom.xml": "campaign_tutorial.xml",
  "buffs_custom.xml": "buffs.xml"
}
```

想定ルール:

1. `file_pair_map.json` があればそれを優先
2. 無ければ同名 XML で対応付け

この段階では **ID 単位の別名管理までは行わず**、
まずは `target XML 名 -> source XML 名` の対応だけを扱う予定です。
