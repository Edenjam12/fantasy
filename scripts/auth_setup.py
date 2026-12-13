"""只需在你自己的電腦上跑一次，用來取得 refresh token。
用法：python scripts/auth_setup.py <CLIENT_ID> <CLIENT_SECRET>
（Yahoo 應用程式的 Redirect URI 要填 https://localhost）
"""
import sys, urllib.parse
from yahoo_api import token_request

REDIRECT = "https://localhost"
cid, secret = sys.argv[1], sys.argv[2]
url = "https://api.login.yahoo.com/oauth2/request_auth?" + urllib.parse.urlencode(
    {"client_id": cid, "redirect_uri": REDIRECT, "response_type": "code", "language": "en-us"})
print("1. 用瀏覽器打開這個網址，登入 Yahoo 並按「同意」：\n\n" + url + "\n")
print("2. 同意後瀏覽器會跳到一個打不開的頁面（顯示無法連線是正常的）。")
print("   請把網址列整串網址複製下來貼在這裡。\n")
raw = input("貼上網址：").strip()
code = urllib.parse.parse_qs(urllib.parse.urlparse(raw).query).get("code", [raw])[0]
j = token_request(cid, secret, {"grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT})
print("\n成功。把下面這串存成 GitHub Secret「YAHOO_REFRESH_TOKEN」（不要貼給任何人）：\n")
print(j["refresh_token"])
