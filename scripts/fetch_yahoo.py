"""抓 Yahoo Fantasy NBA 資料 -> data.json（格式與網站 index.html 相同）。
環境變數：YAHOO_CLIENT_ID, YAHOO_CLIENT_SECRET, YAHOO_REFRESH_TOKEN
可選：DEBUG_DIR（把原始回應存下來方便除錯）、OUT（輸出檔，預設 data.json）
"""
import datetime as dt, json, os, re, sys, urllib.request
from yahoo_api import Yahoo, as_list, stats_of

OUT = os.environ.get("OUT", "data.json")
STAT_ID = {0: "gp", 2: "min", 3: "fga", 4: "fgm", 5: "fg", 6: "fta", 7: "ftm", 8: "ft", 10: "tpm", 12: "pts",
           13: "oreb", 15: "reb", 16: "ast", 17: "stl", 18: "blk", 19: "to", 20: "at", 21: "pf", 27: "dd",
           9004003: "fgma", 9007006: "ftma"}
# 設定頁的類別顯示名稱 -> 網站使用的 key
CAT_BY_NAME = {"FGM": "fgm", "FG%": "fg", "FT%": "ft", "3PTM": "tpm", "3PM": "tpm", "PTS": "pts", "OREB": "oreb",
               "REB": "reb", "AST": "ast", "ST": "stl", "STL": "stl", "BLK": "blk", "TO": "to", "A/T": "at",
               "PF": "pf", "DD": "dd", "DD*": "dd"}
CAT_ORDER = ["fgm", "fg", "ft", "tpm", "pts", "oreb", "reb", "ast", "stl", "blk", "to", "pf", "at", "dd"]
TEAM_ALIAS = {"GS": "GSW", "NO": "NOP", "NY": "NYK", "SA": "SAS", "UTAH": "UTA", "WSH": "WAS", "PHO": "PHX",
              "BRK": "BKN", "CHO": "CHA"}
STAT_KEYS = ["gp", "mpg", "fgm", "fga", "ftm", "fta", "tpm", "pts", "oreb", "reb", "ast", "stl", "blk", "to", "pf", "dd", "at"]


def warn(*a):
    print("警告:", *a, file=sys.stderr)


def team_code(x):
    x = (x or "").upper()
    return TEAM_ALIAS.get(x, x)


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def parse_stats(plist, per_game=True):
    """把 player_stats 轉成場均。總計類型的資料除以 GP。"""
    raw = {}
    for s in plist:
        k = STAT_ID.get(int(s["stat_id"]))
        if not k:
            continue
        v = s.get("value")
        if k in ("fgma", "ftma"):
            m, a = (str(v).split("/") + ["0"])[:2]
            raw["fgm" if k == "fgma" else "ftm"], raw["fga" if k == "fgma" else "fta"] = num(m), num(a)
        else:
            raw[k] = num(v)
    gp = raw.get("gp", 0)
    out = {k: 0.0 for k in STAT_KEYS}
    out["gp"] = gp
    if gp > 0:
        for k in ("fgm", "fga", "ftm", "fta", "tpm", "pts", "oreb", "reb", "ast", "stl", "blk", "to", "pf", "dd"):
            out[k] = round(raw.get(k, 0) / gp, 3)
        out["mpg"] = round(raw["min"] / gp, 2) if "min" in raw else 0.0
    if "at" in raw:
        out["at"] = raw["at"]
    return out


def parse_player(p, with_pos=False):
    name = p.get("name", {}).get("full", "?")
    inj = (p.get("status") or "").upper()
    sp = p.get("selected_position")
    slot = sp.get("position", "") if isinstance(sp, dict) else ""
    return {"n": name, "nba": team_code(p.get("editorial_team_abbr")),
            "pos": (p.get("display_position") or "").replace("/", ","),
            "inj": {"DTD": "D", "GTD": "Q"}.get(inj, inj), "slot": slot, "rs": ""}


def players_with_stats(y, base, extra=""):
    """回傳 {player_key: (meta, season_stats, month_stats)}"""
    res = {}
    for typ in ("season", "lastmonth"):
        j = y.get(f"{base}/players/stats;type={typ}{extra}") if "?" not in base else None
        pl = as_list(find_players(j))
        for p in pl:
            p = unwrap(p)
            if not isinstance(p, dict) or "player_key" not in p:
                continue
            ent = res.setdefault(p["player_key"], [parse_player(p), None, None])
            st = parse_stats(stats_of(p.get("player_stats", {})))
            ent[1 if typ == "season" else 2] = st
    return res


def unwrap(p):
    return p["player"] if isinstance(p, dict) and isinstance(p.get("player"), dict) else p


