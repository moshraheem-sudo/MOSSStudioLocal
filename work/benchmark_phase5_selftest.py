import json, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import benchmark_ocr as b

failed = 0
def check(ok, name):
    global failed
    print(("PASS: " if ok else "FAIL: ") + name)
    if not ok:
        failed += 1

# Arabic post-processor port
forms = b.arabic_postprocess("ﻣﺮﺣﺒﺎ ﺑﺎﻟﻌﺎﻟﻢ")
check(forms == "مرحبا بالعالم", f"presentation forms NFKC ({forms!r})")
check(b.arabic_postprocess("مـــرحبا") == "مرحبا", "tatweel removed")
check(b.arabic_postprocess("مرحبا ، عالم ؛ اختبار ؟ نعم") == "مرحبا، عالم؛ اختبار؟ نعم", f"punctuation spacing ({b.arabic_postprocess('مرحبا ، عالم')!r})")
check(b.arabic_postprocess("OCR SAMPLE 2026 - English") == "OCR SAMPLE 2026 - English", "Latin/numbers untouched")
check(b.arabic_postprocess("https://example.com/a،b") == "https://example.com/a،b", "URL untouched")
check(b.arabic_postprocess("مرحبا\nبالعالم") == "مرحبا بالعالم", "wrapped Arabic lines joined")
check(b.arabic_postprocess("مرحبا\nEnglish 123") == "مرحبا\nEnglish 123", "Arabic/Latin line not merged")
once = b.arabic_postprocess("ﻣﺮﺣﺒﺎ ،  test\nالعالم")
check(b.arabic_postprocess(once) == once, "idempotent")
check(b.arabic_postprocess("\u202aمرحبا\u202c") == "مرحبا", "stray bidi controls stripped")

# Box ordering (RTL descending X for Arabic segment)
lines = [{"text": "العالم", "box": [100, 10, 200, 40]}, {"text": "مرحبا", "box": [220, 10, 320, 40]}]
check(b.group_boxes_to_lines(lines) == "مرحبا العالم", "RTL box order")

# Enhance scan mirror
import cv2
import numpy as np
from PIL import Image
img = np.full((300, 600, 3), 255, np.uint8)
for line in range(7):
    y = 40 + line * 32
    for word in range(5):
        x = 40 + word * 105
        cv2.rectangle(img, (x, y), (x + 75, y + 7), (25, 25, 25), -1)
h, w = img.shape[:2]
rad = np.deg2rad(3.0)
cos, sin = abs(np.cos(rad)), abs(np.sin(rad))
nw, nh = int(np.ceil(w * cos + h * sin)), int(np.ceil(w * sin + h * cos))
m = cv2.getRotationMatrix2D((w / 2, h / 2), -3.0, 1.0)
m[0, 2] += (nw - w) / 2
m[1, 2] += (nh - h) / 2
skewed = cv2.warpAffine(img, m, (nw, nh), flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))
pil = Image.fromarray(skewed)
est = b.estimate_skew(cv2.cvtColor(skewed, cv2.COLOR_BGR2GRAY))
print("estimated skew:", est)
check(2.0 <= est <= 4.0, "estimated skew near 3 degrees")
enh = b.enhance_scan(pil)
arr = np.array(enh)
check(arr.shape[0] > skewed.shape[0] or arr.shape[1] > skewed.shape[1], "small image upscaled")
enh_gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
res = b.estimate_skew(enh_gray)
print("residual skew:", res)
check(abs(res) <= 1.0, "enhanced output deskewed")
check(int(enh_gray.min()) < 80 and int(enh_gray.max()) > 200, "contrast/illumination normalized")
check(np.array_equal(arr[..., 0], arr[..., 2]), "grayscale output")

# Manifests match LightOcrEngine pins (sizes)
w = json.loads(b.WARAQA_MANIFEST.read_text(encoding="utf-8"))
r = json.loads(b.RAPID_MANIFEST.read_text(encoding="utf-8"))
check(sum(f["size"] for f in w["files"]) == 224_123_345, "waraqa manifest total")
check(sum(f["size"] for f in r["files"]) == 11_410_500, "rapid manifest total")
print("PASS: benchmark script selftest" if failed == 0 else f"FAIL: {failed}")
sys.exit(0 if failed == 0 else 1)
