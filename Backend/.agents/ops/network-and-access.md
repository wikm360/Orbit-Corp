# شبکه، دسترسی و فایروال سرور پروداکشن (as-built)

> **Snapshot:** ۲۰۲۶-۱۲-۱۳، پس از رفع خرابی تعویض اپراتور اینترنت (hiweb → didi).
> این سند لایه‌ی **شبکه‌ی هاست** را مستند می‌کند: WireGuard، فایروال، DNS، مودم/پورت‌فورواردها و مسیرهای دسترسی به پلتفرم.
> لایه‌ی اپ (compose، secrets، سخت‌سازی کانتینرها): [infra-and-deploy.md](infra-and-deploy.md) · دستورهای روزمره: [runbook.md](runbook.md) · راهنمای قدم‌به‌قدم deploy: [../../DEPLOY.md](../../DEPLOY.md)
>
> مسیر ریپو روی سرور: `~/Documents/GitHub/Orbit-Corp/Backend` (سیستم توسعه: `~/Documents/Orbit-Corp/Backend`).

## قواعد سخت (اول این‌ها را بخوان)

1. **تانل WireGuard تنها راه SSH و ادمین است.** هر تغییری که wg0، پورت `7496/udp` یا قانون ufw شمارهٔ ۲ را دست بخورد، دسترسی ادمین قطع می‌شود. قبل از هر تغییر فایروالی، یک پنجره‌ی SSH اضافه باز نگه دارید.
2. **wg را فقط از مسیر PasarGuard مدیریت کنید.** `wg-quick@wg0` غیرفعال و disabled است و `/etc/wireguard/` فقط `wg0.conf.pivpn` قدیمی را دارد. اجرای مجدد PiVPN/wg-quick یا ویرایش آن کانفیگ، اینترفیس زنده را می‌شکند.
3. **قوانین Docker از ufw INPUT عبور می‌کنند.** پورت‌های publish‌شده از مسیر `DNAT → FORWARD → DOCKER-USER` می‌روند؛ اضافه‌کردن قانون ufw برای آن پورت‌ها **هیچ اثری ندارد** و کمبودش را نباید با ufw جبران کرد. دروازه‌ی واقعی ترافیک پابلیش‌شده، زنجیره‌ی `DOCKER-USER` است.
4. **هر Host/IP جدیدی که کاربر در مرورگر می‌زند باید به `SITE_ADDRESS` در `.env` اضافه شود**، وگرنه Caddy برای آن Host یک **200 خالی (صفحه‌ی سفید)** برمی‌گرداند — بدون هیچ خطایی در لاگ. (پیش‌آیند واقعی ۲۰۲۶-۱۲-۱۳.)
5. هر تغییر `.env` = `cp .env .env.bak-$(date +%F-%H%M)` قبل از ویرایش، و بعد `docker compose up -d caddy` (یا سرویس مربوطه).
6. `.env*` و `*.bak` هرگز وارد git نمی‌شوند (اینجا فقط کلیدهای غیر-secret مستند شده‌اند).

---

## ۱) توپولوژی فعلی

```
 کاربر اداری (لَن/اینترنت شرکت)          کاربر remote
   │  https://200.20.20.75:7443             │  WireGuard client
   │  https://46.249.126.242:7443           │  endpoint: 46.249.126.242:7496/udp
   ▼                                        ▼
 ┌────────────────────── مودم didi (46.249.126.242) ──────────────────────┐
 │  port-forward: TCP 7443 → 200.20.20.75:7443   (443: فوروارد ندارد)     │
 │  ⚠ پنل مدیریتی مودم روی پورت 80 از WAN در دسترس است (باید بسته شود)    │
 └───────────────┬────────────────────────────────────────────────────────┘
                 │ لَن: 200.20.20.0/24، gateway 200.20.20.254 (DHCP)
                 ▼
 ┌── سرور: taha-HP-Z220-SFF-Workstation (Ubuntu 24.04) ───────────────────┐
 │  wlxa0a3f090518e  200.20.20.75/24 (WiFi + DHCP ← ریسک؛ static lease لازم)│
 │  wg0              10.54.146.1/24   (پورت 7496/udp، مدیریت: PasarGuard)  │
 │  dnsmasq          10.54.146.1:53   (split-horizon)                      │
 │  docker networks: backend_app (br-411ff…), backend_edge (br-9861…), …   │
 │  Caddy (کانتینر): 0.0.0.0:7443→8443 و 10.54.146.1:443→8443              │
 │  ufw + DOCKER-USER (زنجیره‌ی whitelist)                                 │
 └────────────────────────────────────────────────────────────────────────┘
 خط دوم اینترنت شرکت: hiweb با IP قدیمی 46.167.135.5 — **هنوز زنده است** و
 بخشی از شبکه (از جمله لپ‌تاپ ادمین در دسامبر ۲۰۲۶) از آن خارج می‌شود.
```