def find_players(node):
    """在整理過的回應裡找 players 清單"""
    if isinstance(node, dict):
        if "players" in node:
            return node["players"]
        for v in node.values():
            r = find_players(v)
            if r is not None:
                return r
    elif isinstance(node, list):
        for v in node:
            r = find_players(v)
            if r is not None:
                return r
    return None


def find_key(node, key):
    if isinstance(node, dict):
        if key in node:
            return node[key]
        for v in node.values():
            r = find_key(v, key)
            if r is not None:
                return r
    elif isinstance(node, list):
        for v in node:
            r = find_key(v, key)
            if r is not None:
                return r
    return None


def finish_player(meta, s, l):
    if not s or s["gp"] <= 0:
        s = {k: 0.0 for k in STAT_KEYS}
    meta["s"] = s
    meta["l"] = l if l and l["gp"] > 0 else None
    return meta


def espn_games(start, end):
    """回傳 {NBA球隊: 場次}，用 ESPN 公開賽程"""
    url = ("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?limit=300&dates="
           f"{start.strftime('%Y%m%d')}-{end.strftime('%Y%m%d')}")
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            j = json.load(r)
    except Exception as e:  # noqa
        warn("ESPN 賽程失敗", e)
        return None
    cnt = {}
    for ev in j.get("events", []):
        for c in ev.get("competitions", []):
            for t in c.get("competitors", []):
                a = team_code(t.get("team", {}).get("abbreviation"))
                cnt[a] = cnt.get(a, 0) + 1
    return cnt


