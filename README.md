# Fantasy 戰情室（自動更新版）

網站是 `index.html` + `data.json`。GitHub Actions 每 4 小時用 Yahoo 官方 API 抓資料更新 `data.json`，不需要你的電腦開著。

## 一次性設定（約 15 分鐘）

1. **申請 Yahoo 應用程式**：到 https://developer.yahoo.com/apps/ → Create an App。
   - Application Type 選 **Installed Application**（或 Web Application，Redirect URI 填 `https://localhost`，OAuth Client Type 選 Confidential Client）。
   - API Permissions 勾選 **Fantasy Sports**，權限選 **Read**。
   - 建好後記下 **Client ID** 和 **Client Secret**。
2. **取得 refresh token**（在你自己電腦跑一次）：
   ```
   python scripts/auth_setup.py <CLIENT_ID> <CLIENT_SECRET>
   ```
   照畫面指示用瀏覽器登入 Yahoo 並同意，把驗證碼貼回來，會印出一串 refresh token。
3. **建立 GitHub 儲存庫**：把這個資料夾的內容全部放進去（建議用 private 儲存庫＋免費的 GitHub Pages 需 public；若要 private 請用 GitHub Pro 或改用 Cloudflare Pages）。
4. **加入三個 Secrets**：儲存庫 → Settings → Secrets and variables → Actions → New repository secret
   - `YAHOO_CLIENT_ID`
   - `YAHOO_CLIENT_SECRET`
   - `YAHOO_REFRESH_TOKEN`
5. **開啟網站**：Settings → Pages → Source 選 `Deploy from a branch`，Branch 選 `main` / root。
6. **第一次手動跑**：Actions → 更新 Fantasy 資料 → Run workflow。成功後 data.json 會被更新，網址是 `https://<帳號>.github.io/<儲存庫>/`。

之後每 4 小時自動更新。

## 注意

- 腳本是依 Yahoo 官方文件的格式寫的，**還沒有用你的真實帳號跑過**。第一次執行如果失敗，到 Actions 看紅字訊息，把訊息貼給 Claude 就能修。想看原始回應可在 workflow 加環境變數 `DEBUG_DIR=../debug`。
- 網站上的「本週陣容」類資料每次更新才會變；Yahoo 沒有的資料（例如 NBA 賽程）用 ESPN 公開賽程補。
- 近況（近 14 天）改用 Yahoo 的「近 30 天」數據，因為官方 API 只提供這個區間。
- 戰力排名現在是用每個已結束週的實際類別成績，每週和聯盟所有隊比，再取平均。
