---
name: ai-news-collector
description: "جمع‌آوری و ارسال اخبار AI از 105+ منبع به تلگرام"
version: 1.0.0
tags: [news, telegram, ai, collector, rss, github]
---

# 🤖 AI News Collector

## مسیر فایل‌ها
```
/data/workspace/news/
├── collector.py      # جمع‌آوری اخبار
├── send_telegram.py  # ارسال به تلگرام
└── config.json       # تنظیمات AI
```

## اجرا

### جمع‌آوری + ارسال
```bash
cd /data/workspace/news
python collector.py && python send_telegram.py
```

### فقط جمع‌آوری
```bash
cd /data/workspace/news
python collector.py
```

### فقط ارسال
```bash
cd /data/workspace/news
python send_telegram.py
```

## منابع (105+)
- RSS فیدها (80+)
- Reddit (9 ساب‌ردیت)
- GitHub Trending
- HuggingFace Trending
- Product Hunt

## بخش‌ها
- 📰 اخبار AI
- 🔥 ترند گیتهاب
- 💡 ایده‌های پروژه
- 🆕 محصولات جدید

## کرون جاب
هر 12 ساعت:
```bash
cd /data/workspace/news && python collector.py && python send_telegram.py
```