| جزء | مقدار فعلی | نکته |
|---|---|---|
| سرور | `taha-HP-Z220-SFF-Workstation`، Ubuntu 24.04، kernel 7.x | ریبوت‌ها در تاریخچه‌ی `last reboot` |
| لَن | `200.20.20.0/24` (مودم didi)، IP سرور `200.20.20.75` | قبلاً `192.168.100.x` بود؛ با تعویض اپراتور عوض شد |
| IP عمومی جدید | `46.249.126.242` (didi، static) | endpoint قانونی WG و آدرس عمومی پلتفرم |
| IP عمومی قدیمی | `46.167.135.5` (hiweb) | هنوز زنده؛ در whitelist فایروال و CORS مانده تا مهاجرت کامل شود |
| WireGuard | `wg0` = `10.54.146.1/24`، ListenPort **7496/udp** | peers: `10.54.146.2` (ادمین) تا `.6`؛ کلاینت‌ها `AllowedIPs = 10.54.146.0/24` (نه `0.0.0.0/0`) |
| مدیریت WG | **PasarGuard** (کانتینرهای `pasarguard`، `node`؛ سرویس `pg-node-service.service`) | PiVPN legacy: `/etc/wireguard/wg0.conf.pivpn` (فقط مرجع) |
| DNS داخلی | dnsmasq روی `10.54.146.1:53` | `host-record=orbitcorp.ir,10.54.146.1`؛ upstream: `8.8.8.8` + `192.168.100.1` (**مرده** — TODO حذف) |
| DNS عمومی | `orbitcorp.ir` → `1.1.1.1` (**خراب/placeholder** — TODO اصلاح در پنل ثبت‌کننده به `46.249.126.242`) | تا اصلاح، دامنه فقط داخل تانل کار می‌کند |
| fail2ban | نصب نیست | بنی در کار نیست؛ لیست‌سفید فایروال جایگزین اصلی است |
| nginx/apache | نصب نیستند (systemd `inactive`) | وب فقط از Docker + Caddy سرو می‌شود |

---

## ۲) سه مسیر دسترسی به پلتفرم

| مسیر | URL | چه کسی | شرط کارکرد |
|---|---|---|---|
| تانل (ادمین/remote) | `https://10.54.146.1` و `https://orbitcorp.ir` | هر peer داخل wg0 | Caddy بالا؛ DNS کلاینت = `10.54.146.1` |
| IP عمومی (اداری بدون VPN) | `https://46.249.126.242:7443` | فقط از `46.167.135.5` و `46.249.126.242` (whitelist DOCKER-USER) | فوروارد مودم 7443 ✓ (موجود) + Caddy بالا |
| لَن مستقیم (PCهای داخل لَن didi) | `https://200.20.20.75:7443` | ساب‌نت `200.20.20.0/24` | همان whitelist (قانون LAN) + Caddy بالا |

سایر IPها از اینترنت عمومی: فقط `7496/udp` باز است (WG)؛ به وب هیچ دسترسی ندارند — **عمداً** (قانون DROP در DOCKER-USER).

