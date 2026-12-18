# 🧅 Tor Bridge Finder & Circuit Optimizer

## ابزار حرفه‌ای تست و بهینه‌سازی پل‌های Tor

<div dir="rtl">

### 🎯 ویژگی‌های کلیدی

#### 1️⃣ Bridge Finder (پیداکننده پل)
- ✅ تست همزمان و async تعداد نامحدود پل
- ✅ پشتیبانی کامل از obfs4 و webtunnel
- ✅ اندازه‌گیری دقیق latency (میلی‌ثانیه)
- ✅ تشخیص هوشمند پل‌های مرده/زنده
- ✅ رتبه‌بندی خودکار بر اساس سرعت
- ✅ آمار تفکیک شده به تفکیک نوع پل

#### 2️⃣ Circuit Optimizer (بهینه‌ساز مسیر)
- ✅ تحلیل جامع کیفیت پل‌ها
- ✅ پیشنهاد هوشمند بهترین پل‌ها
- ✅ تولید خودکار کانفیگ torrc کامل
- ✅ آمار و گزارش‌های تخصصی
- ✅ بررسی وجود ClientTransportPlugin ها
- ✅ هشدارهای امنیتی و بهینه‌سازی

---

## 📦 نصب و پیش‌نیازها

### نیازمندی‌ها
```bash
# Python 3.7 یا بالاتر
python3 --version

# پکیج‌های مورد نیاز (استاندارد Python)
# asyncio, json, pathlib - همه built-in هستند
```

### نصب pluginهای Transport

#### obfs4proxy
```bash
# Debian/Ubuntu
sudo apt update
sudo apt install obfs4proxy

# Arch Linux
sudo pacman -S obfs4proxy

# از سورس
go get gitlab.torproject.org/tpo/anti-censorship/pluggable-transports/lyrebird.git/cmd/obfs4proxy
```

#### webtunnel
```bash
# دانلود binary از:
# https://gitlab.torproject.org/tpo/anti-censorship/pluggable-transports/webtunnel

# نصب در مسیر:
sudo cp webtunnel /usr/local/bin/
sudo chmod +x /usr/local/bin/webtunnel
```

#### بررسی نصب
```bash
which obfs4proxy
# خروجی: /usr/local/bin/obfs4proxy

which webtunnel  
# خروجی: /usr/local/bin/webtunnel
```

---

## 🚀 راهنمای استفاده

### استفاده پایه

#### 1. دریافت پل‌های Tor

**روش ۱: از سایت Tor Project**
```
https://bridges.torproject.org/
```

**روش ۲: از طریق Email**
```
به آدرس: bridges@torproject.org
موضوع: (خالی)
متن: get bridges
```

**روش ۳: از Telegram**
```
ربات: @GetBridgesBot
دستور: /start
```

#### 2. ذخیره پل‌ها در فایل

فایلی با نام `my_bridges.txt` بسازید:

```text
# پل‌های obfs4
obfs4 192.95.36.142:443 CDF2E852BF539B82BD10E27E9115A31734E378C2 cert=qUVQ0srL1JI/vO6V6m/24anYXiJD3QP2HgzUKQtQ7GRqqUvs7P+tG43RtAqdhLOALP7DJQ iat-mode=1

# پل‌های webtunnel
webtunnel 141.148.72.33:443 B9CFEC17E6FE3A2B0CF9D59BA54C62DC5081E2F0 url=https://tahiti.cocodude.com.au/
```

#### 3. تست پل‌ها

```bash
# تست ساده
./tor_optimizer.py -f my_bridges.txt

# با timeout سفارشی (15 ثانیه)
./tor_optimizer.py -f my_bridges.txt -t 15

# نمایش 10 پل برتر
./tor_optimizer.py -f my_bridges.txt -n 10

# حالت ساکت
./tor_optimizer.py -f my_bridges.txt --quiet
```

#### 4. تولید کانفیگ torrc

```bash
# تولید کانفیگ با نام پیش‌فرض
./tor_optimizer.py -f my_bridges.txt --generate-config

# تولید با نام دلخواه
./tor_optimizer.py -f my_bridges.txt --generate-config --config-name my_torrc
```

#### 5. اعمال کانفیگ به Tor

```bash
# برای کاربر root
sudo cat torrc_bridges >> /etc/tor/torrc

# برای کاربر عادی
cat torrc_bridges >> ~/.torrc

# ریستارت Tor
sudo systemctl restart tor

# بررسی وضعیت
sudo systemctl status tor
```

#### 6. مانیتورینگ با nyx

