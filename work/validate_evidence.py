import json
from pathlib import Path
from PIL import Image
import numpy as np
import pypdfium2 as pdfium

root = Path(__file__).resolve().parents[1]
out = {}

# --- Spotting polygon vs ink bounding box ---
for name, img_name in [('en', 'english-offline.png'), ('ar', 'arabic-offline.png')]:
    data = json.loads((root / 'integration/paddle-vl/results' / f'spotting-{name}-parsed.json').read_text(encoding='utf-8'))
    region = data['regions'][0]
    pts = np.array(region['points'], dtype=float)
    x0, y0 = pts.min(axis=0)
    x1, y1 = pts.max(axis=0)
    img = np.array(Image.open(root / 'work/pdf-fixtures' / img_name).convert('L'))
    mask = img < 200
    ys, xs = np.where(mask)
    ix0, iy0, ix1, iy1 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
    inter_x = max(0, min(x1, ix1) - max(x0, ix0))
    inter_y = max(0, min(y1, iy1) - max(y0, iy0))
    inter = inter_x * inter_y
    union = (x1 - x0) * (y1 - y0) + (ix1 - ix0) * (iy1 - iy0) - inter
    inside = mask[int(max(0, y0)):int(min(img.shape[0], y1)), int(max(0, x0)):int(min(img.shape[1], x1))]
    ink_total = int(mask.sum())
    ink_inside = int(inside.sum())
    out[f'spotting_{name}'] = {
        'text': region['text'],
        'polygon_bbox': [round(float(x0), 1), round(float(y0), 1), round(float(x1), 1), round(float(y1), 1)],
        'ink_bbox': [ix0, iy0, ix1, iy1],
        'bbox_iou': round(inter / union, 4) if union else None,
        'ink_inside_polygon_ratio': round(ink_inside / ink_total, 4) if ink_total else None,
        'image_size': [int(img.shape[1]), int(img.shape[0])],
    }

# --- Arabic searchable PDF: text, search, copy, visual preservation ---
src = root / 'data/corpus/ar-scan.pdf'
dst = root / 'integration/ocrgraft/test-outputs/v2/ar-tess-v2.pdf'
expected = [w for w in (root / 'integration/ocrgraft/test-outputs/v2/ar.txt').read_text(encoding='utf-8').split() if w]
src_pdf = pdfium.PdfDocument(str(src))
dst_pdf = pdfium.PdfDocument(str(dst))
src_page = src_pdf[0]
dst_page = dst_pdf[0]
src_img = src_page.render(scale=2).to_pil().convert('RGB')
dst_img = dst_page.render(scale=2).to_pil().convert('RGB')
a = np.asarray(src_img, dtype=np.int16)
b = np.asarray(dst_img, dtype=np.int16)
if a.shape == b.shape:
    diff = np.abs(a - b)
    visual = {'same_dimensions': True, 'mean_abs_diff': round(float(diff.mean()), 4), 'max_abs_diff': int(diff.max()), 'changed_pixel_ratio': round(float((diff.max(axis=2) > 0).mean()), 6)}
else:
    visual = {'same_dimensions': False, 'source_size': list(src_img.size), 'output_size': list(dst_img.size)}
tp = dst_page.get_textpage()
copied = tp.get_text_range()
found = {w: (tp.search(w) is not None) for w in expected}
out['arabic_searchable_pdf'] = {
    'source': str(src.relative_to(root)),
    'output': str(dst.relative_to(root)),
    'extracted_text': copied.strip(),
    'expected_words': expected,
    'word_search_hits': found,
    'all_expected_searchable': all(found.values()),
    'visual_preservation': visual,
}

report = root / 'work/validation-evidence.json'
report.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(out, ensure_ascii=False, indent=2))