### FAQ — کاربر در مرورگر چه باید تایپ کند؟
- همیشه **با پیشوند `https://`** تایپ کنید (`https://10.54.146.1`). اگر فقط `10.54.146.1` تایپ شود مرورگر می‌رود سراغ `http://` پورت 80 — که هرگز سرو نمی‌شود (بخش ۴).
- اولین بازدید: هشدار گواهی مرورگر را تأیید کنید (بخش ۴ — `tls internal`).
- `https://orbitcorp.ir` فقط وقتی کار می‌کند که کلاینت WG دارای `DNS = 10.54.146.1` باشد (کانفیگ‌های فعلی این خط را ندارند) و رکورد عمومی دامنه اصلاح نشده باشد.
- وضعیت لپ‌تاپ ادمین (۲۰۲۶-۱۲-۱۶): کلاینت WireGuard برداشته شده و به‌جایش **Happ/Xray** (`happ-xray` tun، مسیریابی `10.54.146.0/24` از طریق proxy) نصب است؛ مسیر proxy به `10.54.146.1` آن‌روز broken بود (SSH در kex قطع، TLS fail) در حالی که سرور از مسیر LAN سالم بود (`https://200.20.20.75:7443` → 200). اگر لپ‌تاپ ادمین دوباره WG واقعی شود (endpoint `46.249.126.242:7496`، peer `10.54.146.2`)، هم SSH ادمین برمی‌گردد هم مسیر تانل.
- **تداخل Happ × WireGuard (هم‌زمان بودن):** Happ مسیر default را با metric 1 می‌گیرد؛ پکت‌های UDP ترنسپورت WG به endpoint عمومی (`46.249.126.242:7496`) داخل proxy بلعیده می‌شوند و handshake نمی‌خورد. راه‌حل‌ها: (۱) قانون direct برای `46.249.126.242` در تنظیمات مسیریابی Happ — راه پرتابل برای بیرون شرکت؛ (۲) داخل شرکت: Endpoint وایرگارد را روی **`200.20.20.75:7496`** بگذارید — مسیر ساب‌نت لَن (`200.20.20.0/24 dev wlo1`) از proxy و از hairpin مودم هم عبور نمی‌کند و مستقیم به سرور می‌رسد. دو پروفایل WG بسازید: «شرکت» (LAN endpoint) و «بیرون» (endpoint عمومی + قانون direct در Happ).

---

## ۳) فایروال هاست

### ufw (`sudo ufw status numbered` — snapshot ۲۰۲۶-۱۲-۱۳)

| # | قانون | توضیح |
|---|---|---|
| 1 | `7496/udp ALLOW Anywhere` | پورت WireGuard (با v6 هم) |
| 2 | `22/tcp on wg0 ALLOW from 10.54.146.2` | SSH فقط از peer ادمین داخل تانل |
| 3,4 | `10.54.146.1 53/{udp,tcp} on wg0 ALLOW from 10.54.146.0/24` | DNS داخلی برای کلاینت‌های تانل |
| 5 | `10.54.146.1 3000/tcp on wg0 ALLOW Anywhere` | **leftover قدیمی؛ هیچ لیستنری ندارد — TODO حذف** (`sudo ufw delete 5`) |

قوانین مربوط به IPهای قدیمی (`46.167.135.5`، `192.168.100.0/24`) در ufw **وجود ندارد** (قوانین موقت LAN قبلاً پاک شده‌اند). محدودیت «دو IP شرکت» فقط در DOCKER-USER معنا دارد.

### DOCKER-USER (دروازه‌ی واقعی ترافیک پابلیش‌شده)

ترافیک پورت‌های publish‌شده بعد از DNAT وارد FORWARD می‌شود و **دست به دست ufw INPUT نمی‌خورد**. زنجیره‌ی فعلی (ترتیب مهم است):

| # | قانون | معنا |
|---|---|---|
| 1 | `RETURN tcp dpt:8443 -s 46.167.135.5/32 -i wlxa0a3f090518e` | اداری‌های پشت خط hiweb |
| 2 | `RETURN tcp dpt:8443 -s 46.249.126.242/32 -i wlxa0a3f090518e` | اداری‌های پشت خط didi |
| 3 | `RETURN tcp dpt:8443 -s 200.20.20.0/24 -i wlxa0a3f090518e` | کلاینت‌های داخل لَن didi |
| 4 | `DROP tcp dpt:8443 ! -i wg0` | همه‌ی بقیه (اینترنت عمومی) بسته؛ تانل آزاد |

نکات فنی:
- `dpt:8443` پورت **کانتینر** است — چون DNAT در PREROUTING انجام شده، در FORWARD پورت مقصدِ ترجمه‌شده دیده می‌شود. پس قواعد را با 8443 بنویسید نه 443/7443.
- `-i wlxa0a3f090518e` نام اینترفیس WiFi است؛ اگر روزی سرور به Ethernet برود، **همه‌ی این قواعد و unit زیر باید با نام اینترفیس جدید آپدیت شوند**.

### مکانیزم پایداری: `docker-user-fw.service`

