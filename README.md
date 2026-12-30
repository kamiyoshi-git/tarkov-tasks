# タルコフ タスク一覧

Escape from Tarkov(PvP)のタスクを日本語で一覧し、進み具合を記録するアプリ(PWA)です。ビルドは不要で、HTTPSのサイトに置くだけで動きます。一度開けば、オフラインでも使えます。

有志による非公式のツールです。Battlestate Gamesとは関係ありません。

## 端末に入れる

- iPhone:Safariで開き、共有 → ホーム画面に追加
- Android:Chromeで開き、メニュー → ホーム画面に追加(またはアプリをインストール)
- PC:ChromeかEdgeで開き、アドレスバー右のインストールボタン

iPhoneではSafariとホーム画面のアプリでデータが別になります。チェックや復元は、ホーム画面に追加したアプリで行ってください。

## 進捗のデータ

進捗は端末の中(localStorage)だけに保存され、どこにも送信されません。端末どうしの自動の同期はありません。別の端末へは、設定の「QRコードを表示」と「QRコードを読み取る」で移せます。ブラウザのデータを消すと一緒に消えるので、設定の「バックアップを保存」をときどき使ってください。バックアップのファイルは、公開リポジトリに入れないでください。

## タスクのデータを更新する

```
python3 tools/build.py
```

`json.tarkov.dev` から最新のデータを取り、次の2つを重ねて `tasks.json` を作り直します。地図(`maps.json` と `maps/*.svg`)とハイドアウト(`hideout.json`)も最新のものに置き換えます。

- `tools/wiki.json`:tarkov.devにまだないタスク、廃止されたタスク、受注条件の補足、使える脱出地点の名前(`exits`)、マップごとの鍵(`keys`)、ハイドアウトの補足(`hideout`)、Edge of Darkness限定のタスク(`eod`)、公式の日本語文の訂正(`ja` と `text`)、出典どうしの食い違い(`diff`)(Wikiで確認した日付は `checked`)。`lo`(最低限のPMCレベル)と`af`(先に並べるタスク)は、解放順の計算だけに使います
- `tools/objectives_ja.json`:tarkov.devに日本語がない目標の訳(AIによる非公式訳)

QRコードで使う番号表(`ids.json`)は、増えた分を後ろに足すだけです。並びを変えたり消したりすると、更新前の端末と進捗を受け渡せなくなります。

「不要になった訳の訂正」と出たら、公式の日本語文が変わっています。`wiki.json` の `ja` からその行を消すか、新しい文に合わせてください。

## 出典とライセンス

- タスクのデータ:[tarkov.dev](https://tarkov.dev/)
- `tools/wiki.json` と、`tasks.json` のうちそこから入れた部分:[Escape from Tarkov Wiki](https://escapefromtarkov.fandom.com/wiki/Quests) の内容を翻訳・編集したもので、[CC BY-NC-SA](https://www.fandom.com/licensing)(非営利・表示・継承)に従います
- ハイドアウトのデータ(`hideout.json`):[tarkov.dev](https://tarkov.dev/)。補足は上記のWikiによります
- 地図の絵(`maps/*.svg`):Shebukaほかによる [tarkov-dev-svg-maps](https://github.com/the-hideout/tarkov-dev-svg-maps)、[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/deed.ja)(`maps/LICENSE.md`)。内容は変えていません。**チート(レーダー、ESPなど)への利用は、作者が明示的に禁止しています**
- 地図の位置合わせ・階・地名(`maps.json`):[tarkov-dev](https://github.com/the-hideout/tarkov-dev)、MIT License(`maps/tarkov-dev-LICENSE.txt`)。The Labの位置合わせだけは独自です
- ボスなどの敵の出現率・出現位置、鍵の扉の位置(`maps.json`):[tarkov.dev](https://tarkov.dev/)。補足(護衛の人数、出現時間帯など)と、扉を載せるかどうかの判断は上記のWikiによります
- QRコードの作成(`lib/qrcode.js`):Kazuhiko Araseによる [qrcode-generator](https://github.com/kazuhikoarase/qrcode-generator)、MIT License
- QRコードの読み取り(`lib/jsQR.js`):[jsQR](https://github.com/cozmo/jsQR)、Apache License 2.0(`lib/jsQR-LICENSE.txt`)
- フォントChakra Petch:SIL Open Font License 1.1(`chakra-petch-LICENSE.txt`)
- ゲームの名称や内容の権利は、Battlestate Gamesにあります