```bash
# نصب nyx
sudo apt install nyx

# اجرا
sudo nyx

# یا
nyx
```

---

## 🎨 مثال‌های خروجی

### خروجی تست موفق

```
╔════════════════════════════════════════════════════════════════════╗
║                                                                    ║
║          🧅 Tor Bridge Finder & Circuit Optimizer 🚀              ║
║                                                                    ║
║               ابزار تست و بهینه‌سازی پل‌های Tor                   ║
║                                                                    ║
╚════════════════════════════════════════════════════════════════════╝

Version 1.0 | Support: obfs4, webtunnel | Python 3.7+

✓ 12 پل از فایل خوانده شد: bridges.txt

======================================================================
🔍 شروع تست پل‌ها...
======================================================================

Testing obfs4      bridge: 192.95.36.142  :443  ... ✓ Alive (145ms)
Testing obfs4      bridge: 193.11.166.194 :27015... ✓ Alive (234ms)
Testing webtunnel  bridge: 141.148.72.33  :443  ... ✓ Alive (312ms)
...

======================================================================
📊 خلاصه نتایج
======================================================================

  ● تعداد کل پل‌ها:          12
  ● پل‌های زنده:            8 (66.7%)
  ● پل‌های مرده:            4

  ● میانگین latency:        198ms
  ● کمترین latency:         145ms
  ● بیشترین latency:        312ms

  ▸ obfs4 bridges:          5 زنده / 7 کل
  ▸ webtunnel bridges:      3 زنده / 5 کل

──────────────────────────────────────────────────────────────────────
🏆 بهترین 5 پل (بر اساس latency)
──────────────────────────────────────────────────────────────────────

  1. 🔷 obfs4      │ 192.95.36.142  :443   │  145ms
  2. 🔷 obfs4      │ 193.11.166.194 :27015 │  234ms
  3. 🌐 webtunnel  │ 141.148.72.33  :443   │  312ms
  ...

======================================================================
💡 پیشنهادها و توصیه‌ها
======================================================================

  ✅ Latency عالی: 198ms
  ✅ ترکیب خوبی از obfs4 و webtunnel دارید
     → بهترین تعادل بین سرعت و امنیت

✓ نتایج در فایل ذخیره شد: bridge_results.json

✓ Torrc config generated: /home/user/torrc_bridges

📝 To use this config:
   1. sudo cat /home/user/torrc_bridges >> /etc/tor/torrc
   2. sudo systemctl restart tor
   3. nyx  # to monitor

======================================================================
💡 نکته: برای مانیتورینگ realtime از nyx استفاده کنید
   sudo apt install nyx && nyx
======================================================================
```

### فایل کانفیگ تولید شده (torrc_bridges)

```conf
======================================================================
# Tor Bridge Configuration
# Generated by Tor Bridge Finder & Circuit Optimizer
# Date: 2024-02-16 14:30:45
# Total bridges: 5
======================================================================

# Enable bridge mode
UseBridges 1

# Client Transport Plugins
# Make sure these binaries exist on your system
# ✓ obfs4proxy: /usr/local/bin/obfs4proxy
ClientTransportPlugin obfs4 exec /usr/local/bin/obfs4proxy
# ✓ webtunnel: /usr/local/bin/webtunnel
ClientTransportPlugin webtunnel exec /usr/local/bin/webtunnel

----------------------------------------------------------------------
# obfs4 Bridges (3 bridges)
----------------------------------------------------------------------

# Bridge 1 - Latency: 145ms
Bridge obfs4 192.95.36.142:443 CDF2E852BF539B82BD10E27E9115A31734E378C2 cert=qUVQ0srL1JI/vO6V6m/24anYXiJD3QP2HgzUKQtQ7GRqqUvs7P+tG43RtAqdhLOALP7DJQ iat-mode=1

# Bridge 2 - Latency: 234ms
Bridge obfs4 193.11.166.194:27015 2D82C2E354D531A68469ADF7F878FA6060C6BACA cert=4TLQPJrTSaDffMK7Nbao6LC7G9OW/NHkUwIdjLSS3KYf0Nv4/nQiiI8dY2TcsQx01NniOg iat-mode=0

----------------------------------------------------------------------
# webtunnel Bridges (2 bridges)
----------------------------------------------------------------------

# Bridge 1 - Latency: 312ms
Bridge webtunnel 141.148.72.33:443 B9CFEC17E6FE3A2B0CF9D59BA54C62DC5081E2F0 url=https://tahiti.cocodude.com.au/

======================================================================
# Installation Instructions
======================================================================

# 1. Make sure transport plugins are installed:
#    - obfs4proxy: apt install obfs4proxy
#    - webtunnel: Download from torproject.org

# 2. Copy this config to your torrc:
#    sudo cat torrc_bridges >> /etc/tor/torrc
#    OR: cat torrc_bridges >> ~/.torrc

# 3. Restart Tor:
#    sudo systemctl restart tor

# 4. Monitor with nyx:
#    nyx
```