فایل: `/etc/systemd/system/docker-user-fw.service` (بعد از `docker.service`). چهار `ExecStart` دارد که هر کدام با الگوی `iptables -C … || iptables -I DOCKER-USER <position> …` idempotent قانون را درج می‌کنند. **ترتیب درج مهم است**: هر `-I` بدون position یا با position اشتباه، DROP را زیر/روی whitelist جابه‌جا می‌کند. ترتیب صحیح درج: 1=IP جدید، 2=IP قدیمی، 3=LAN، 4=DROP.

**اضافه‌کردن یک IP اداری جدید (مثلاً `A.B.C.D`):**
1. قانون زنده: `sudo iptables -C DOCKER-USER -s A.B.C.D/32 -i wlxa0a3f090518e -p tcp -m tcp --dport 8443 -j RETURN 2>/dev/null || sudo iptables -I DOCKER-USER 1 -s A.B.C.D/32 -i wlxa0a3f090518e -p tcp -m tcp --dport 8443 -j RETURN`
2. همان خط را با position مناسب (بعد از RETURNهای قبلی، قبل از DROP) به `docker-user-fw.service` اضافه کنید و `sudo systemctl daemon-reload`.
3. `sudo iptables -L DOCKER-USER -n --line-numbers` — ترتیب را چک کنید (whitelistها قبل از DROP).
4. Rollback: `sudo iptables -D DOCKER-USER <شماره>` + حذف از unit + `daemon-reload`.
5. اگر origin جدید در مرورگر استفاده می‌شود: `SITE_ADDRESS` (بخش ۵) و در صورت نیاز `CORS_ORIGINS` را هم آپدیت کنید.

بک‌آپ نسخه‌ی قبل از بازنویسی ۲۰۲۶-۱۲-۱۳: `/tmp/docker-user-fw.service.bak-2026-12-13` (**/tmp موقت است — TODO: یک نسخه در جای ماندگار نگه دارید**).

> **مکانیزم دوم پایداری:** `orbit-direct-fw.service` → `/usr/local/sbin/orbit-direct-fw.sh` دو IP عمومی whitelist را هم با الگوی `-C || -I` اضافه می‌کند (فهرست `ALLOWED` داخل اسکریپت). با `docker-user-fw.service` تداخل ندارد (هر دو idempotent هستند)، ولی اگر روزی IP اضافه/حذف کردید، **هر دو جا** را به‌روز کنید — یا بهتر، همه‌چیز را فقط در `docker-user-fw.service` نگه دارید و خطوط `ALLOWED` اسکریپت را هم‌سنگ کنید. قانون ساب‌نت LAN (`200.20.20.0/24`) فقط در `docker-user-fw.service` است.

---

## ۴) Caddy — «قرارداد SITE_ADDRESS»

فایل‌ها: `infra/caddy/Caddyfile` (HTTPS، پیش‌فرض)، `infra/caddy/Caddyfile.http` (HTTP ساده، ناامن — استفاده نشود)، `infra/caddy/app.caddy` (routing مشترک). compose فقط caddy را پابلیش می‌کند:

```
"${BIND_IP:-127.0.0.1}:${PUBLIC_PORT:-443}:8443"    # مسیر تانل
"${LAN_BIND_IP:-127.0.0.1}:${LAN_PORT:-7443}:8443"  # مسیر لَن/عمومی
```

رفتارهای مهم (همه واقعاً پیش آمده‌اند):
- **site matching با Host header:** بلاک سایت `{$SITE_ADDRESS:localhost}` است. Hostی که در `SITE_ADDRESS` نباشد → پاسخ **200 خالی** (صفحه‌ی سفید) بدون لاگ خطا. هر URL جدیدی که کاربر می‌زند (IP یا دامنه) باید به `SITE_ADDRESS` اضافه شود و `docker compose up -d caddy` بخورد.
- **پورت 80 هرگز سرو نمی‌شود:** Caddy داخل کانتینر روی 8443 (HTTPS) و 8080 (healthcheck، منتشر نمی‌شود) گوش می‌دهد و `auto_https disable_redirects` است. `http://…` کار نمی‌کند؛ همیشه `https://` بزنید.
- **گواهی:** `tls internal` (CA داخلی Caddy) + `default_sni 10.54.146.1`. مرورگرها برای IP خام SNI نمی‌فرستند → همیشه کارتیِ `10.54.146.1` را می‌گیرند → **هشدار mismatch** (کلیک‌ترو). راه‌حل تمیز: استفاده از دامنه پس از اصلاح رکورد DNS، یا نصب root CA داخلی روی کلاینت‌ها. برای همین است که `SITE_ADDRESS` و `CORS_ORIGINS` باید هم‌گام نگه داشته شوند.
- **routing در `app.caddy`:** `/docs`,`/redoc`,`/openapi.json` (و زیر `/api`) → 404؛ `/api/*` → `backend:8000` با `flush_interval -1` (SSE) و سقف بدنه 60MB (آپلودها 600MB)؛ `/db-admin*` → backend؛ بقیه → `frontend:3000`. هیچ فیلتر IP در لایه‌ی Caddy نیست — محدودسازی فقط در DOCKER-USER است.
- `docker compose up -d caddy` به‌خاطر depends_on ممکن است `backend` را هم یک لحظه restart کند (چند ثانیه قطعی API — طبیعی است).

