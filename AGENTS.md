# 日和文庫

- 文章翻譯、譯文檢查只交給雲端 Sol 或使用者指定的 Claude Sonnet（透過 codexmon，medium）。另一位未參與該篇翻譯的獨立代理需對照日文逐句複核。Mac 只讀寫檔案、儲存結果和提供網站，不執行翻譯模型、語意比對或譯文審查程式。
- 本機專案總資源使用不得超過全機 50%。沿用 scripts/budget.py 的保守限制。所有新增的可執行腳本都要套用監控，限制工作程序和執行緒。無法確保負載安全時，勿啟動該工作。不要做高負載壓力測試。
- 用 make run、make test 或受監控的 npm scripts 啟動。Python 腳本可直接執行，其他命令使用 .venv/bin/python scripts/budget.py 包住。資料檔讀寫以小批次進行，保留原文，未經獨立複核的譯文不要匯入。
