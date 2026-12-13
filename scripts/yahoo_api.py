"""Yahoo Fantasy API 的小工具：OAuth 換 token、呼叫、把 Yahoo 奇怪的 JSON 結構整理成一般 dict/list。"""
import base64, json, os, time, urllib.parse, urllib.request, urllib.error

TOKEN_URL = "https://api.login.yahoo.com/oauth2/get_token"
API = "https://fantasysports.yahooapis.com/fantasy/v2"


def _basic(cid, secret):
    return "Basic " + base64.b64encode(f"{cid}:{secret}".encode()).decode()


def token_request(cid, secret, data):
    req = urllib.request.Request(
        TOKEN_URL, data=urllib.parse.urlencode(data).encode(),
        headers={"Authorization": _basic(cid, secret), "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def norm(x):
    """Yahoo JSON: {"0":{..},"1":{..},"count":2} -> list；[{a:1},{b:2}] -> {a:1,b:2}；[{"stat":..},{"stat":..}] -> list。"""
    if isinstance(x, dict):
        if "count" in x and all(str(i) in x for i in range(int(x["count"]))) and x["count"] != "":
            try:
                return [norm(x[str(i)]) for i in range(int(x["count"]))]
            except (ValueError, TypeError):
                pass
        return {k: norm(v) for k, v in x.items()}
    if isinstance(x, list):
        items = [norm(i) for i in x]
        if len(items) > 1 and all(isinstance(i, dict) and len(i) == 1 for i in items):
            keys = {next(iter(i)) for i in items}
            if len(keys) == 1:
                k = keys.pop()
                return [i[k] for i in items]
        if all(isinstance(i, dict) for i in items):
            out = {}
            for i in items:
                out.update(i)
            return out
        return items
    return x


def as_list(x):
    if x is None or x == []:
        return []
    return x if isinstance(x, list) else [x]


def stats_of(obj):
    """從 player_stats / team_stats 取出 [{stat_id, value}]"""
    st = obj.get("stats") if isinstance(obj, dict) else None
    if st is None:
        return []
    if isinstance(st, dict) and "stat" in st:
        st = st["stat"]
    return [s for s in as_list(st) if isinstance(s, dict) and "stat_id" in s]


class Yahoo:
    def __init__(self, cid, secret, refresh, debug_dir=None):
        self.cid, self.secret, self.refresh = cid, secret, refresh
        self.access, self.exp = None, 0
        self.debug_dir = debug_dir
        self.calls = 0

    def _token(self):
        if self.access and time.time() < self.exp - 60:
            return self.access
        j = token_request(self.cid, self.secret, {
            "grant_type": "refresh_token", "refresh_token": self.refresh,
            "redirect_uri": "https://localhost"})
        self.access = j["access_token"]
        self.exp = time.time() + int(j.get("expires_in", 3600))
        if j.get("refresh_token"):
            self.refresh = j["refresh_token"]
        return self.access

    def get(self, path, retries=4):
        url = f"{API}/{path}{'&' if '?' in path else '?'}format=json"
        for a in range(retries):
            req = urllib.request.Request(url, headers={"Authorization": "Bearer " + self._token()})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    raw = json.load(r)
                self.calls += 1
                time.sleep(0.35)  # 對 Yahoo 客氣一點，避免限流
                if self.debug_dir:
                    os.makedirs(self.debug_dir, exist_ok=True)
                    fn = path.replace("/", "_").replace(";", "-").replace("=", "")[:120] + ".json"
                    json.dump(raw, open(os.path.join(self.debug_dir, fn), "w"), ensure_ascii=False)
                return norm(raw["fantasy_content"])
            except urllib.error.HTTPError as e:
                if e.code in (401,):
                    self.access = None
                if e.code in (429, 999, 502, 503, 401) and a < retries - 1:
                    time.sleep(10 * (a + 1))
                    continue
                raise RuntimeError(f"HTTP {e.code} for {path}: {e.read()[:300]!r}")