---

### گواهی معتبر دامنه (۲۰۲۶-۱۲-۲۶)
- Let's Encrypt برای `orbitcorp.ir` و `*.orbitcorp.ir` با `acme.sh` (`~/.acme.sh` کاربر taha) و DNS-01 **دستی**؛ **انقضا ۲۰۲۷-۰۳-۲۶**.
- DNS عمومی (آروان): `orbitcorp.ir` → `200.20.20.75`، `wire.orbitcorp.ir` → `10.54.146.1`.
- فایل‌ها: `data/caddy-certs/{fullchain.cer,domain.key}` (در git نیست)؛ سرویس‌دهی با `infra/caddy/domain.caddy` و متغیرهای `.env`: `DOMAIN_CONFIG=domain`، `DOMAIN_ADDRESS=orbitcorp.ir, wire.orbitcorp.ir`. این نام‌ها نباید در `SITE_ADDRESS` تکرار شوند. IPهای خام همچنان با `tls internal` هستند.
- تمدید دستی: `~/.acme.sh/acme.sh --renew -d orbitcorp.ir --ecc --force --yes-I-know-dns-manual-mode-enough-go-ahead-please` → TXTهای `_acme-challenge` جدید را در آروان بگذارید → همان دستور را دوباره اجرا کنید (reloadcmd خودش فایل‌ها را نصب و caddy را restart می‌کند).

---

## ۵) متغیرهای شبکه‌ای `.env` (مقادیر فعلی ۲۰۲۶-۱۲-۱۳)

| متغیر | مقدار فعلی | نقش |
|---|---|---|
| `COMPOSE_FILE` | `docker-compose.yml:docker-compose.prod.yml` | compose خودکار overlay پروداکشن را لود می‌کند (بدون alias/`-f`) |
| `BIND_IP` | `10.54.146.1` | publish مسیر تانل (WG IP) |
| `PUBLIC_PORT` | `443` | پورت هاست برای مسیر تانل |
| `LAN_BIND_IP` | `0.0.0.0` | publish مسیر لَن/عمومی؛ **`0.0.0.0` عمدی است** تا تغییر IP لَن (DHCP) Caddy را نشکند؛ کنترل دسترسی با DOCKER-USER انجام می‌شود |
| `LAN_PORT` | `7443` | پورت هاست مسیر دوم (URL عمومی/لَن) |
| `SITE_ADDRESS` | `orbitcorp.ir, 10.54.146.1, 46.249.126.242, 200.20.20.75` | **Hostهایی که Caddy سرو می‌کند** (بخش ۴) |
| `CORS_ORIGINS` | `https://orbitcorp.ir, https://10.54.146.1, https://46.249.126.242, https://46.249.126.242:7443` | فقط برای مصرف cross-origin (مثل dev tunnel)؛ مرورگر کاربر همیشه same-origin است |
| `CADDY_CONFIG` | `Caddyfile` | HTTPS. `Caddyfile.http` = HTTP ساده، ناامن |

بقیه‌ی متغیرها: [reference/configuration.md](../reference/configuration.md) (در git). مقادیر حاوی secret را هرگز اینجا/در git ننویسید.

---

## ۶) DNS

- **داخلی (split-horizon):** dnsmasq روی `10.54.146.1:53`؛ کلاینت‌های تانل DNS=`10.54.146.1` دارند → `orbitcorp.ir` داخل تانل به `10.54.146.1` حل می‌شود. کانفیگ: `/etc/dnsmasq.d/*.conf`. تغییر کانفیگ → `systemctl reload dnsmasq` (**reload، نه restart** — DNS تانلِ ادمین از همین است) و بلافاصله `nslookup orbitcorp.ir` تست کنید.
- **عمومی:** `orbitcorp.ir` الان به `1.1.1.1` اشاره می‌کند (رکورد خراب/placeholder) — در پنل ثبت‌کننده باید `A → 46.249.126.242` شود. تا آن موقع، اداری‌ها فقط با IP بیایند.
- upstream مرده‌ی `192.168.100.1` در dnsmasq از دوره‌ی مودم قبلی است — قابل حذف از کانفیگ (TODO).

