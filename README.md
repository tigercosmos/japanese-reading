# 日和文庫

**用日文故事練閱讀和聽力。哪一句沒聽懂，就停在那一句，跟著念幾遍。**

日和文庫是為繁體中文讀者設計的日文閱讀器。你可以先讀原文，卡住時再打開振假名、查生詞、看逐句翻譯。出門前把故事和錄音存進手機，搭車時就算沒有網路，Mac 也關機了，還是能接著讀。

[開始使用](#開始使用) · [手機離線閱讀](#手機離線閱讀) · [朗讀與費用](#朗讀與費用) · [資料與開發指南](docs/guide.md)

![桌面版閱讀〈まねきねこ〉，左側是逐句日文與繁中翻譯，右側是分級生詞，底部可控制朗讀](docs/reader.png)

## 用一篇〈まねきねこ〉練三遍

1. **先讀故事。** 這篇共 26 句，約 3 分鐘。先把翻譯關掉，試著讀到段落結尾。遇到不熟的漢字，再打開「振假名」看讀音。
2. **回頭拆解一句。** 讀到「古くて、小さな」時，點橘色虛線看「～くて」如何連接兩個形容詞。綠色實線可以查生詞。點「翻譯」，每句日文下方才會浮現淺色的繁體中文。
3. **聽完再跟讀。** 按「全文朗讀」聽故事，反白會跟著聲音移動。哪一句跟不上，就點句子左側的序號，再按「單句循環」。練熟後按「下一句」繼續。

想換篇故事，可以在「文章庫」依程度、來源或篇名篩選，再按「今日一篇」。文章從 N5 到 N1 各分前、後半級，生詞與文法也能按程度查找。分級是學習參考，收藏、已讀狀態和每篇讀到的句子都留在目前的瀏覽器。

## 手機離線閱讀

<p align="center">
  <img src="docs/mobile-library.png" width="31%" alt="在手機文章庫篩選已快取 Gemini 錄音的故事">
  <img src="docs/mobile-reader.png" width="31%" alt="手機離線閱讀，顯示逐句翻譯並循環播放第一句">
  <img src="docs/mobile-notes.png" width="31%" alt="由正文展開文法筆記，查看～くて的接續方式">
</p>

**挑故事 → 下載錄音 → 離線跟讀。** 圖中的〈まねきねこ〉包含整篇錄音和 26 個單句音檔，在這次測試中約占 13.9 MB。下載只取用 Mac 已經備好的錄音，不會發出新的 Google 合成請求。

1. 在 Mac [啟動日和文庫](#開始使用)。讓 Mac 和手機連上同一個 Tailscale 私網，啟用 [MagicDNS 與 HTTPS](https://tailscale.com/docs/how-to/set-up-https-certificates)。簽發憑證時，完整的主機網域名稱會出現在公開憑證紀錄中。
2. 在專案目錄另開終端機執行 `make mobile`，用手機開啟顯示的 HTTPS 網址。[iPhone](https://support.apple.com/guide/iphone/open-as-web-app-iphea86e5236/27/ios/27) 用 Safari 點「分享 → 加入主畫面」，開啟「作為 Web App 打開」。[Android](https://support.google.com/chrome/answer/9658361?co=GENIE.Platform%3DAndroid&hl=zh-Hant) 用 Chrome 選單安裝。
3. **從主畫面開啟後再下載。** 到「文章庫 → Gemini 已快取」選一篇已完成切句的故事，按「下載文章與錄音」。沒有錄音也可以先按「下載文章」，帶走原文、已有的翻譯和筆記。
4. 看到下載完成後，試著開飛航模式，關閉再重開日和文庫。「已下載」裡的故事可以離線閱讀。重新連線時，正在播放的單句或全文會接著播。

手機上的垃圾桶只會移除這台裝置的副本。清除網站資料或裝置空間不足時，下載可能消失，請保留 Mac 原檔。更多細節見[手機連線與儲存](docs/guide.md#手機連線與儲存)。

## 開始使用

需要 macOS、Git、Make、Python 3、[uv](https://docs.astral.sh/uv/) 和 Node.js 22.12 以上（含 npm）。可以先用 Mac 內建日文語音，不用申請 API 金鑰。

> [!NOTE]
> 截圖使用的個人文庫收錄了 9 個來源、3,512 篇文章、142,604 句日文，均有逐句繁中譯文。公開儲存庫提供程式與建庫工具，文章、譯文、第三方詞典和錄音需自行準備。下列步驟先建立一批故事，譯文需[另行匯入](docs/guide.md#逐句翻譯)。

```sh
git clone https://github.com/tigercosmos/japanese-reading.git
cd japanese-reading
make setup
.venv/bin/python scripts/dictionary.py
.venv/bin/python scripts/crawl_stories.py
make data
CHIRP_MONTHLY_LIMIT=0 GEMINI_TTS_BUDGET_USD=0 make run
```

開啟 [日和文庫](http://127.0.0.1:8777/)。首次建庫需要網路，實際篇數取決於來源網站。之後文庫會留在 Mac 上，日常使用只要執行最後一行。若已在 `.env` 設好想用的語音與預算，直接執行 `make run` 即可。

> [!WARNING]
> 網站沒有登入機制。`make run` 同時開放區網的 `5175` 連接埠。能連線的裝置可以閱讀文章，也能使用已啟用的付費朗讀。請只在信任的網路使用，並限制可連線的裝置。

## 朗讀與費用

| 想怎麼練 | 選哪種語音 | 音檔如何準備 |
| --- | --- | --- |
| 在 Mac 上隨時練一句 | Mac 內建語音 | 用 Kyoko 在 Mac 合成，文字留在本機。 |
| 逐句聽、隨時跳讀 | Google Chirp 3 HD | 按需合成，重播優先讀快取。無法合成或達到本機月上限時改用 Mac。 |
| 聽完整段語氣，再反覆跟讀 | Gemini 3.8 Flash TTS | 在「朗讀設定」按「用 Gemini 處理整篇故事」。先錄完整篇，再從同一份錄音切出單句。 |

兩種 Google 語音會把待朗讀的日文送到 Google，可能產生費用。Gemini 預設新合成預算為零，既有錄音仍能播放。**本站顯示的是本機用量估算**，實際費用與抵免額請看 Google Cloud 帳單。

[設定 API 金鑰、預算與快取](docs/guide.md#語音與用量) · [擴充文章庫](docs/guide.md#建立文章庫) · [開發與測試](docs/guide.md#開發與測試) · [插圖製作紀錄](docs/art.md)

## 版權聲明

Copyright © 2026 tigercosmos.

日和文庫的原創程式碼與文件採用 [MIT 授權條款](LICENSE)。你可以使用、修改、散布及商業利用。複製全部或實質部分時，請保留版權聲明與授權條款。軟體按現狀提供，不附任何擔保。

**第三方內容另依各自的授權條款使用。** 文章、詞典、套件及其他第三方素材的權利歸各權利人所有。截圖中的日文節錄自 [Dino Kids〈まねきねこ〉](https://dino-kids.com/ja/stories/maneki-neko)，原文與繁中譯文僅供示範閱讀功能。公開分享文章、譯文、PDF 或朗讀音檔前，請先確認已取得所需授權。
