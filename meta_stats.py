"""Instagram + Facebook numbers via Meta's official Graph API -> data/social.json.
Needs env META_TOKEN: a Page access token (or a user token that can see the Page). Without it, does nothing.
Instagram must be a Creator/Business account linked to the Facebook Page."""
import datetime, json, os, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path
OUT = Path(__file__).parent / "data/social.json"
TOKEN = os.environ.get("META_TOKEN", "").strip()


def api(path, token=TOKEN, **q):
    url = f"https://graph.facebook.com/{path}?" + urllib.parse.urlencode({**q, "access_token": token})
    try:
        return json.load(urllib.request.urlopen(url, timeout=30))
    except urllib.error.HTTPError as e:  # Meta puts the reason in the body; never print the token
        raise RuntimeError(json.loads(e.read() or b"{}").get("error", {}).get("message", str(e))) from None


def main():
    if not TOKEN:
        print("meta: no META_TOKEN, skipped"); return
    fields = "id,name,followers_count,fan_count,instagram_business_account"
    try:  # Page token: /me is the Page
        page, token = api("me", fields=fields), TOKEN
    except RuntimeError:  # user token: pick the Page it manages
        p = api("me/accounts", fields=fields + ",access_token")["data"][0]
        page, token = p, p["access_token"]
    data = {"facebook": {"name": page.get("name"), "followers": page.get("followers_count") or page.get("fan_count")}}
    ig_id = (page.get("instagram_business_account") or {}).get("id")
    if ig_id:
        ig = api(ig_id, token, fields="username,followers_count,media_count")
        likes = comments = 0
        nxt = f"{ig_id}/media"
        q = {"fields": "like_count,comments_count", "limit": 100}
        for _ in range(10):  # up to 1,000 posts
            r = api(nxt, token, **q)
            for m in r.get("data", []):
                likes += m.get("like_count") or 0; comments += m.get("comments_count") or 0
            after = r.get("paging", {}).get("cursors", {}).get("after")
            if not r.get("paging", {}).get("next") or not after: break
            q["after"] = after
        views = None
        try:  # last 28 days, needs instagram_manage_insights
            now = datetime.datetime.now(datetime.timezone.utc)
            r = api(f"{ig_id}/insights", token, metric="views", period="day", metric_type="total_value",
                    since=int((now - datetime.timedelta(days=28)).timestamp()), until=int(now.timestamp()))
            views = r["data"][0]["total_value"]["value"]
        except Exception as e:
            print("meta: instagram views unavailable:", e)
        data["instagram"] = {"username": ig.get("username"), "followers": ig.get("followers_count"), "posts": ig.get("media_count"),
                             "likes": likes, "comments": comments, "views_28d": views}
    ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    data["fetched_at"] = datetime.datetime.now(ist).strftime("%Y-%m-%d %H:%M")
    OUT.write_text(json.dumps(data, indent=1), encoding="utf-8")
    print("meta:", data)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # a Meta hiccup must never stop the site update; old numbers stay
        print("meta failed, keeping previous numbers:", e); sys.exit(0)