---

## ۷) recipes — کارهای پرتکرار

### الف) اضافه‌کردن یک مسیر/آدرس دسترسی جدید (چک‌لیست کامل)
1. `SITE_ADDRESS` += آدرس جدید → `docker compose up -d caddy`
2. اگر کاربر از IP/ساب‌نت جدیدی می‌آید: قانون DOCKER-USER زنده + unit (بخش ۳)
3. اگر origin جدید برای API مرتبط است: `CORS_ORIGINS` += آن (با recreate سرویس backend)
4. اگر از بیرون لَن است: فوروارد پورت در مودم (دستی)
5. تست: `curl -skI https://<آدرس>/` → باید 200 با `content-length > 0` بدهد؛ **فقط status code کافی نیست** — صفر بایت یعنی Host مچ نشده.

### ب) تعویض اپراتور / تغییر IP عمومی (درس‌های ۲۰۲۶-۱۲-۱۳)
این چک‌لیست را کامل اجرا کنید — دفعه‌ی قبل نیمه‌کاره ماند و کل پلتفرم چند روز down بود:
1. endpoint WG در **همه‌ی کلاینت‌ها** → `NEW_IP:7496`
2. `.env`: `SITE_ADDRESS` و `CORS_ORIGINS` — IP قدیمی را حذف/جایگزین کنید
3. `LAN_BIND_IP`: IP لَن جدید (یا `0.0.0.0`) — اگر مودم/لَن عوض شد حتماً چک شود؛ **Caddy با binding به IP ناموجود اصلاً استارت نمی‌شود** (`restart: "no"` هم retry نمی‌کند) و چون هیچ لیستنر وبی نمی‌ماند، تانل هم down می‌شود: `docker inspect backend-caddy-1 --format '{{.State.Error}}'`
4. DOCKER-USER: IP جدید را whitelist کنید (زنده + unit)
5. dnsmasq: upstream قدیمی (IP gateway مودم قبلی) را حذف کنید
6. مودم جدید: فوروارد `TCP 7443 → <IP لَن سرور>:7443` (+ اختیاری 443)، static DHCP lease برای سرور، بستن پنل مدیریتی از WAN
7. رکورد DNS دامنه → IP جدید
8. تست هر سه مسیر + `wg show` (handshake)

### ج) عیب‌یابی سریع «سایت باز نمی‌شود»

| نشانه | علت محتمل | چک | اصلاح |
|---|---|---|---|
| هیچ URLای باز نمی‌شود (تانل هم) | کانتینر Caddy استارت نشده | `docker ps | grep caddy` → Created؟ `docker inspect backend-caddy-1 --format '{{.State.Error}}'` | علت bind را رفع کنید (معمولاً `LAN_BIND_IP`) → `docker compose up -d caddy` |
| هیچ لیستنری روی 443/7443 | همان بالا | `ss -tln | grep -E ':443|:7443'` | همان بالا |
| از تانل `timeout` می‌دهد (نه refused) | فایروال drop می‌کند (ufw INPUT یا DOCKER-USER) | `journalctl --since today | grep 'UFW BLOCK' | grep DPT=443`؛ `sudo iptables -L DOCKER-USER -n` | قانون allow مربوطه را درست کنید |
| از بیرون `refused` سریع | مودم فوروارد ندارد | tcpdump روی سرور هم‌زمان با پروب: بسته رسید؟ | فوروارد در مودم (دستی) |
| صفحه‌ی سفید / 200 بدون محتوا | Host در `SITE_ADDRESS` نیست | `curl -skI https://<آدرس>/` → `content-length: 0`؟ | `SITE_ADDRESS` += آدرس → `up -d caddy` |
| HTML می‌آید ولی دیتا/لاگین نه | backend down یا CORS (فقط cross-origin) | `curl -sk https://<آدرس>/api/v1/auth/me` (انتظار 401/403)؛ کنسول مرورگر | `docker compose ps`، `docker compose logs backend` |
| WG وصل نیست | endpoint کلاینت/IP عمومی یا پورت | `sudo wg show` (handshake؟)؛ endpoint کلاینت = `46.249.126.242:7496` | endpoint را اصلاح کنید؛ `ping 10.54.146.1` بعد از اتصال |