def main():
    y = Yahoo(os.environ["YAHOO_CLIENT_ID"], os.environ["YAHOO_CLIENT_SECRET"], os.environ["YAHOO_REFRESH_TOKEN"],
              os.environ.get("DEBUG_DIR"))
    # 1. 我的 NBA 聯盟（最新球季）
    j = y.get("users;use_login=1/games;game_codes=nba/leagues")
    games = as_list(find_key(j, "games"))
    games = [g for g in games if isinstance(g, dict) and "leagues" in g]
    if not games:
        sys.exit("找不到任何 NBA 聯盟")
    games.sort(key=lambda g: int(g.get("season", 0)))
    game = games[-1]
    leagues_meta = [l for l in as_list(game["leagues"]) if isinstance(l, dict)]
    game_key = game["game_key"]
    # 週的起迄日
    gw = y.get(f"game/{game_key}/game_weeks")
    weeks = {int(w["week"]): (dt.date.fromisoformat(w["start"]), dt.date.fromisoformat(w["end"]))
             for w in as_list(find_key(gw, "game_weeks")) if isinstance(w, dict) and "week" in w}
    out_leagues, name_stats = [], {}
    cur_week = None
    for lm in leagues_meta:
        lk = lm["league_key"]
        print("聯盟", lm.get("name"), lk)
        st = y.get(f"league/{lk}/settings")
        cats = []
        for c in as_list(find_key(st, "stat_categories") and find_key(st, "stat_categories").get("stats")):
            if not isinstance(c, dict) or str(c.get("is_only_display_stat", "0")) == "1":
                continue
            k = CAT_BY_NAME.get(str(c.get("display_name", "")).upper().replace("*", "")) or CAT_BY_NAME.get(c.get("display_name"))
            if k is None:
                warn("不認得的類別", c.get("display_name"))
            else:
                cats.append(k)
        cats = [k for k in CAT_ORDER if k in cats]
        if lm.get("scoring_type") != "head" or not cats:
            warn("略過非 H2H 類別制聯盟", lm.get("name"))
            continue
        week = int(lm.get("current_week") or 1)
        cur_week = cur_week or week
        # 2. 戰績
        sd = y.get(f"league/{lk}/standings")
        teams, me = [], None
        for t in as_list(find_key(sd, "teams")):
            if not isinstance(t, dict) or "team_key" not in t:
                continue
            tid = "t" + t["team_key"].split(".t.")[1]
            ot = t.get("team_standings", {}).get("outcome_totals", {})
            teams.append({"id": tid, "key": t["team_key"], "n": t.get("name", tid), "w": int(ot.get("wins", 0)),
                          "l": int(ot.get("losses", 0)), "t": int(ot.get("ties", 0)), "r": []})
            if str(t.get("is_owned_by_current_login", "0")) == "1":
                me = tid
        # 3. 每週歷史成績 + 本週對手
        hist, opp = [], None
        for w in range(1, week + 1):
            sb = y.get(f"league/{lk}/scoreboard;week={w}")
            row = {}
            for m in as_list(find_key(sb, "matchups")):
                if not isinstance(m, dict):
                    continue
                pair = []
                for t in as_list(find_key(m, "teams")):
                    if not isinstance(t, dict) or "team_key" not in t:
                        continue
                    tid = "t" + t["team_key"].split(".t.")[1]
                    pair.append(tid)
                    vals = {}
                    for s in stats_of(t.get("team_stats", {})):
                        k = STAT_ID.get(int(s["stat_id"]))
                        if k in cats:
                            vals[k] = num(s.get("value"))
                    row[tid] = vals
                if w == week and me in pair and len(pair) == 2:
                    opp = [p for p in pair if p != me][0]
            if w < week:  # 只放已結束的週
                hist.append({"w": w, "t": row})
        # 4. 名單與自由球員
        for t in teams:
            ps = players_with_stats(y, f"team/{t['key']}/roster")
            t["r"] = [finish_player(*v) for v in ps.values()]
            del t["key"]
        fa = {}
        for status, n in (("FA", 3), ("W", 1)):
            for i in range(n):
                for typ_i, typ in enumerate(("season", "lastmonth")):
                    j2 = y.get(f"league/{lk}/players;status={status};sort=AR;start={i*25};count=25/stats;type={typ}")
                    for p in as_list(find_players(j2)):
                        p = unwrap(p)
                        if not isinstance(p, dict) or "player_key" not in p:
                            continue
                        ent = fa.setdefault(p["player_key"], [parse_player(p), None, None, status])
                        ent[1 + typ_i] = parse_stats(stats_of(p.get("player_stats", {})))
        fa_list = []
        for meta, s, l, status in fa.values():
            meta["rs"] = "FA" if status == "FA" else "W"
            fa_list.append(finish_player(meta, s, l))
        for t in teams:
            for p in t["r"]:
                name_stats.setdefault(p["n"], p["s"])
        out_leagues.append({"id": lm["league_id"] if "league_id" in lm else lk, "name": lm.get("name", lk), "cats": cats,
                            "me": me, "opp": opp or next((t["id"] for t in teams if t["id"] != me), None),
                            "week": week, "teams": teams, "fa": fa_list, "hist": hist})
    # 5. 缺 AST/TO 的聯盟：用其他聯盟的同名球員補
    for L in out_leagues:
        if "at" in L["cats"] and ("ast" not in L["cats"] or "to" not in L["cats"]):
            for p in [q for t in L["teams"] for q in t["r"]] + L["fa"]:
                ref = name_stats.get(p["n"])
                for blk in (p["s"], p["l"]):
                    if not blk or blk["gp"] <= 0:
                        continue
                    if ref and ref["ast"] and ref["to"]:
                        blk["ast"], blk["to"] = ref["ast"], ref["to"]
                    else:
                        blk["to"] = round(blk["mpg"] * 0.085, 3)
                        blk["ast"] = round(blk.get("at", 0) * blk["to"], 3)
    # 6. NBA 賽程：從目前這一週起 8 週，依 Yahoo 週的起迄日
    if cur_week is None:
        sys.exit("沒有可用的聯盟資料")
    sched, wk_info = {}, []
    for i in range(8):
        w = cur_week + i
        if w not in weeks:
            break
        s, e = weeks[w]
        wk_info.append({"w": w, "start": s.isoformat(), "end": e.isoformat()})
        cnt = espn_games(max(s, dt.date.today()) if i == 0 else s, e)
        if cnt is None:
            continue
        for tm in set(list(cnt) + list(sched)):
            sched.setdefault(tm, [None] * 8)[i] = cnt.get(tm, 0)
    if not sched:
        sys.exit("賽程抓取失敗，不更新 data.json")
    for tm, arr in sched.items():
        sched[tm] = [3 if v is None else v for v in arr[:len(wk_info)]]
    data = {"generated": dt.datetime.now(dt.timezone.utc).isoformat(), "week": cur_week, "weeks": wk_info,
            "sched": sched, "leagues": out_leagues}
    # 驗證
    for L in out_leagues:
        n = len(L["teams"])
        rostered = sum(1 for t in L["teams"] if t["r"])
        bad = [p["n"] for t in L["teams"] for p in t["r"] if p["s"]["mpg"] > 48 or p["s"]["pts"] > 45]
        if rostered != n or not L["me"] or bad:
            sys.exit(f"驗證失敗 {L['name']}: 有名單 {rostered}/{n}, me={L['me']}, 異常={bad[:5]}")
    json.dump(data, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("完成，API 呼叫", y.calls, "次 ->", OUT)


if __name__ == "__main__":
    main()