---

## ⚙️ گزینه‌های کامل

```
استفاده: tor_optimizer.py [-h] [-f FILE] [-t TIMEOUT] [-n TOP_N] 
                          [-o OUTPUT] [--generate-config] 
                          [--config-name CONFIG_NAME] [--quiet]
                          [--obfs4-only] [--webtunnel-only]

آرگومان‌ها:
  -h, --help            نمایش راهنما
  -f, --file FILE       مسیر فایل حاوی پل‌ها
  -t, --timeout TIMEOUT timeout اتصال (پیش‌فرض: 10 ثانیه)
  -n, --top-n TOP_N     تعداد بهترین پل‌ها (پیش‌فرض: 5)
  -o, --output OUTPUT   مسیر فایل JSON خروجی
  --generate-config     تولید فایل torrc
  --config-name NAME    نام فایل torrc
  --quiet               حالت ساکت
  --obfs4-only         فقط تست obfs4
  --webtunnel-only     فقط تست webtunnel
```

### مثال‌های کاربردی

```bash
# تست سریع 20 پل با timeout 5 ثانیه
./tor_optimizer.py -f bridges.txt -t 5 -n 20

# ذخیره نتایج در فایل سفارشی
./tor_optimizer.py -f bridges.txt -o my_results.json

# فقط پل‌های obfs4
./tor_optimizer.py -f bridges.txt --obfs4-only

# فقط webtunnel با کانفیگ سفارشی
./tor_optimizer.py -f bridges.txt --webtunnel-only --generate-config --config-name webtunnel_only

# حالت خودکار برای script
./tor_optimizer.py -f bridges.txt --quiet --generate-config
```

---

## 📊 فایل خروجی JSON

فرمت کامل `bridge_results.json`:

```json
{
  "results": [
    {
      "type": "obfs4",
      "ip": "192.95.36.142",
      "port": 443,
      "fingerprint": "CDF2E852BF539B82BD10E27E9115A31734E378C2",
      "cert": "cert=...",
      "iat_mode": "iat-mode=1",
      "raw": "obfs4 192.95.36.142:443 ...",
      "alive": true,
      "latency": 145.23,
      "tested_at": "2024-02-16T14:30:45.123456"
    }
  ],
  "statistics": {
    "total": 12,
    "alive": 8,
    "dead": 4,
    "obfs4_alive": 5,
    "webtunnel_alive": 3,
    "success_rate": 66.7,
    "avg_latency": 198.45,
    "min_latency": 145.23,
    "max_latency": 312.89
  },
  "suggestions": {
    "summary": {...},
    "by_type": {...},
    "recommended_bridges": [...],
    "tips": [...],
    "warnings": [...]
  },
  "tested_at": "2024-02-16T14:30:45.123456"
}
```

---

## 🔐 نکات امنیتی

### ⚠️ هشدارهای مهم

1. **منبع پل‌ها**
   - فقط از منابع رسمی Tor استفاده کنید
   - پل‌های ناشناس را تست نکنید
   - از سایت‌های غیررسمی پل نگیرید

2. **اشتراک‌گذاری**
   - پل‌های خود را علنی share نکنید
   - از screenshot پل‌ها در شبکه‌های اجتماعی خودداری کنید

3. **بروزرسانی**
   - به طور منظم پل‌های جدید دریافت کنید
   - نسخه Tor را آپدیت نگه دارید
   - pluginهای transport را بروز کنید

4. **تست محدودیت‌ها**
   - این ابزار فقط connectivity را تست می‌کند
   - امنیت پل را تست نمی‌کند
   - برای ارزیابی امنیتی به متخصصان مراجعه کنید

---

## 🛠️ عیب‌یابی

### مشکلات رایج

#### 1. همه پل‌ها مرده نشان داده می‌شوند

**علل احتمالی:**
- فیلترینگ شبکه
- مشکل DNS
- پل‌های قدیمی یا غیرفعال

**راه‌حل:**
```bash
# دریافت پل‌های جدید
# تست با timeout بالاتر
./tor_optimizer.py -f bridges.txt -t 20

# بررسی اتصال اینترنت
ping 8.8.8.8
```