دستورهای read-only پرکاربرد: `docker ps -a`، `docker inspect … '{{.State.Error}}'`، `ss -tlnp`، `journalctl -u docker --since "1 hour ago"`، `sudo ufw status numbered`، `sudo iptables -L DOCKER-USER -n -v --line-numbers`، `sudo wg show`، `sudo timeout 25 tcpdump -ni any 'tcp port 7443' -c 20` (هم‌زمان از بیرون پروب بزنید).

---

## ۸) وضعیت امنیتی و TODOهای باز

- ⚠ **پنل مدیریتی مودم didi از WAN باز است** (`http://46.249.126.242` جواب می‌دهد) — بسته شود.
- TODO مودم: فوروارد `TCP 443 → 200.20.20.75:7443` (URL بدون پورت)، static DHCP lease برای سرور.
- TODO DNS: رکورد عمومی `orbitcorp.ir` → `46.249.126.242`.
- TODO سرور: حذف قانون ufw شمارهٔ ۵ (3000/tcp بی‌استفاده)، حذف upstream مرده‌ی dnsmasq `192.168.100.1`، نگهداری بک‌آپ `docker-user-fw.service` خارج از `/tmp`، `passwd` (رمز sudo در یک گفت‌وگوی چت لو رفته).
- سرور روی **WiFi + DHCP** است (اینترفیس `wlxa0a3f090518e`) — ریسک عملیاتی شناخته‌شده؛ static lease حداقلِ کار است.
- fail2ban نصب نیست — مدل دفاعی فعلی «deny-by-default + whitelist» است؛ اگر نصب شد، فیلترها فقط برای مسیرهای لاگ‌محور (بعید است لازم شود).
- مهاجرت از hiweb هنوز **کامل** نیست: `46.167.135.5` هنوز در whitelist و CORS هست (بخشی از شبکه هنوز از آن خروج می‌رود). بعد از جمع‌کردن کامل خط قدیمی: از unit، از `.env` و از مستندات حذفش کنید.
- **برق:** BIOS «After Power Loss = Power On» هنوز ست نشده (بخش ۹) و UPS وجود ندارد — TODO.
- **رخداد ۲۰۲۶-۱۲-۱۷ (از بیرون شرکت):** مودم زنده بود (UI پورت 80 جواب می‌داد) ولی هر دو فوروورد به سرور مرده بودند (TCP 7443 timeout، UDP 7496 بدون پاسخ). مظنون‌ها: سرور خاموش (قطعی برق) یا تغییر IP لَن به‌خاطر DHCP. این دقیقاً ریسک‌های TODO همین بخش است — تا static lease و BIOS ست نشود، تکرار می‌شود. تشخیص از بیرون: اگر UI مودم (پورت 80) جواب داد ولی فورواردها نه، مشکل سمت سرور/فوروارد است نه اینترنتِ کاربر.
- **ادامهٔ همان روز:** فورووردها بعد از چند ساعت **خودشان برگشتند** (از نقطه‌ی دید بیرونی TCP 7443 دوباره پاسخ داد) — سرور و IP لَن در تمام مدت سالم بودند. یعنی جدول NAT مودم (مدیریت‌شده توسط didi) ناپایدار است و می‌تواند خودش فوروارد را بیندازد و برگرداند. اگر دوباره افتاد: پنل مودم → چک قواعد فوروارد → Restart مودم؛ راه‌بلندمدت: درخواست **bridge mode** از didi + روتر خودتان. تست سریع سلامت از بیرون: `curl -k -m8 https://46.249.126.242:7443` (هر جوابی جز timeout = فوروورد زنده؛ خطای گواهی طبیعی است).
- **تأیید الگوی flap (همان شب):** فوروورد چند بار methodically بین «زنده» و «مرده» جابه‌جا شد (بیرونی: TLS جواب داد → دوباره Connect Timeout؛ WG: handshake خورد و ~75KB عبور کرد → دوباره rx=0) در حالی که شبکه‌ی خارجی کاربر، مودم و سرور همگی پایدار بودند. یعنی ناپایداری، خودِ NAT فوروورد مودم است، نه کلاینت/سرور/اینترنت. با چنین مودمی، دسترسی بیرونی ذاتاً متناوب می‌شود تا وقتی bridge mode گرفته نشود.
- ⚠ نکته‌ی کلاینت: کانفیگ WG روی لپ‌تاپ `DNS = 10.54.146.1` دارد (exclusive). اگر تانل بمیرد، resolution اسم‌ها روی کل لپ‌تاپ می‌شکند — تا WG را خاموش/درست نکنید مرورگر هم قفل می‌شود. راه بهتر: DNS را از کانفیگ حذف کنید یا موقتاً DNS سیستم را دستی عوض کنید.

