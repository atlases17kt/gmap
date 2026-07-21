# gmap - Google Maps 保存リスト お片付けツール

Google Mapsの「お気に入り」「行きたいリスト」など、複数の保存リストに
登録した地点の中から、閉業・一時休業・すでに存在しない地点を検出して
レポートを作成し、チェックした地点だけをGoogle Mapsから削除するための
ツールです。

## できること / できないこと

Google Mapsには、個人の保存リストを読み書きする公式APIがありません。
そのため、このツールは次の3段階で構成されています。

1. **検出**: Google Takeoutでエクスポートした保存リストのデータを解析
2. **レポート**: Places API (New) で各地点の営業状態を確認し、ローカルの
   Web画面で一覧・チェックボックス選択できるようにする
3. **削除**: チェックした地点だけ、Playwrightでブラウザを自動操作し、
   実際にGoogle Mapsの保存リストから削除する(公式APIが無いためUI操作)

削除処理(3)はGoogle MapsのUI構造に依存するベストエフォートの自動化です。
Google側のUI変更で動かなくなることがあり、また実際のGoogleアカウントへの
ログインが必要なため、**利用者自身のPCで、利用者自身のアカウントを使って
実行してください**（本ツール開発時のサンドボックス環境では実行・検証して
いません）。失敗した地点は一覧としてログに残るので手動で削除してください。

## セットアップ

### 1. 依存パッケージのインストール

```bash
pip install -r requirements.txt
playwright install chromium
```

### 2. Google Takeoutで保存リストをエクスポート

1. https://takeout.google.com/ にアクセス
2. 「マップ（自分の場所）」だけを選択（他は不要なら外す）
3. エクスポート形式はJSON、頻度は「1回のみ」などを選び、エクスポートを実行
4. ダウンロードしたzipを展開し、`Takeout/マップ（自分の場所）/` フォルダの
   パスを控えておく（お気に入り・行きたいリストなど、リストごとにJSON
   ファイルが1つずつ入っている）

### 3. Places API (New) のAPIキーを取得

1. https://console.cloud.google.com/ でプロジェクトを作成（既存でも可）
2. 「APIとサービス」→「ライブラリ」で **Places API (New)** を有効化
3. 課金アカウントを紐付け（Places APIは従量課金。地点数が多い場合は
   事前に料金体系を確認すること）
4. 「認証情報」からAPIキーを発行し、必要に応じてPlaces APIのみに制限

```bash
export GOOGLE_PLACES_API_KEY="発行したAPIキー"
```

## 使い方

### 1. レポート生成

```bash
python -m src.build_report --takeout-dir "/path/to/Takeout/マップ（自分の場所）" \
  --out data/report.json
```

地点ごとにPlaces APIへ問い合わせ、`data/report.json` を生成します。
判定結果は `data/places_cache.json` にキャッシュされるため、再実行しても
同じ地点への課金は発生しません。

### 2. レビュー画面で削除対象を選ぶ

```bash
python -m src.app --report data/report.json --out data/to_delete.json
```

ブラウザで http://127.0.0.1:5000 を開くと、リストごとに地点が一覧表示
されます。「閉業」判定の地点にはあらかじめチェックが入っています。
内容を確認し、削除したい地点にチェックを入れて
「選択した地点を削除キューに追加」を押すと `data/to_delete.json` が
生成されます（この時点ではまだGoogle Mapsは変更されません）。

### 3. 実際にGoogle Mapsから削除

```bash
python -m src.deleter --queue data/to_delete.json
```

ブラウザが起動するので、初回はGoogleアカウントにログインしてから
ターミナルでEnterを押してください（ログイン状態は `data/browser_profile`
に保存され、次回以降は不要です）。地点ごとに保存パネルを開き、対象リストの
チェックを外すことで削除します。

まず `--dry-run` を付けて、削除操作をせずに各地点のページ表示だけを
確認することを推奨します。

```bash
python -m src.deleter --queue data/to_delete.json --dry-run
```

削除に失敗した地点は `data/delete_failures.json` に記録されるので、
それらはGoogle Mapsアプリ/サイトから手動で削除してください。

## 営業状態の判定について

Places APIの `businessStatus` は次の値を返します。

- `OPERATIONAL`: 営業中
- `CLOSED_TEMPORARILY`: 一時休業
- `CLOSED_PERMANENTLY`: 閉業
- (該当なし): `NOT_FOUND` として扱う（地点名・座標から一致する地点が
  見つからなかった場合。店舗の改名や情報の古さが原因のこともあるため、
  削除前に必ずレビュー画面で内容を確認してください）

## 制限事項

- Places APIによる地点マッチングは名前・住所・座標に基づく近似検索のため、
  まれに誤った地点にマッチする可能性があります。削除前に必ずレビュー画面
  でリンクを開いて確認してください。
- `deleter.py` のセレクタはGoogle MapsのUIに強く依存しており、Google側の
  UI変更で動作しなくなる可能性があります。
- 大量の地点を判定するとPlaces APIの利用料金が発生します。事前に件数と
  料金体系を確認してください。
