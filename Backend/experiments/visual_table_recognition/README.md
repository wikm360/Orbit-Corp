# Visual Table Structure Recognition — آزمایش مستقل

هیچ فایلی از pipeline اصلی تغییر نمی‌کند؛ این پوشه فقط کد production را `import` می‌کند و PDFهای `eval/` را می‌خواند.
نتیجه و تحلیل: [REPORT.md](REPORT.md).

> `outputs/` حاوی داده محرمانه شرکت است (تصویر و متن صفحات). در `.gitignore` است، ولی `Dockerfile` با `COPY . .` کل درخت را
> کپی می‌کند و `.dockerignore` این پوشه را استثنا نکرده؛ از درختی که این پوشه را دارد image production نسازید.

## ساختار
| مسیر | کار |
|---|---|
| `prepare_dataset.py` | انتخاب صفحات درآمد، render، سه لایه متنی، خروجی روش فعلی (A) |
| `extractors/` | متن (PyMuPDF / pdfium / pypdf)، ساختار بدون مدل (خطوط، ردیف از متن، find_tables) |
| `adapters/` | یک adapter برای هر مدل، خروجی JSON یکسان |
| `matching/` | تخصیص کلمه به سلول، بازسازی متن سلول و ردیف |
| `evaluation/` | ساخت مجموعه annotation، اجرای روش‌ها، معیارها، مقایسه DPI |
| `visualization/draw_overlays.py` | تصاویر overlay و `outputs/overlays/index.html` |

## محیط‌ها
هر مدل venv جدا دارد در `~/.cache/orbit-vtr/{tatr,paddle,docling,evalenv}` (نسخه‌ها در `config.yaml`). وزن‌های Hugging Face در
`~/.cache/orbit-vtr/hf` و وزن‌های Paddle در `~/.paddlex/official_models`. `evalenv` فقط PyMuPDF دارد و بقیه را از `Backend/.venv`
می‌خواند (فایل `zz_main_project.pth`)، بدون نصب چیزی در آن.

```bash
python3 -m venv ~/.cache/orbit-vtr/tatr    && ~/.cache/orbit-vtr/tatr/bin/pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu && ~/.cache/orbit-vtr/tatr/bin/pip install transformers==5.27.1 timm pillow
python3 -m venv ~/.cache/orbit-vtr/paddle  && ~/.cache/orbit-vtr/paddle/bin/pip install paddlepaddle==3.3.1 "paddleocr[doc-parser]==3.8.0"
python3 -m venv ~/.cache/orbit-vtr/docling && ~/.cache/orbit-vtr/docling/bin/pip install docling==2.159.2
python3 -m venv ~/.cache/orbit-vtr/evalenv && ~/.cache/orbit-vtr/evalenv/bin/pip install pymupdf
echo "$PWD/../../.venv/lib/python3.13/site-packages" > ~/.cache/orbit-vtr/evalenv/lib/python3.13/site-packages/zz_main_project.pth
```

## بازتولید (از داخل همین پوشه)
```bash
E=~/.cache/orbit-vtr/evalenv/bin/python
$E prepare_dataset.py                 # صفحات و لایه‌های متنی
$E extractors/refresh_text.py         # لایه PyMuPDF با اصلاح «لا»
./run_models.sh > outputs/reports/run_models.log 2>&1     # حدود ۱ ساعت روی CPU
$E evaluation/make_annotation_set.py  # ۹۶ ردیف + تصویر برش‌ها (فایل ground truth را بازنویسی نمی‌کند)
$E evaluation/methods.py              # همه روش‌ها → outputs/predictions/rows/
$E evaluation/run_eval.py             # outputs/reports/{metrics.json,per_row.json,tables.md}
$E evaluation/dpi_compare.py render   # و سپس طبق docstring همان فایل
$E visualization/draw_overlays.py
```
کادر جدولی که مدل‌ها می‌گیرند همان کادر محتوای غیرسفید صفحه است (`prepare_dataset.py` در `outputs/predictions/detect/` می‌نویسد).

## Ground truth
`outputs/data/annotation/ground_truth_provisional.tsv` را AI از روی تصویر صفحه رونویسی کرده و **انسان تأیید نکرده**.
برای تأیید: `annotation_template.csv` و `sheet_*.png` همان پوشه.
