# まちマニア｜東京都内の白枠駐車場マップ

GitHub Pages 用の地図ビューアです。MapLibre GL JS と OpenFreeMap の公開タイルを利用し、API キーや有料サービスを必要としない構成にします。

## 公開条件（重要）

**東京都の実データ検証が完了するまで、地図データを追加せず、WordPress ページも公開しません。**

採用するデータは JARTIC「交通規制情報」の東京都配布データのみです。拡張版標準フォーマット k_2.1 の都道府県コードが `13` であること、規制種別コード `72`（時間制限駐車区間）であること、座標・属性・件数を照合できることを必須条件とします。コード `8` のデータは東京都データとして使用しません。

## データ配置

検証済みの GeoJSON を `data/tokyo_white_parking.geojson` に配置してください。現在は未配置です。

## 開発・公開

- `index.html`: レスポンシブ地図ビューア
- `.github/workflows/pages.yml`: GitHub Pages の Actions デプロイ
- ベースマップ: OpenFreeMap Liberty style
- 地図ライブラリ: MapLibre GL JS（CDN）

GitHub Pages の公開元は GitHub Actions に設定してください。

## 出典・注意事項

データ出典：公益財団法人 日本道路交通情報センター（JARTIC）「交通規制情報」 https://www.jartic.or.jp/service/opendata/

JARTIC の利用規約・表示条件に従い、加工したデータであることを明記します。掲載情報は参考情報であり、現地の標識・道路標示・機器の表示を必ず優先してください。空車・満車情報ではありません。
