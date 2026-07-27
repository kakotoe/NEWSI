"""
AI Daily Digest — Telegram Sender (Professional Edition)
"""
import json, requests, time, sys, os, hashlib, re
from datetime import datetime, timezone, timedelta

env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
env = {}
if os.path.exists(env_path):
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")

bot_token = env.get("TELEGRAM_BOT_TOKEN", "")
chat_id = env.get("TELEGRAM_CHAT_ID", "")
if not bot_token or not chat_id:
    print("TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID not set")
    sys.exit(1)

print(f"Bot: {bot_token[:10]}...")
print(f"Chat: {chat_id}")

# ── سیستم ردیابی ارسال‌ها ──
SENT_TRACKER_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output", "sent_tracker.json")
SENT_MESSAGES_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output", "sent_messages.json")

def load_sent_tracker():
    if os.path.exists(SENT_TRACKER_PATH):
        try:
            with open(SENT_TRACKER_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            return {}
    return {}

def save_sent_tracker(tracker):
    cutoff = datetime.now(timezone.utc).timestamp() - 7 * 86400
    cleaned = {k: v for k, v in tracker.items() if isinstance(v, (int, float)) and v > cutoff}
    with open(SENT_TRACKER_PATH, "w", encoding="utf-8") as f:
        json.dump(cleaned, f, ensure_ascii=False)

def load_sent_messages():
    if os.path.exists(SENT_MESSAGES_PATH):
        try:
            with open(SENT_MESSAGES_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            return []
    return []

def save_sent_messages(msg_ids):
    # فقط ۱۰۰۰ پیام آخر نگه دار
    if len(msg_ids) > 1000:
        msg_ids = msg_ids[-1000:]
    with open(SENT_MESSAGES_PATH, "w", encoding="utf-8") as f:
        json.dump(msg_ids, f)

def item_sent_key(item, section="news"):
    url = item.get("url", "")
    title = item.get("title", "")[:50]
    return f"{section}:{hashlib.md5((url or title).encode()).hexdigest()[:12]}"

def was_already_sent(key, tracker):
    return key in tracker

def mark_as_sent(key, tracker):
    tracker[key] = datetime.now(timezone.utc).timestamp()

sent_tracker = load_sent_tracker()

# ── Sync با Supabase برای جلوگیری از تکرار ──
def sync_tracker_with_supabase():
    """آپدیت tracker با خبرهای موجود در Supabase"""
    try:
        sb_url = env.get("SUPABASE_URL", "")
        sb_key = env.get("SUPABASE_KEY", "")
        if not sb_url or not sb_key:
            return
        from supabase import create_client
        client = create_client(sb_url, sb_key)
        result = client.table('news_items').select('url').execute()
        now_ts = datetime.now(timezone.utc).timestamp()
        added = 0
        for item in result.data:
            url = item.get('url', '')
            if url:
                key = f"news:{hashlib.md5(url.encode()).hexdigest()[:12]}"
                if key not in sent_tracker:
                    sent_tracker[key] = now_ts
                    added += 1
        if added > 0:
            save_sent_tracker(sent_tracker)
            print(f"🔄 synced {added} items from Supabase")
    except Exception as e:
        print(f"⚠️ sync error: {e}")

sync_tracker_with_supabase()

with open("output/daily_digest.json", "r", encoding="utf-8") as f:
    data = json.load(f)
items = data["items"]

now = datetime.now(timezone.utc)

def parse_date(pub):
    if not pub: return None
    try:
        if "T" in str(pub):
            return datetime.fromisoformat(str(pub).replace("Z", "+00:00"))
        else:
            from email.utils import parsedate_to_datetime
            return parsedate_to_datetime(pub)
    except: return None

def relative_time(pub_dt):
    if not pub_dt: return ""
    if pub_dt.tzinfo is None:
        pub_dt = pub_dt.replace(tzinfo=timezone.utc)
    diff = now - pub_dt
    hours = int(diff.total_seconds() / 3600)
    if hours < 1: return "همین الان"
    elif hours < 24: return f"{hours}س پیش"
    else: return f"{int(hours/24)}ر پیش"

def gregorian_to_jalali(gy, gm, gd):
    g_d_m = [0,31,59,90,120,151,181,212,243,273,304,334]
    gy2 = gy + 1 if gm > 2 else gy
    days = 355666 + (365*gy) + ((gy2+3)//4) - ((gy2+99)//100) + ((gy2+399)//400) + gd + g_d_m[gm-1]
    jy = -1595 + (33*(days//12053))
    days %= 12053
    jy += 4*(days//1461)
    days %= 1461
    if days > 365:
        jy += (days-1)//365
        days = (days-1)%365
    if days < 186:
        jm = 1 + (days//31)
        jd = 1 + (days%31)
    else:
        jm = 7 + ((days-186)//30)
        jd = 1 + ((days-186)%30)
    return jy, jm, jd

MONTHS_FA = ["","فروردین","اردیبهشت","خرداد","تیر","مرداد","شهریور","مهر","آبان","آذر","دی","بهمن","اسفند"]

def fmt_jalali(dt):
    if not dt: return ""
    jy,jm,jd = gregorian_to_jalali(dt.year, dt.month, dt.day)
    return f"{jd} {MONTHS_FA[jm]} {jy}"

def fmt_jalali_short(dt):
    if not dt: return ""
    jy,jm,jd = gregorian_to_jalali(dt.year, dt.month, dt.day)
    return f"{jd}/{jm:02d}/{jy}"

def strip_html(text):
    """حذف تگ‌های HTML از متن — مقاوم در برابر HTML خراب"""
    if not text:
        return ""
    text = str(text)
    # حذف تگ‌های خراب مثل <a href="... بدون >
    text = re.sub(r'<a\s+href=["\'][^"\']*["\']?\s*', '', text)
    text = re.sub(r'<[^>]*>', '', text)
    text = re.sub(r'&amp;', '&', text)
    text = re.sub(r'&lt;', '<', text)
    text = re.sub(r'&gt;', '>', text)
    text = re.sub(r'&quot;', '"', text)
    text = re.sub(r'&#39;', "'", text)
    text = re.sub(r'&nbsp;', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text

def send_msg(text, preview=False):
    """ارسال پیام با HTML — fallback به plain text — برمیگردونه message_id"""
    try:
        r = requests.post(f"https://api.telegram.org/bot{bot_token}/sendMessage",
            json={"chat_id":chat_id,"text":text,"parse_mode":"HTML","disable_web_page_preview":not preview}, timeout=10)
        data = r.json()
        if data.get("ok"):
            msg_id = data["result"]["message_id"]
            all_sent_ids.append(msg_id)
            return msg_id
        # fallback
        plain = re.sub(r'<[^>]+>', '', text)
        r2 = requests.post(f"https://api.telegram.org/bot{bot_token}/sendMessage",
            json={"chat_id":chat_id,"text":plain,"disable_web_page_preview":not preview}, timeout=10)
        data2 = r2.json()
        if data2.get("ok"):
            msg_id = data2["result"]["message_id"]
            all_sent_ids.append(msg_id)
            return msg_id
        return None
    except:
        return None

# لیست message_id های ارسال‌شده
all_sent_ids = load_sent_messages()

RLM = "\u200F"
LRM = "\u200E"

# ══════════════════════════════════════════════
# بخش ۱: خبرهای AI
# ══════════════════════════════════════════════
stats = data["stats"]

# شمارش خبرهای جدید
news_new = 0
for item in items[:30]:
    skey = item_sent_key(item, "news")
    if not was_already_sent(skey, sent_tracker):
        news_new += 1

news_sent = 0
news_skipped = 0

if news_new > 0:
    # هدر حرفه‌ای
    header = f"""🤖 <b>خبرنامه هوش مصنوعی</b>
📅 {fmt_jalali(now)} | {data['date']}
━━━━━━━━━━━━━━━━
📊 {stats['total_sources']} منبع فعال · {news_new} خبر جدید"""
    send_msg(header)
    time.sleep(1.5)

    for item in items[:30]:
        skey = item_sent_key(item, "news")
        if was_already_sent(skey, sent_tracker):
            news_skipped += 1
            continue

        score = item.get("importance_score", 0)
        headline = strip_html(item.get("headline_fa", item.get("title", "")))
        summary = strip_html(item.get("summary_fa", ""))
        why = strip_html(item.get("why_it_matters", ""))
        url = item.get("url", "")
        src = item.get("source", "")
        viral = item.get("viral_potential", "")
        opp = item.get("opportunity", "no")
        tags = item.get("tags", [])
        pub_dt = parse_date(item.get("published_at", ""))
        rel = relative_time(pub_dt)

        # بج امتیاز
        if score >= 9: badge = "🔴"
        elif score >= 8: badge = "🟡"
        elif score >= 7: badge = "🟢"
        else: badge = "⚪"

        # بج وایرال
        viral_badge = {"high": " 🔥", "medium": " 📈"}.get(viral, "")

        # فرصت
        opp_line = ""
        if str(opp).startswith("yes"):
            ot = str(opp).replace("yes — ","").replace("yes - ","").replace("yes","").strip()
            if ot:
                opp_line = f"\n⚡ <i>{LRM}{ot}{RLM}</i>"

        # تگ‌ها
        tag_line = ""
        if tags:
            tag_line = "\n" + " ".join(f"#{t.replace(' ','_')}" for t in tags[:4])

        # ساخت پیام نهایی — فرمت کارتی حرفه‌ای
        lines = []
        # هدر بج
        lines.append(f"{badge} <b>{score}/۱۰</b>{viral_badge} · <code>{LRM}{src}{RLM}</code> · {rel}")
        lines.append("")
        # عنوان لینک‌دار
        if url:
            lines.append(f'<b><a href="{url}">{headline}</a></b>')
        else:
            lines.append(f"<b>{headline}</b>")
        lines.append("")
        # نقل‌قول برجسته (blockquote)
        if summary and len(summary) > 20:
            lines.append(f"<blockquote>{summary[:300]}</blockquote>")
        # نکته کلیدی
        if why and len(why) > 10:
            lines.append(f"💡 <i>{why[:200]}</i>")
        # فرصت
        if opp_line:
            lines.append(opp_line)
        # تگ‌ها
        if tag_line:
            lines.append(tag_line)
        # لینک منبع
        if url:
            lines.append(f'🔗 <a href="{url}">منبع</a>')

        text = "\n".join(lines)
        ok = send_msg(text)
        if ok:
            news_sent += 1
            mark_as_sent(skey, sent_tracker)
            print(f"  ok [{score}] {headline[:40]}")
        else:
            print(f"  err [{score}] {headline[:40]}")
        time.sleep(1.5)

    # فوتر خبرها
    footer_parts = [f"📬 {news_sent} خبر ارسال شد"]
    if news_skipped > 0:
        footer_parts.append(f"⏭️ {news_skipped} تکراری")
    footer_text = "\n".join(footer_parts)
    send_msg(f"\n╰━━━━━━━━━━━━━━━━╯\n\n{footer_text}\n\n🤖✨ <i>خبرنامه هوش مصنوعی | هر روز تازه</i> 🌟")
    print(f"\n{news_sent} news sent")
else:
    print("no new news items")

# ══════════════════════════════════════════════
# بخش ۲: پروژه‌های ترند گیتهاب
# ══════════════════════════════════════════════
gh_trending = data.get("github_trending", [])
gh_sent = 0
gh_skipped = 0

if gh_trending:
    gh_new = 0
    for repo in gh_trending[:15]:
        gkey = item_sent_key(repo, "github")
        if not was_already_sent(gkey, sent_tracker):
            gh_new += 1

    if gh_new > 0:
        time.sleep(1.5)
        gh_header = f"""🔥 <b>پروژه‌های متن‌باز ترند</b>
📅 {fmt_jalali(now)}
━━━━━━━━━━━━━━━━
⭐ {gh_new} پروژه جدید از GitHub"""
        send_msg(gh_header)
        time.sleep(1.5)

        for i, repo in enumerate(gh_trending[:15], 1):
            gkey = item_sent_key(repo, "github")
            if was_already_sent(gkey, sent_tracker):
                gh_skipped += 1
                continue

            name = repo.get("name", "")
            desc = strip_html(repo.get("description", ""))
            stars = repo.get("stars", "?")
            stars_today = repo.get("stars_today", "")
            lang = repo.get("language", "")
            url = repo.get("url", "")

            lang_badge = {
                "Python": "🐍", "JavaScript": "🟡", "TypeScript": "🔷",
                "Rust": "🦀", "Go": "🔵", "C++": "⚙️", "Java": "☕",
                "C#": "🟣", "Kotlin": "🟠", "Swift": "🍎", "Ruby": "💎",
                "Shell": "🖥️",
            }.get(lang, "📄")

            stars_text = f"⭐ {stars}"
            if stars_today:
                stars_text += f" ({LRM}{stars_today}{RLM})"

            lines = []
            if url:
                lines.append(f'{lang_badge} <b><a href="{url}">{LRM}{name}{RLM}</a></b>')
            else:
                lines.append(f'{lang_badge} <b>{LRM}{name}{RLM}</b>')
            lines.append(f"{stars_text} · {LRM}{lang}{RLM}")
            if desc:
                lines.append(f"<blockquote>{desc[:200]}</blockquote>")
            if url:
                lines.append(f'🔗 <a href="{url}">مشاهده</a>')

            text = "\n".join(lines)
            ok = send_msg(text)
            if ok:
                gh_sent += 1
                mark_as_sent(gkey, sent_tracker)
                print(f"  gh ok [{i}] {name[:40]}")
            else:
                print(f"  gh err [{i}] {name[:40]}")
            time.sleep(1.5)

        send_msg(f"\n╰━━━━━━━━━━━━━━━━╯\n\n📦 {gh_sent} پروژه ارسال شد\n\n🔥⭐ <i>پروژه‌های متن‌باز ترند | روزانه</i> 🚀💎")
        print(f"\n{gh_sent} github sent")
    else:
        print("no new github projects")

# ══════════════════════════════════════════════
# بخش ۳: ایده‌های پروژه
# ══════════════════════════════════════════════
project_ideas = data.get("project_ideas", [])
ideas_sent = 0
ideas_skipped = 0

TYPE_LABELS = {
    "request": "💡 درخواست ساخت",
    "trending_demo": "🚀 دموی ترند AI",
    "new_product": "🆕 محصول جدید",
}

SOURCE_LABELS = {
    "r/SomebodyMakeThis": "درخواست‌های ساخت",
    "r/AppIdeas": "ایده‌های اپلیکیشن",
    "r/SideProject": "پروژه‌های جانبی",
    "r/InternetIsBeautiful": "سایت‌های جالب",
    "HuggingFace Spaces": "دموهای هوش مصنوعی",
}

if project_ideas:
    # جدا کردن Product Hunt از بقیه ایده‌ها
    product_hunt = [i for i in project_ideas if i.get("source") == "Product Hunt"]
    other_ideas = [i for i in project_ideas if i.get("source") != "Product Hunt"]

    # ── بخش محصولات جدید (Product Hunt) ──
    ph_new = 0
    for idea in product_hunt[:5]:
        ikey = item_sent_key(idea, "product_hunt")
        if not was_already_sent(ikey, sent_tracker):
            ph_new += 1

    if ph_new > 0:
        time.sleep(1.5)
        ph_header = f"""🆕 <b>محصولات جدید</b>
📅 {fmt_jalali(now)}
━━━━━━━━━━━━━━━━
🛒 {ph_new} محصول جدید از Product Hunt"""
        send_msg(ph_header)
        time.sleep(1.5)

        ph_sent = 0
        for idea in product_hunt[:5]:
            ikey = item_sent_key(idea, "product_hunt")
            if was_already_sent(ikey, sent_tracker):
                continue

            title = strip_html(idea.get("title", ""))
            desc = strip_html(idea.get("description", ""))
            url = idea.get("url", "")

            lines = []
            lines.append("🆕 <b>محصول جدید</b>")
            if url:
                lines.append(f'<b><a href="{url}">{title[:120]}</a></b>')
            else:
                lines.append(f"<b>{title[:120]}</b>")
            if desc and len(desc) > 15:
                lines.append(f"<blockquote>{desc[:200]}</blockquote>")
            if url:
                lines.append(f'🔗 <a href="{url}">مشاهده</a>')

            text = "\n".join(lines)
            ok = send_msg(text)
            if ok:
                ph_sent += 1
                mark_as_sent(ikey, sent_tracker)
                print(f"  product ok {title[:40]}")
            else:
                print(f"  product err {title[:40]}")
            time.sleep(1.5)

        send_msg(f"\n╰━━━━━━━━━━━━━━━━╯\n\n🛒 {ph_sent} محصول ارسال شد\n\n🆕🎯 <i>محصولات جدید | Product Hunt</i> ✨🛒")
        print(f"\n{ph_sent} products sent")
    else:
        print("no new products")

    # ── بخش ایده‌ها (Reddit + HF Spaces) ──
    by_source = {}
    for idea in other_ideas:
        src = idea.get("source", "Other")
        by_source.setdefault(src, []).append(idea)

    # شمارش جدید
    ideas_new = 0
    for src, src_items in by_source.items():
        for idea in src_items[:5]:
            ikey = item_sent_key(idea, "ideas")
            if not was_already_sent(ikey, sent_tracker):
                ideas_new += 1

    if ideas_new > 0:
        time.sleep(1.5)
        ideas_header = f"""💡 <b>ایده‌های پروژه</b>
📅 {fmt_jalali(now)}
━━━━━━━━━━━━━━━━
🎯 {ideas_new} ایده جدید برای ساختن"""
        send_msg(ideas_header)
        time.sleep(1.5)

        for src, src_items in by_source.items():
            fa_src = SOURCE_LABELS.get(src, src)
            has_new = False
            for idea in src_items[:5]:
                ikey = item_sent_key(idea, "ideas")
                if not was_already_sent(ikey, sent_tracker):
                    has_new = True
                    break

            if has_new:
                send_msg(f"<b>📂 {fa_src}</b>")
                time.sleep(0.8)

            for idea in src_items[:5]:
                ikey = item_sent_key(idea, "ideas")
                if was_already_sent(ikey, sent_tracker):
                    ideas_skipped += 1
                    continue

                title = strip_html(idea.get("title", ""))
                desc = strip_html(idea.get("description", ""))
                url = idea.get("url", "")
                idea_type = idea.get("type", "")
                type_label = TYPE_LABELS.get(idea_type, "📌 ایده")

                lines = []
                lines.append(f"{type_label}")
                # عنوان + لینک
                if url:
                    lines.append(f'<b><a href="{url}">{title[:120]}</a></b>')
                else:
                    lines.append(f"<b>{title[:120]}</b>")
                # توضیح
                if desc and len(desc) > 15:
                    lines.append(f"<blockquote>{desc[:200]}</blockquote>")
                # لینک جداگانه اگه url باشه
                if url:
                    lines.append(f'🔗 <a href="{url}">مشاهده</a>')

                text = "\n".join(lines)
                ok = send_msg(text)
                if ok:
                    ideas_sent += 1
                    mark_as_sent(ikey, sent_tracker)
                    print(f"  idea ok [{src}] {title[:40]}")
                else:
                    print(f"  idea err [{src}] {title[:40]}")
                time.sleep(1.5)

        send_msg(f"\n╰━━━━━━━━━━━━━━━━╯\n\n💡 {ideas_sent} ایده ارسال شد\n\n🚀🌈 <i>ایده‌های پروژه | هر روز الهام‌بخش</i> 💡✨")
        print(f"\n{ideas_sent} ideas sent")
    else:
        print("no new project ideas")

# ══════════════════════════════════════════════
# ذخیره و خلاصه
# ══════════════════════════════════════════════
save_sent_tracker(sent_tracker)

# شمارش نهایی
ph_sent_final = ph_sent if 'ph_sent' in dir() else 0
ideas_skipped_final = ideas_skipped if 'ideas_skipped' in dir() else 0
total_sent = news_sent + gh_sent + ph_sent_final + ideas_sent
total_skipped = news_skipped + gh_skipped + ideas_skipped_final

# اگه هیچ خبر جدیدی نبود
if total_sent == 0 and total_skipped > 0:
    no_new = f"""📭 <b>خبر جدیدی نیست</b>
📅 {fmt_jalali(now)}
╰━━━━━━━━━━━━━━━━╯
{total_skipped} آیتم قبلاً ارسال شده
🔄 برای دریافت خبرهای تازه، collector رو اجرا کن

🤖✨ <i>خبرنامه هوش مصنوعی</i> 🌟"""
    send_msg(no_new)
    print(f"\n📭 no new items — {total_skipped} duplicates")
elif total_skipped > 0:
    print(f"\n⏭️ {total_skipped} duplicates skipped")

print(f"\n✅ done — {total_sent} sent, {total_skipped} skipped")

# ذخیره message_id ها برای پاکسازی بعدی
save_sent_messages(all_sent_ids)
print(f"💾 {len(all_sent_ids)} message_ids saved")

# تحلیل فرصت‌ها — ارسال به ادمین
if total_sent > 0:
    print("\n🎯 تحلیل فرصت‌ها...")
    try:
        os.system(f"python {os.path.join(os.path.dirname(os.path.abspath(__file__)), 'analyze_opportunities.py')}")
    except Exception as e:
        print(f"⚠️ تحلیل فرصت‌ها خطا: {e}")
