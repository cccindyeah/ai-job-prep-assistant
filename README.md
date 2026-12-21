# JobPrep AI — 期末專案

使用 Streamlit 與 Gemini API 實作職缺分析、履歷顧問、人工確認的候選人資料更新、Writer/Reviewer 多輪修改、面試與練習總結。

## 部署
1. 將本資料夾的檔案上傳 GitHub repository 根目錄，原本 HTML 可保留。
2. 到 https://share.streamlit.io/ ，登入 GitHub，Create app，選擇 repo / main / app.py。
3. Advanced settings 的 Secrets 可設定：
   ```toml
   GEMINI_API_KEY = "你的金鑰"
   GEMINI_MODEL = "你在 Colab 成功使用的模型名稱"
   ```
   若不設定伺服器金鑰，也可以在網站側欄使用自己的 API Key。公開網站共用伺服器金鑰有額度與濫用風險，正式展示應限制使用權限或採使用者自備金鑰；展後移除或撤銷展示金鑰。
4. Deploy 後驗證網站網址及權限。不要提交金鑰或個人履歷資料。

## 操作
1. 貼入去識別化履歷，按儲存。
2. 貼 JD 並分析，產生履歷修改建議。
3. 補充真實經歷，整理待確認資料，勾選並儲存；輸入寫作要求，生成履歷及審查；可以反覆修改，PASS 後人工確認。
4. 生成五題面試題，逐題回答，取得回饋或重答。可補充已確認資料。
5. 生成總結、匯出履歷及申請紀錄。

## 資料保存與限制
此版本使用 session state 及 JSON 匯出/匯入個人資料。重新連線可能失去狀態；完整申請紀錄可匯出但目前不能直接匯回續跑。不是永久帳號資料庫。模型可能出錯；AI 審查仍需人工核對。資料會傳到 Gemini，請使用去識別化履歷。無自動投遞、登入、PDF 解析、語音面試。

## 本機執行
`pip install -r requirements.txt`，再執行 `streamlit run app.py`。

## 測試
`python -m unittest -v test_agents.py` 測試模擬模型回傳的解析與檢查；不代表實際 Gemini API 或網頁已驗證。