#### 2. obfs4proxy پیدا نمی‌شود

```bash
# نصب obfs4proxy
sudo apt install obfs4proxy

# بررسی مسیر
which obfs4proxy

# اگر در مسیر دیگری نصب شده:
# فایل را ویرایش کنید و مسیر را تغییر دهید
```

#### 3. Permission denied

```bash
# اجازه اجرا بدهید
chmod +x tor_optimizer.py

# یا با python اجرا کنید
python3 tor_optimizer.py -f bridges.txt
```

#### 4. خطای Timeout

```bash
# timeout را افزایش دهید
./tor_optimizer.py -f bridges.txt -t 30

# یا در شبکه دیگری تست کنید
```

---

## 🚀 توسعه بیشتر

### ویژگی‌های آینده

#### نسخه 2.0 (پیشنهادی)

1. **Bandwidth Testing**
   ```python
   # تست سرعت واقعی دانلود/آپلود
   - اندازه‌گیری throughput
   - تست stability
   ```

2. **GeoIP Integration**
   ```python
   # نمایش موقعیت جغرافیایی
   - کشور و شهر پل
   - فاصله تا کاربر
   - بهینه‌سازی بر اساس location
   ```

3. **Auto-Rotation**
   ```python
   # تعویض خودکار پل‌ها
   - شناسایی پل‌های ضعیف
   - جایگزینی خودکار
   - Load balancing
   ```

4. **Database Integration**
   ```python
   # ذخیره تاریخچه
   - SQLite برای ذخیره نتایج
   - تحلیل روند زمانی
   - گزارش‌های تاریخی
   ```

5. **Telegram Bot**
   ```python
   # ربات تلگرام
   - دریافت خودکار پل‌ها
   - تست و گزارش
   - اعلان‌های هوشمند
   ```

6. **Web Dashboard**
   ```html
   <!-- داشبورد وب -->
   - نمایش realtime
   - نمودارها و گراف‌ها
   - مدیریت آسان
   ```

### مشارکت در توسعه

```bash
# Fork و clone کنید
git clone https://github.com/your-repo/tor-optimizer

# یک branch جدید بسازید
git checkout -b feature/new-feature

# تغییرات را commit کنید
git commit -am "Add new feature"

# Push کنید
git push origin feature/new-feature

# Pull Request بزنید
```

---

## 📚 منابع و لینک‌های مفید

### مستندات Tor
- [Tor Browser Manual](https://tb-manual.torproject.org/)
- [Tor Bridges Guide](https://tb-manual.torproject.org/bridges/)
- [Pluggable Transports](https://gitlab.torproject.org/tpo/anti-censorship/pluggable-transports)

### ابزارهای مرتبط
- [nyx](https://nyx.torproject.org/) - مانیتور ترمینال Tor
- [stem](https://stem.torproject.org/) - Python library برای Tor
- [obfs4proxy](https://gitlab.torproject.org/tpo/anti-censorship/pluggable-transports/lyrebird) - obfs4 transport

### دریافت پل
- [BridgeDB](https://bridges.torproject.org/)
- Email: bridges@torproject.org
- Telegram: [@GetBridgesBot](https://t.me/GetBridgesBot)

### انجمن‌ها و پشتیبانی
- [Tor Forum](https://forum.torproject.net/)
- [Tor Stack Exchange](https://tor.stackexchange.com/)
- IRC: #tor on OFTC

---

## 📄 لایسنس

این پروژه تحت لایسنس MIT منتشر شده است - برای جزئیات به فایل LICENSE مراجعه کنید.

---

## 🤝 حمایت و تماس

اگر این ابزار برای شما مفید بود:
- ⭐ یک ستاره به repository بدهید
- 🐛 مشکلات را گزارش دهید
- 💡 ایده‌های جدید پیشنهاد دهید
- 🔧 در توسعه مشارکت کنید

**نکته:** این ابزار به صورت رایگان و open-source ارائه شده است.

---

## 📝 تغییرات

### نسخه 1.0 (2024-02-16)
- ✅ پشتیبانی کامل از obfs4 و webtunnel
- ✅ تست async و همزمان
- ✅ تولید کانفیگ torrc با ClientTransportPlugin
- ✅ آمار و گزارش‌های جامع
- ✅ رابط کاربری رنگی و زیبا
- ✅ مستندات کامل فارسی

---

<div align="center">

**ساخته شده با ❤️ برای جامعه Tor**

*به یاد داشته باشید: حریم خصوصی یک حق است، نه یک امتیاز*

</div>

</div>