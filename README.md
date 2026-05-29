# DD TranslateTools

Darkest Dungeon の `localization/*.xml` を扱うためのツールです。

主に `translateEditor` を使って、翻訳の読み込み・比較・編集・補助処理を行います。

## できること

- source / target XML の比較
- target XML の直接編集
- 不足キー挿入
- ルール置換
- 機械翻訳
- AutoCp / loc2 補助
- TSV / TMX 出力

## 起動方法

リポジトリ直下で次のどちらかを使います。

- `start_translate_tools.bat`
- `start_translate_helper.bat`

## translateEditor の使い方

### 読み込みモード

- `個別`
  - 指定した `target XML / source XML` の組だけを読み込みます。
- `全XML`
  - source / target 両方の `localization` 直下 XML を全件対象にします。
  - 同名 XML はそのまま対応付けます。
  - source 側にしか無い XML は `missing_target` として表示されます。
  - target 側にしか無い XML は `missing_source` として表示されます。

### 保存

- `Ctrl+S`
  - 編集保存
- `Ctrl+Shift+S`
  - 別名保存
- 未保存のまま再読込 / 作業スペース切替 / 終了をすると、
  `保存 / 保存せず続行 / キャンセル` の確認が出ます。

### 不足キー挿入

- `missing_target` 行を target XML に追加できます。
- 追加時の target 初期値には、
  source 側の原語テキストがそのまま入ります。

## 主なショートカット

- `F1` ヘルプ
- `F5` translateEditor フォルダ再読込
- `F6` compare 実行
- `F7` AutoCp 実行
- `F8` TSV / TMX 出力
- `Alt+M` 現在行を機械翻訳
- `Alt+G` 現在行を Google 翻訳で開く
- `Ctrl+Shift+M` 全対象を機械翻訳
