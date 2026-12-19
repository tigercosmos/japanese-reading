# 日和文庫

這是給個人自學使用的本機日文閱讀器。React + TypeScript 前端與 Python FastAPI 後端各自啟動，只監聽本機的 127.0.0.1。

![日和文庫閱讀〈まねきねこ〉的畫面，顯示振假名、逐句繁中翻譯、分級生詞與朗讀控制列](docs/reader.png)

截圖中的日文節錄自 [Dino Kids〈まねきねこ〉](https://dino-kids.com/ja/stories/maneki-neko)。詳見[版權聲明](#版權聲明)。

## 啟動

首次從 GitHub 下載時，請先執行 `make setup`，再依照[資料流程](#資料流程)建立詞典和文章，最後執行 `make run`。公開儲存庫不含文章庫、逐句譯文、第三方詞典、人工轉錄與語音快取。沒有人工轉錄檔時，多讀讀本只採用能從 PDF 提取的文字。逐句譯文需另行匯入。

在這台 Mac 的專案目錄執行 `make run`，然後開啟 [日和文庫](http://127.0.0.1:5175/)。已啟動的服務不用重開。若要分開開發，可以在兩個終端機中分別執行 `make api` 和 `make web`。API 文件在 [FastAPI docs](http://127.0.0.1:8777/docs)。

重新安裝時需有 uv、Node.js 22.12 以上及 npm。執行 `make setup` 會安裝 Python 3.12 環境和前端套件。重抓部分 PDF 另需 Poppler 的 `pdftohtml`。網站啟動時需要已建好的 `data/index.json` 和 `data/articles`。

## 本機資源限制

一律由 `make`、`npm run` 或 `.venv/bin/python scripts/<檔名>.py` 啟動。這些入口會先進入 [budget.py](scripts/budget.py)，用 macOS 的程序群組管理工作。無法讀取資源或取得名額就停止。專案同時最多三組，巢狀命令共用同一組。爬蟲與 Playwright 都是單工，前端建置和測試也逐一執行。

每組 CPU 目標為全機的 10% 或一個邏輯核心，取較小值。記憶體停止門檻為實體記憶體的 10% 或 3 GiB，取較小值。每 0.25 秒取樣一次，超出 CPU 預算就暫停該組，記憶體超限就終止。三組合計的預算低於全機 50%。取樣間的短暫尖峰、脫離群組的外部程序、整台電腦的其他應用與使用者瀏覽器無法由這個監控器硬性限制。禁止在本機執行翻譯或譯文審校模型。

## 閱讀與朗讀

- 「文章庫」可依前後半級、來源與篇名篩選。「今日一篇」每天依本機日期從篩選結果挑一篇，未指定程度時優先選 N5、N4。
- 點「翻譯」可在每句日文下方顯示淺色繁體中文，再點一次隱藏。設定保存在瀏覽器。若日後新增尚未完成審校的文章，該篇會顯示「待翻譯」，文章庫也會出現「只看有中文翻譯的文章」選項。
- 點句子空白處可定位，點句子左側的序號可直接朗讀。點生詞實線或文法虛線會顯示對應筆記。點筆記可回到第一次出現的例句。手機可點右下方的「筆記」。
- 底部依序為重播本句、上一句、播放／暫停、下一句、全文朗讀。全文從首句開始，播放時會預先載入下一句。左右方向鍵可切句。焦點在正文上時可用空白鍵播放或暫停。
- 字級、標記、速度、收藏、每篇目前的句子與已讀狀態保存在該瀏覽器的 localStorage。全文播完或按「標為已讀」會記錄完成。
- 每篇都有原站連結。內容和音檔只供個人本機練習。請保留來源與原作者資訊，不要將資料庫、PDF 或衍生內容公開部署或散布。

## 語音與用量

自動模式先用 [Google Cloud Chirp 3 HD](https://docs.cloud.google.com/text-to-speech/docs/chirp3-hd) 的 `ja-JP-Chirp3-HD-Aoede`。Google 無法使用、網路中斷、配額不足或達到本站月上限時，改用 macOS 的 `/usr/bin/say` 和 Kyoko。設定可切換成「僅用 Mac 內建語音」，這時不會送出文字。可用 `say -v '?' | grep ja_JP` 查看已安裝語音。

後端啟動時會自動讀取專案根目錄的 `.env`，同名設定以終端機已匯出的環境變數為優先。可參考 [.env.example](.env.example) 設定 `GOOGLE_TTS_API_KEY`，建議將金鑰限制為僅能使用 Cloud Text-to-Speech API。修改後請重啟後端。請勿將金鑰放入前端或提交到 Git。

未設定金鑰時，後端使用 Google Application Default Credentials。可用 `GOOGLE_APPLICATION_CREDENTIALS` 指定憑證檔，並以 `GOOGLE_CLOUD_QUOTA_PROJECT` 指定已啟用 Cloud Text-to-Speech 的專案。

Google 的[計費表](https://cloud.google.com/text-to-speech/pricing)列出 Chirp 3 HD 每月 100 萬字元的免費用量，超額會計費。本站預設上限為 100 萬，可用 `CHIRP_MONTHLY_LIMIT` 調低，設 0 就不再請求新的雲端音檔。用量以美國太平洋時間逐月累計，送出前先保留字元數。連線逾時可能保守多算。**計數僅涵蓋這個本機服務**，無法得知其他程式或其他電腦用掉的額度。若共用專案，請下調上限或用 Mac 模式。

音檔以語音名稱與文字做雜湊，儲存在 `.cache/speech/`。相同文字和語音可跨文章共用，調速不會重新合成。全文朗讀只預載下一句。切句或停止時，後端會在合成前檢查連線是否已中斷。已經送往 Google 的請求仍可能計費。瀏覽器無法解碼 Google 音檔時會改用 Mac，在這次閱讀同一篇文章期間，重播該句也會直接用 Mac。

每月用量存於 `.state/speech/YYYY-MM.json`。從舊版升級時，先開啟一次「朗讀設定」，確認用量已自動移轉，再清理 `.cache/speech/`。請保留 `.state/speech/`，刪除當月紀錄會重設本機計數。若紀錄損毀或上限設定無效，網站會繼續播放既有音檔，其他內容改用 Mac。請維持 `make run` 的單一後端程序設定，避免多個程序同時寫入用量。

## 資料流程

[原始清單](https://chatgpt.com/share/6b25f863-1248-83e8-af82-eb8084c8a831?no_universal_links=1)涵蓋 11 站。資料來源、筆數和分級分布見 [data/report.json](data/report.json)。各站實際抓取範圍和未收錄原因見以下報告。

| 來源和範圍 | 資料與報告 |
| --- | --- |
| ゆめある故事區、Dino Kids 日本昔話、あかえほ目錄 | [stories](data/raw/stories.json) · [報告](data/raw/stories_report.json) |
| 福娘童話集七個每日故事系列與清單指定版本 | [fables](data/raw/fables.json) · [報告](data/raw/fables_report.json) |
| なりきり絵本、プチ童話館、ペケロンパ、はいく、低学年の無料学習ドリル、絵本ナビ | [books](data/raw/books.json) · [報告](data/raw/books_report.json) |
| にほんごたどく（NPO 多言語多読）免費讀本 | [tadoku](data/raw/tadoku.json) · [報告](data/raw/tadoku_report.json) |

[あかえほ](https://akaeho.net/terms/)限制內容整合到應用程式及 AI 服務，僅保留目錄網址。絵本ナビ的完整試讀受 App 與會員限制。部分原頁無正文、只有圖像、連結失效或版面無法可靠提取。保留日文正文可辨認的版本，略過嬰幼兒專用、過短、重複與譯文頁。不同作者的同名改寫可能同時收錄。[福娘童話集使用說明](https://hukumusume.com/douwa/link_keisai.htm)與[多言語多讀使用說明](https://tadoku.org/japanese/free-books/note/)可供查閱。

只需重新分級或修改註解時，執行 `make data`，不必重新下載。要重新抓取時，在專案根目錄按需執行以下命令。福娘支援加上 `--resume` 續抓。多讀的原始 PDF 和頁面快取在 `.cache/tadoku`，另有 4 本依圖片核對的[本機轉錄](data/transcriptions.json)。

```sh
.venv/bin/python scripts/crawl_stories.py
.venv/bin/python scripts/crawl_books.py
.venv/bin/python scripts/crawl_fables.py
.venv/bin/python scripts/crawl_tadoku.py
.venv/bin/python scripts/extract_tadoku.py
.venv/bin/python scripts/dictionary.py
make data
```

原文 JSON 有篇名、網址、來源和分段正文。每篇註解 JSON 位於 `data/articles/<id>.json`。`lines` 是朗讀用句子，`parts` 是對應的文字片段、平假名、生詞索引和文法索引。索引 -1 表示無標記。`words` 與 `grammar` 每筆依序為詞條、讀音、JLPT 級數與繁中說明。

分級為學習用估算。分詞採 Fugashi 與 UniDic，平假名參考原文括號讀音及詞典，未知漢字另以 pykakasi 補讀。[JLPT_Vocabulary](https://github.com/Bluskyo/JLPT_Vocabulary) 與 [Japanese-Chinese-thesaurus](https://github.com/lxl66566/Japanese-Chinese-thesaurus) 組成詞表，以 OpenCC 轉為繁體並另加[補充詞彙](data/supplement.tsv)。文法依[句型表](data/grammar.tsv)比對詞界與詞性。文章難度採句長、篇幅、漢字比例、詞彙及句型的分級，另參考多讀原站等級、Dino Kids 的簡寫版本與清單建議。前後半級並非官方 JLPT 鑑定。專有名詞、同音字、多義詞、擬聲詞、口語斷句和圖片轉錄仍可能有誤，筆記只涵蓋已辨識詞條和句型。

## 逐句翻譯

翻譯和語言複核只交給雲端 Sol 代理及透過 codexmon 調用的 Claude Sonnet 5.5（medium）。翻譯代理閱讀 `lines`，為每篇輸出以文章 ID 為鍵的繁體中文陣列。另一位未參與該篇翻譯的獨立代理以原文逐句複核，修正後才可匯入。Sonnet 的翻譯與複核使用不同的工作階段，兩次呼叫都停用工具。本機只傳遞資料、儲存 JSON 及顯示結果。網站閱讀時只讀已匯入的檔案。

已複核的批次以 `.venv/bin/python scripts/import_sol.py data/sol_new_a.json` 的方式匯入。文章的 `zh` 與 `lines` 使用相同索引。朗讀固定取日文。匯入結果存入 `data/translations.json` 並記錄日文版本。執行 `make data` 時，只有原文與分句都未變動的文章會帶入既有翻譯。已匯入的文章 ID 見 [translated_ids.json](data/translated_ids.json)，篇數、句數及各代理複核的篇數見 [report.json](data/report.json) 的 `translations` 欄位。

Sonnet 工作以 `.venv/bin/python scripts/sonnet.py 起始索引 結束索引` 提交，索引從零開始且不含結束值。每組文章只送出 ID、標題和日文句子，複核時另附第一輪譯文。此項操作會消耗 Claude 用量。透過 `codexmon` 最多並行三個網路請求，監控器將整組程序計入同一份本機預算。使用 `.venv/bin/python scripts/import_sol.py --sonnet` 匯入已複核的檔案。標示 `assigned_to: sol` 的範圍由 Sol 處理，會略過。每篇已上架譯文可在 `data/translations.json` 查閱原文版本與審校來源。

## 驗證

安裝 Google Chrome 後執行 `make test`，會檢查全庫索引、斷句、標記和配額邏輯，建置前端，並用 Playwright 測試閱讀、篩選、收藏、窄螢幕、真實 Mac 朗讀、音檔快取和模擬全文播放。網站插圖與生成提示見 [docs/art.md](docs/art.md)。

## 版權聲明

Copyright © 2026 tigercosmos. 保留所有權利。

本聲明適用於日和文庫的原創程式碼與文件。第三方文章、詞典、套件及其他素材的權利歸各權利人所有，使用時請遵守各來源的授權條款。

本專案供個人日文學習使用。截圖中的原文與繁中譯文僅供示範閱讀功能。本專案不授予重製或散布第三方內容的權利。公開分享文章、譯文、PDF 或朗讀音檔前，請先確認已取得所需授權。
