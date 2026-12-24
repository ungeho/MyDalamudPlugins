# MyDalamudPlugins

ungeho が作った FINAL FANTASY XIV 用 [Dalamud](https://github.com/goatcorp/Dalamud) プラグインを、まとめて配布する共通リポジトリです。1つの URL を登録すれば、ここにあるすべてのプラグインを導入・更新できます。

```
https://raw.githubusercontent.com/ungeho/MyDalamudPlugins/master/pluginmaster.json
```

## 公開プラグイン

<!-- plugins:start -->
| | プラグイン | 説明 | 状態 | 開発・不具合報告 |
|---|---|---|---|---|
| <img src="icons/ActionLens.png" width="64" alt=""> | **ActionLens** | アクションの効果範囲・威力・使い分けを Tooltip に表示します。範囲プレビューと回復量シミュレーションの画面もあります。 | 公開中<br>0.2.1.0(API 15) | [リポジトリ](https://github.com/ungeho/ActionLens)<br>[不具合報告](https://github.com/ungeho/ActionLens/issues) |
| <img src="icons/SimpleLens.png" width="64" alt=""> | **SimpleLens** | アクションの Tooltip の説明文を、範囲の形・対象数の目安・コンボの順番のアイコンに置き換えます。Shift キーで公式の表示に戻ります。ActionLens が有効な間は自動で止まります。 | 公開中<br>0.2.0.0(API 15) | [リポジトリ](https://github.com/ungeho/SimpleLens)<br>[不具合報告](https://github.com/ungeho/SimpleLens/issues) |
<!-- plugins:end -->

「準備中」のプラグインは、上の URL を登録しても、まだ Dalamud の一覧に出ません。

## 導入方法

[XIVLauncher](https://goatcorp.github.io/) でゲームを起動し、Dalamud を使える状態で行います。

1. チャットで `/xlsettings` と入力し、「試験的機能」(Experimental)タブを開く。
2. 「カスタムプラグインリポジトリ」(Custom Plugin Repositories)の空欄に、上の URL を貼り付け、右の「+」を押す。
3. 有効になっていることを確かめ、右下の保存ボタンを押す。
4. `/xlplugins` を開き、プラグインの名前で検索してインストールする。

- **更新**: 新しい版は `/xlplugins` に出ます。
- **削除**: `/xlplugins` のインストール済みの一覧から、プラグインを無効にして削除します。URL の登録だけを消しても、プラグインは残ります。

カスタムリポジトリのプラグインは、Dalamud 公式の審査を受けていません。内容を確かめ、自分の判断で利用してください。

## 不具合報告・問い合わせ

各プラグインの不具合や要望は、上の表のリンクから、**そのプラグインのリポジトリの Issues** に送ってください。Dalamud や XIVLauncher の開発元には送らないでください。

報告には、プラグインのバージョン、行った操作、表示されたエラーを書いてください。ログや画像に、キャラクター名などの個人情報が入っていないか、送る前に確かめてください。

## 開発者向け

このリポジトリは配布情報だけを持ちます。ソースコード、ビルド、Release は、各プラグインのリポジトリで管理します。

| ファイル | 内容 | 編集 |
|---|---|---|
| `plugins.json` | 登録するプラグインの名前、開発リポジトリ、一覧の説明 | 手で編集する |
| `pluginmaster.json` | Dalamud が読む配布情報 | 自動生成 |
| `README.md` の一覧、`icons/` | 公開状態、バージョン、アイコン | 自動生成(準備中のアイコンだけ手で置く) |

バージョン、API レベル、説明、アイコンの URL などは、Release の zip に入ったマニフェストから写すので、ここには書きません。

**プラグインを追加する**

1. 開発リポジトリのマニフェストに、`RepoUrl`(その開発リポジトリ)と `IconUrl`(512×512 の PNG)を設定する。
2. `plugins.json` に1件加え、`icons/<InternalName>.png` を置き、`python scripts/pluginmaster.py readme` を実行する。Release を公開するまでは「準備中」になる。

**新しい版を配布する**

1. 開発リポジトリで、タグ `v<バージョン>` の Release に `latest.zip`(DalamudPackager の出力)を付けて公開する。
2. このリポジトリの Actions で「Update」を実行する。手元で `python scripts/pluginmaster.py update` を実行して commit してもよい。

更新では、公開済みの Release、zip の中身、タグとバージョン、`RepoUrl`、アイコンを確かめます。下書き、プレリリース、非公開のリポジトリは登録しません。古い版への置き換えや、同じ番号のままの内容の変更も拒否します。1つでも問題があれば、何も書き換えません。

検証は `python scripts/pluginmaster.py check`、テストは `python -m unittest discover tests` です。

FINAL FANTASY XIV は株式会社スクウェア・エニックスの登録商標です。このリポジトリは同社と関係ありません。
