# PaddleOCR-VL integration architecture and validation

## Source audit

The MDocr desktop app is WPF/.NET 8 with a Rust OCR worker. `MainWindow.xaml.cs` holds an indexed engine selector, progressive page extraction, and the existing edit/export paths. The selector currently has indices 0–18; changing those indices would invalidate persisted settings. The release packages WPF and worker binaries through `SAFE_BUILD.ps1` and Inno Setup. Existing exports are DOCX, RTF, TXT, and Markdown; PDF input stays available.

The upstream workbench uses FastAPI. `app.py` creates a `PaddleOCRVL` pipeline with `pipeline_version="v1.8"`; parse runs the pipeline, saves native Markdown/JSON, reconstructs regions from `parsing_res_list`, and serves cropped figures. Direct tasks use its original `OCR:`, `Spotting:`, `Formula Recognition:`, `Table Recognition:`, and `Chart Recognition:` prompts. Its UI in `static/` supplies PDF pages, colored polygons, bidirectional region/content inspection, Markdown and KaTeX preview, raw content, copy, and Markdown/ZIP downloads. The source also supports a seventh seal task. `vendor/` contains local preview libraries and their licenses.

## Integration boundary

`upstream/` preserves the original pipeline and UI mechanisms. Its `app.py` has one configuration-only change: `PADDLEOCR_LAYOUT_MODEL_PATH` supplies the already verified layout directory to the original `PaddleOCRVL` constructor. The Phase 01 hash manifest identifies the original copy; the separate reference repository remains unchanged for parity testing. `Start-Workbench.ps1` configures a separate Python 3.12 process and D: paths, then invokes upstream `run.py` without preload. Native and llama.cpp are the first intended backends; vLLM, SGLang, and FastDeploy remain explicit URL options. The workbench is currently separate from the WPF window. A later desktop adapter must append a new engine index, retain all prior IDs, pass image/PDF pages to the upstream API, preserve layout geometry and Markdown/assets in a structured result, and expose task and backend controls without replacing existing OCR paths.

## Readiness and Safe Mode

Environment existence and file presence are only prerequisites. Ready requires installed publisher verified weights, successful local inference, and recorded MOSS corpus evidence for Arabic, English, and mixed pages: CER/WER, cold and warm latency, peak RAM, and stability. Safe Mode permits one neural engine at a time, lazy load, and bounded page processing. Upstream `PRELOAD=0` avoids startup load, but its current `list(pipeline.predict(...))` and session behavior still need resource measurement before integration into the main extraction loop. No automatic fallback may mislabel another engine's output as PaddleOCR-VL.

## Validation matrix

| Area | Current result | Required evidence |
| --- | --- | --- |
| Upstream source copy | PASS: 77 copied files match reference SHA-256 | Recheck on every update |
| Python environment | PASS: isolated Python 3.12.15 on D: | Dependency install and import checks |
| Six modes | NOT RUN | Real inference on identical Arabic/English samples in copied and original upstream apps |
| Layout, figures, tables, formulas, charts | NOT RUN | Region and asset comparison on representative documents |
| Multipage PDF, RTL, overlays, interaction | NOT RUN | Desktop and workbench UI tests |
| Existing engines, settings, four exports | NOT RUN this stage | Regression suite on built WPF app |
| Windows executable and installer | NOT RUN this stage | Build, isolated install, lifecycle and artifact hash |

## Rollback

The existing app source and published binaries were not changed in this stage. To remove this stage, delete only `integration/paddle-vl/` and `data/runtimes/paddle-vl-py312/` after confirming no workbench process is using them; leave all other `data/` directories intact. `work/backups/paddle-vl-20261218-170223/` contains pre-edit hashes and copies of the WPF files and checkpoint. Do not restore them over later user changes without comparing hashes and obtaining explicit authorization.