---

## ۹) برق، ریبوت و زنجیره‌ی بالا-آمدن خودکار

مشکل شرکت: قطعی برق → سرور خاموش → بعد از برگشت برق باید دستی روشن شود. سه لایه:

### لایه ۱ — روشن‌شدن خودکار پس از برگشت برق (BIOS) — **تنها حلقه‌ی گمشده؛ نیازمند حضور پشت دستگاه**
دستگاه: **HP Z220 SFF Workstation**، BIOS **K51 v01.64** (dmidecode، ۲۰۲۶-۱۲-۱۳)، حالت UEFI. قابلیت روی این خانواده‌ی HP وجود دارد: هنگام بوت **F10** → Computer Setup → `Advanced → Power-On Options` → **After Power Loss** → مقدار **Power On** (گزینه‌ها: Power Off / Power On / Previous State). اگر چیدمان منو کمی فرق داشت، همین نام گزینه را در همه‌ی منوها جست‌وجو کنید.
⚠ چون شبکه‌ی سرور روی WiFi USB است (نه کابل Ethernet)، Wake-on-LAN عملاً در دسترس نیست — همین گزینه‌ی BIOS تنها راه روشن‌شدن خودکار است.
نیاز به ریبوت دارد (از داخل سیستم‌عامل قابل تغییر نیست) → در پنجره‌ی کم‌ترافیک؛ همین ریبوت می‌تواند «تست کنترل‌شده‌ی زنجیره‌ی بوت» باشد (لایه‌ی ۳ را تأیید می‌کند).

### لایه ۲ — UPS (سخت‌افزار پیشنهادی)
UPS line-interactive حدود 1000–1200VA برای **سرور + مودم didi** (مودم مهم است: مسیر WG و عمومی هر دو از آن می‌گذرد). مزایا: رد شدن از قطعی‌های کوتاه، جلوگیری از خرابی دیسک/دیتابیس در قطع برق تمیزنشده، و در قطعی‌های بلند: خاموشی تمیز. وقتی UPS آمد: `apcupsd` یا NUT با کابل USB → shutdown خودکار روی باتری کم. تا آن موقع، در قطعی‌های **برنامه‌ای**: `sudo shutdown -h +5` قبل از قطع.

### لایه ۳ — زنجیره‌ی بوت خودکار استک (از قبل ساخته شده و کار می‌کند)
| گام | مکانیزم |
|---|---|
| 1. Docker daemon | `docker.service` + `containerd` → enabled |
| 2. دیتابیس‌ها و اپ | کانتینرها با `restart: unless-stopped` خودکار بالا می‌آیند (postgres, redis, mssql, backend, worker×3, frontend) |
| 3. فایروال whitelist | `docker-user-fw.service` + `orbit-direct-fw.service` (هر دو idempotent) |
| 4. Caddy | `orbit-after-wg0.service`: تا ۵ دقیقه صبر می‌کند wg0 آدرس `10.54.146.1` بگیرد، بعد `docker compose up -d --force-recreate --no-deps caddy` (۵ بار تلاش). دلیل وجودش: caddy در compose `restart: "no"` دارد و bind آن به WG IP وابسته است |
| 5. PasarGuard/WG | `pg-node-service.service` (wg0 را می‌سازد) |

نکات بعد از قطعی تمیزنشده: `mssql` ممکن است چند دقیقه در وضعیت recovery باشد (health دیرتر سبز می‌شود)؛ postgres WAL را خودش recover می‌کند.

**تست پیشنهادی:** یک بار ریبوت کنترل‌شده (وقتی کسی پشت دستگاه است) تا کل زنجیره دیده و تأیید شود. پس از آن، با ست‌شدن BIOS، چرخه‌ی «قطع برق → برگشت برق → پلتفرم آنلاین» کاملاً بی‌دست می‌شود.
