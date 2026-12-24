# 日和文庫使用與開發指南

[回到首頁](../README.md) · [手機連線與儲存](#手機連線與儲存) · [語音與用量](#語音與用量) · [建立文章庫](#建立文章庫) · [逐句翻譯](#逐句翻譯) · [開發與測試](#開發與測試)

所有指令都在專案根目錄執行。第一次安裝請先看[開始使用](../README.md#開始使用)。`make setup` 會建立 Python 3.12 虛擬環境，安裝後端相依套件和前端 npm 套件。

## 手機連線與儲存

| 使用情境 | 開啟方式 | 需要 Mac 在線嗎 |
| --- | --- | --- |
| Mac 上閱讀 | `make run` 後開啟 [正式版](http://127.0.0.1:8777/) | 需要，已下載的內容也能離線開啟 |
| 同一區網臨時試讀 | `http://<Mac 的區網 IPv4>:5175/` | 需要，手機透過 HTTP 無法安裝離線功能 |
| 在手機安裝與下載 | `make run` 和 `make mobile` 分別在兩個終端機執行 | 需要，請開啟後者印出的 HTTPS 網址 |
| 通勤時閱讀與聽錄音 | 從原本的主畫面圖示開啟 | 已下載的內容不需要 Mac |

`make mobile` 透過 [Tailscale Serve](https://tailscale.com/docs/reference/tailscale-cli/serve) 將私網的 HTTPS 8443 轉送到本機 8777。如果 8443 已有服務，指令會停止。原本的 443 設定會保留。結束分享時，在執行 `make mobile` 的終端機按 Ctrl+C。區網的 5175 會繼續運作，直到停止 `make run`。

### 找不到下載按鈕或下載的文章

- 先確認網址以 `https://` 開頭，並且是 `make mobile` 顯示的正式版。第一次安裝時請保持連線，等離線功能準備完成。
- 不同網址、瀏覽器與主畫面 App 可能使用不同的儲存空間。請先安裝，再從主畫面進入文章下載。
- 「Gemini 已快取」表示 Mac 有整篇原檔。「待切句」表示仍需在「朗讀設定」重新切句。「已下載」才表示這台裝置有副本。標示「含錄音」的文章有完整的 Gemini 音檔。
- 已下載文章在連線時播放過的 Chirp 和 Mac 片段也會嘗試留在手機。只下載文字不保證每句都能離線播放。下載列的容量只計入整篇與逐句 Gemini 錄音。
- 手機升級文章時會替換該篇的舊錄音。若 Mac 上的文章已更新，請先確認新版有可用的錄音。下載中斷時，原有副本會保留。

Service Worker 按建置版本快取網站檔案，IndexedDB 存文章和音檔。收藏、已讀、字級、標記、速度和閱讀位置存於瀏覽器的 localStorage。新版部署後，請先連線開啟網站，再關閉所有舊視窗並重開。切勿為了更新而清除網站資料，這會一併移除下載和閱讀進度。

### 操作快捷鍵

點句子空白處可以定位，點左側序號會直接朗讀。點生詞或文法會展開筆記，從筆記點回正文可以找到第一次出現的例句。手機也可以用右下角的「筆記」。桌面版可用左右方向鍵切句，在正文上按空白鍵播放或暫停。

「單句循環」會反覆播放同一個音檔。按暫停後可繼續，再按一次循環鍵或換句即可退出。「全文朗讀」從第一句開始，播完或按「標為已讀」都會記錄完成。

## 語音與用量

後端從專案根目錄的 `.env` 讀取設定，終端機已匯出的同名變數優先。修改後重啟 `make run`。請參考 [.env.example](../.env.example)，避免將金鑰放入前端或提交到 Git。

如果只想在 Mac 合成新音檔，可以將兩種雲端額度都設為零，並在「朗讀設定」選「僅用 Mac 內建語音」。

```dotenv
MAC_VOICE=Kyoko
CHIRP_MONTHLY_LIMIT=0
GEMINI_TTS_BUDGET_USD=0
```

用 `say -v '?' | grep ja_JP` 可查看已安裝的日文語音。手機要播放尚未快取的 Mac 語音，需要連回這台 Mac。

### Google Chirp 3 HD

1. 在 Google Cloud 專案啟用 [Cloud Text-to-Speech](https://docs.cloud.google.com/text-to-speech/docs/chirp3-hd)。設定 `GOOGLE_TTS_API_KEY`，建議將金鑰限制為僅能使用這個 API。
2. 也可以不設金鑰，改用[應用程式預設憑證（ADC）](https://docs.cloud.google.com/docs/authentication/set-up-adc-local-dev-environment)。可用 `GOOGLE_APPLICATION_CREDENTIALS` 指定憑證檔，並以 `GOOGLE_CLOUD_QUOTA_PROJECT` 指定用量專案。
3. 用 `CHIRP_MONTHLY_LIMIT` 設定本機每月字元上限，預設及最高值都是 1,000,000。請依[官方計費表](https://cloud.google.com/text-to-speech/pricing)和共用專案的其他用量調整。

自動模式優先使用 `ja-JP-Chirp3-HD-Aoede`。Chirp 和 Mac 全文播放會預載下一句，調整速度不必重新合成。同樣的文字與語音可以跨文章共用快取。若瀏覽器無法解碼某個雲端單句，這次閱讀期間會改用 Mac 重播該句。

本站按美國太平洋時間逐月計數，送出前先預留字元。已送出的請求即使取消或逾時，仍可能計費。超過上限、用量紀錄損毀或設定無效時，仍能播放既有快取，其餘內容改用 Mac。

### Gemini 3.8 Flash TTS

**先核對抵免額。** [Google Cloud 試用條款](https://docs.cloud.google.com/free/docs/free-cloud-features)說明，2026 年 11 月 16 日起申請試用或升級至付費帳戶的使用者，無法將 US$300 迎新金用於 Gemini 平台。請查閱[帳戶抵免額](https://console.cloud.google.com/billing/credits)的適用服務與期限。[預算通知](https://docs.cloud.google.com/billing/docs/how-to/budgets)本身不會停止計費。

1. 在計費專案啟用 [Gemini 平台 API](https://console.cloud.google.com/apis/library/aiplatform.googleapis.com)。使用[標準金鑰](https://docs.cloud.google.com/gemini/platform/models/start/api-keys?usertype=standard)時，請確認綁定的服務帳戶具有 `aiplatform.endpoints.predict` 權限。
2. 在 `.env` 設定 `GOOGLE_AGENT_API_KEY`。若使用 ADC，請移除這個變數並設定 `GEMINI_TTS_PROJECT` 為專案 ID。Gemini 不會沿用 Chirp 的金鑰。
3. 確認願意負擔的費用後，再調整 `GEMINI_TTS_BUDGET_USD`。例如 `1` 代表這份安裝跨月累計的預算為 US$1。重啟服務，在「朗讀設定」按「用 Gemini 處理整篇故事」。可以關閉設定或重整網頁，請保持後端運作。

每次只處理目前這篇。後端在日文句子間加上短停頓標記，將全文一次送到 [Gemini 語音合成 API](https://docs.cloud.google.com/gemini/platform/models/text-to-speech)，用 Aoede 朗讀。macOS 的 `afconvert` 會解碼 MP3，後端再依停頓和每句假名長度估算切點。切點可能有誤差。

| 操作 | 使用的音檔 |
| --- | --- |
| 全文朗讀 | 播放原始 MP3，依時間軸切換反白句子 |
| 上一句、下一句、單句循環 | 播放從同一份錄音切出的 WAV |
| Gemini 模式下朗讀生詞 | 由 Mac 單獨朗讀 |
| 重新切句 | 沿用原始 MP3，不呼叫 Google |
| 重新生成整篇語音 | 需要再次確認，會送出新的付費請求 |

所有句子切割完成後才能選用 Gemini。上一篇選了 Gemini、下一篇尚未就緒時，先使用 Mac。若超過單次限制、回傳不完整或無法可靠切句，請改用 Chirp 或 Mac。切句中斷、版本更新或逐句檔遺失時，可先試「重新切句」。

「朗讀設定」開啟時每 5 秒更新估算和預留金額。[後端的估算公式](../backend/gemini.py)按每百萬輸入文字 token US$1、每百萬輸出音訊 token US$18 計算。每次新合成先保留 US$0.303104，收到用量後再依實際 token 數結算。逾時或未收到用量時會保留預留金額，剩餘預算不夠預留時停止新合成。這些數字只涵蓋本機這份安裝，未計入稅費、抵免額及其他程式的用量。請以[官方價格](https://cloud.google.com/model-garden/pricing)及實際帳單為準。

### 備份與快取

**請保留整個 `.state/speech/`。** 刪除帳本會重設本機計數，刪除原始錄音可能需要重新付費合成。從舊版升級時，先打開一次「朗讀設定」確認用量已移轉，再清理快取。

| Mac 上的路徑 | 內容 |
| --- | --- |
| `.state/speech/YYYY-MM.json` | Chirp 每月用量 |
| `.state/speech/gemini.json` | Gemini 累計估算及未結算請求 |
| `.state/speech/stories/` | Gemini 整篇原始錄音 |
| `.cache/speech/stories/` | Gemini 逐句音檔與時間索引 |
| `.cache/speech/` | 以文字與語音名稱雜湊識別的 Chirp 和 Mac 音檔 |

## 建立文章庫

[原始清單](https://chatgpt.com/share/6b25f863-1248-83e8-af82-eb8084c8a831?no_universal_links=1)涵蓋 11 個網站。選擇需要的來源，確認使用條款允許後，再執行對應指令。建庫時會讀取 `data/raw/` 裡已存在的資料，不必一次抓完。

| 來源 | 指令 | 輸出檔名 |
| --- | --- | --- |
| ゆめある、Dino Kids、あかえほ目錄 | `.venv/bin/python scripts/crawl_stories.py` | `stories.json` |
| 福娘童話集七個每日故事系列與清單指定版本 | `.venv/bin/python scripts/crawl_fables.py`，續抓加 `--resume` | `fables.json` |
| なりきり絵本、プチ童話館、ペケロンパ、はいく、低学年の無料学習ドリル、絵本ナビ | `.venv/bin/python scripts/crawl_books.py` | `books.json` |
| にほんごたどく（NPO 多言語多読）免費讀本 | 依序執行 `.venv/bin/python scripts/crawl_tadoku.py` 和 `.venv/bin/python scripts/extract_tadoku.py` | `tadoku.json` |

各組的 `*_report.json` 記錄抓取範圍和未收錄原因。[あかえほ](https://akaeho.net/terms/)只保留目錄網址，絵本ナビ的完整試讀受 App 與會員限制。另請參閱[福娘童話集使用說明](https://hukumusume.com/douwa/link_keisai.htm)和[多言語多讀使用說明](https://tadoku.org/japanese/free-books/note/)。

部分 PDF 需要 Poppler 的 `pdftohtml`。多讀的原始 PDF 和頁面快取在 `.cache/tadoku/`，個人文庫另有 4 本依圖片核對的轉錄。公開版未附 `data/transcriptions.json`，缺少轉錄時只會採用能從 PDF 提取的文字。

首次建立詞典請執行 `.venv/bin/python scripts/dictionary.py`。有了詞典和至少一組可用文章後，執行 `make data`。日後修改註解或分級時，重跑 `make data` 即可。這一步會重建索引，請保留舊的來源資料。

### 分級與註解

[建庫程式](../scripts/build.py)會略過嬰幼兒專用、過短、重複或無法可靠提取正文的內容。不同作者的同名改寫可能同時收錄。每篇文章依句長、篇幅、漢字比例、詞彙與句型估算難度，也參考原站等級和簡寫版本。前後半級供選書參考，沒有官方 JLPT 認證。

分詞使用 Fugashi 與 UniDic，讀音優先參考原文與詞典，未知漢字用 pykakasi 補讀。詞表來自 [JLPT_Vocabulary](https://github.com/Bluskyo/JLPT_Vocabulary) 和 [Japanese-Chinese-thesaurus](https://github.com/lxl66566/Japanese-Chinese-thesaurus)，用 OpenCC 轉為繁體，再加入[補充詞彙](../data/supplement.tsv)。文法按[句型表](../data/grammar.tsv)比對詞界與詞性。專有名詞、同音字、多義詞、擬聲詞和口語斷句仍可能有誤。

| 本機檔案 | 如何使用 |
| --- | --- |
| `data/index.json` | 文章清單、程度、來源、句數與原站連結 |
| `data/articles/<id>.json` | `lines` 存日文句子，`zh` 存對應譯文。朗讀固定取日文 |
| 同一篇的 `parts` | 每個片段依序存文字、平假名、生詞索引和文法索引，`-1` 表示未標記 |
| 同一篇的 `words` 和 `grammar` | 每筆依序存詞條、讀音、JLPT 級數和繁中說明 |
| `data/report.json` | 來源篇數、程度分布、過濾結果和譯文覆蓋率 |

## 逐句翻譯

閱讀器只顯示已匯入的譯文。未匯入的文章會標示「待翻譯」。新增譯文時，每篇以文章 ID 為鍵，值為依照 `lines` 順序排列的繁體中文陣列。另一位未參與該篇翻譯的代理必須對照日文逐句複核，修正後才可匯入。

翻譯與語言複核只交給雲端 Sol，或依使用者指定透過 codexmon 呼叫 Claude Sonnet 5.5（medium）。Mac 只傳遞和儲存資料，不執行翻譯或語意審查。

- **Sol** 完成獨立複核後，使用 `.venv/bin/python scripts/import_sol.py data/sol_new_a.json` 匯入。請換成實際批次檔名。
- **Sonnet** 使用 `.venv/bin/python scripts/sonnet.py 起始索引 結束索引`。索引從零開始，不含結束值。翻譯和複核分別使用不同工作階段，兩次都停用工具。傳送內容包含文章 ID、篇名、日文句子，複核時另附初稿。最多並行三個網路請求，會消耗 Claude 用量。`assigned_to: sol` 的範圍會略過。完成後用 `.venv/bin/python scripts/import_sol.py --sonnet` 匯入。

`data/translations.json` 保存譯文、原文版本與複核來源。`make data` 只沿用原文和分句均未變動的譯文。已匯入的 ID 存在 `data/translated_ids.json`，統計見 `data/report.json` 的 `translations`。

## 開發與測試

前端使用 React、TypeScript 和 Vite，後端使用 Python FastAPI。請保持單一後端程序。Gemini 使用單一背景工作生成、切句，並以檔案鎖保護用量紀錄。

| 指令 | 用途 |
| --- | --- |
| `make build` | 檢查 TypeScript，建置前端和 Service Worker 到 `frontend/dist/` |
| `make api` | 在 `127.0.0.1:8777` 啟動後端，啟動時若已有建置檔，也會提供正式版網站。參閱 [API 文件](http://127.0.0.1:8777/docs) |
| `make web` | 在 `0.0.0.0:5175` 啟動 Vite 開發版，把 `/api` 轉送到後端 |
| `make run` | 先建置，再一起啟動後端和 Vite |
| `make mobile` | 在另一個終端機啟動手機 HTTPS 分享，需要已啟動的正式版 |
| `make test` | 依序執行 pytest、前端建置與單一工作程序的 Playwright 測試 |

後端啟動時會讀取本機 IPv4 位址，換網路後請重新啟動。Wi-Fi 使用 en0 時，可用 `ipconfig getifaddr en0` 查詢位址。開發版和正式版的儲存空間彼此獨立。

測試需要 Google Chrome 和完整文庫。部分測試會檢查 9 個來源、〈まねきねこ〉的 26 句和指定篇名，只抓一組故事時可能無法通過。測試涵蓋分句與標記、語音用量、閱讀與收藏、窄螢幕、Mac 語音、離線重開、移除下載及播放中重連。

### 本機資源限制

使用 `make`、專案的 npm scripts 或受監控的 Python 入口。[budget.py](../scripts/budget.py) 以 macOS 程序群組監控，最多同時三組，巢狀指令共用同一組。無法取得名額或無法讀取資源時會停止工作。

每組 CPU 目標取全機 10% 與一個邏輯核心的較小值，記憶體停止門檻取實體記憶體 10% 與 3 GiB 的較小值。每 0.25 秒取樣一次，超過 CPU 預算會暫停該組，記憶體超限會終止。三組合計預算低於全機 50%。取樣間的短暫尖峰、脫離群組的外部程序及使用者的瀏覽器無法由監控器硬性限制。
