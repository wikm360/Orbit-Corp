# Standalone STT service (Shenava-Koochik)

سرویس مستقل تبدیل گفتار فارسی به متن برای «پیام صوتی» چت. مدل: [`Reza2kn/Shenava-Koochik-v1.5`](https://huggingface.co/Reza2kn/Shenava-Koochik-v1.5) (114M پارامتر، FastConformer Hybrid، هد **CTC**). کلاینت سمت Backend: `app/providers/stt_provider.py`.

## قرارداد

- `GET /health` → `{"status": "ok"|"loading"}`
- `POST /transcribe` — multipart `file` (WAV 16kHz مونو؛ مرورگر خودش تبدیل می‌کند) + `Authorization: Bearer <STT_API_KEY>` (اختیاری) → `{"text", "audio_seconds", "transcribe_seconds"}`
- درخواست‌ها سریالیز می‌شوند (یک instance مدل thread-safe نیست)؛ هر کلیپ ~2s روی CPU.

## اجرا (سرور LAN — taha@10.54.146.1)

مدل و venv از تست‌های قبلی موجود است:

```bash
ssh taha@10.54.146.1
mkdir -p ~/stt-service && scp -r services/stt/* taha@10.54.146.1:~/stt-service/
source ~/asr-test-venv/bin/activate   # venv تست‌شده با torch==2.9.1 + nemo_toolkit==3.1.0
pip install fastapi uvicorn python-multipart   # اگر نبود
cd ~/stt-service
STT_MODEL_PATH=~/.cache/huggingface/hub/models--Reza2kn--Shenava-Koochik-v1.5/snapshots/*/shenava-koochik-v1.5.nemo \
  python -m uvicorn app:app --host 0.0.0.0 --port 8765
```

نکته‌های نصب (از تست):
- `torch>=2.16` با NeMo 3.1 ناسازگار است (`torch.jit.script` حذف شده) → **torch==2.9.1+cpu**
- `from_pretrained` نِمو با این repo جور درنمی‌آید → فایل `.nemo` مستقیم دانلود و با `restore_from()` لود می‌شود
- decoding باید **CTC** باشد؛ هد RNNT روی CPU خروجی لوپ‌شده می‌دهد (سرعت: CTC ~12x real-time، RNNT ~0.6x)

## systemd unit نمونه

```ini
# /etc/systemd/system/orbit-stt.service
[Unit]
Description=Orbit STT (Shenava-Koochik)
After=network-online.target

[Service]
User=taha
WorkingDirectory=/home/taha/stt-service
Environment=STT_MODEL_PATH=/home/taha/.cache/huggingface/hub/models--Reza2kn--Shenava-Koochik-v1.5/snapshots/53e43f94716c11dfc13fb0854a01b4c40ab57943/shenava-koochik-v1.5.nemo
# Environment=STT_API_KEY=change-me
ExecStart=/home/taha/asr-test-venv/bin/python -m uvicorn app:app --host 0.0.0.0 --port 8765
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

## اتصال Backend

در `.env` بک‌اند:
```
STT_API_BASE_URL=http://10.54.146.1:8765
STT_API_KEY=
```

## Docker (اختیاری، برای آینده)

`Dockerfile` موجود است؛ مدل ~460MB را در build دانلود می‌کند. برای CPU حداقل 3GB RAM به کانتینر بدهید.

## ⚠️ فایروال
الان پورت 8765 فقط از خودِ workstation در دسترس است (از بیرون فیلتر می‌شود؛ فقط 22 باز است). دو راه:
```bash
# روی workstation (نیاز به sudo):
sudo ufw allow 8765/tcp    # یا معادل nftables/iptables
# یا موقتاً برای dev، تونل SSH از ماشین بک‌اند:
ssh -f -N -L 18765:127.0.0.1:8765 taha@10.54.146.1
# و در .env:  STT_API_BASE_URL=http://127.0.0.1:18765
```

## docker compose
- **پروداکشن** (هر سرور جدید): سرویس `stt` در `docker-compose.prod.yml` **پیش‌فرض** بالا می‌آید و backend خودکار به `http://stt:8765` وصل می‌شود (`STT_API_BASE_URL` در `.env` می‌تواند override کند). نیازی به هیچ قدم اضافه نیست.
- **dev** (base compose): به‌دلیل سنگینی image، پشت profile است: `docker compose --profile stt up -d` (پورت 8765 روی 127.0.0.1 منتشر می‌شود؛ برای uvicorn لوکال هم قابل استفاده است).

## خطای timeout در build (شبکهٔ کند)
اگر build روی `pip install` یا دانلود مدل timeout خورد، در `.env` سرور build این‌ها را ست کن (به compose وصل‌اند):
```env
PIP_INDEX_URL=https://mirror-pypi.runflare.com/simple   # یا هر mirror نزدیک
HF_ENDPOINT=https://hf-mirror.com                        # اگر huggingface.co در دسترس نیست
```
wheelهای `torch==2.9.1+cpu` فقط از `download.pytorch.org/whl/cpu` می‌آیند (extra index ثابت Dockerfile) — این host معمولاً مستقیم در دسترس است.
