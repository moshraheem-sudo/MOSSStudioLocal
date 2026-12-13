# Third-Party Notices — MOSS Studio Local

MOSS Studio Local bundles and/or depends on the following third-party components.
Each remains under its own upstream license; bundled copies carry their license texts
in the application `_internal` folder (e.g. `*.dist-info/licenses/`). This file is a
finding aid, not legal advice — check the upstream project for the authoritative terms.

| Component | Role | Upstream license (summary) |
| --- | --- | --- |
| stable-diffusion.cpp (`sd-cli.exe`, CPU/CUDA builds) | Image-generation engine; fetched from the official `leejet/stable-diffusion.cpp` GitHub releases, digest-verified at install | MIT |
| Qt / PySide6 | Desktop GUI framework | LGPLv3 / GPLv3 (commercial available) |
| PyInstaller | Packaging the Windows executable | GPLv2 with a packaging exception |
| ONNX Runtime | Inference runtime dependency | MIT |
| CTranslate2 | Translation runtime dependency | MIT |
| sentencepiece, sacremoses, minisbd | Tokenization / text-processing dependencies | Apache-2.0 / MIT (see each package) |
| cryptography | Token protection support (with Windows DPAPI) | Apache-2.0 / BSD |
| requests, psutil | HTTP downloads; hardware/process probing | Apache-2.0 / BSD |

## Models and weights

No model weights are bundled in the Setup or Portable artifacts. Models are downloaded
in the app, on request, from Hugging Face, Civitai, Argos OpenTech or other catalog
sources listed in `MODEL-MANIFEST.json` (release) / `docs/MODEL-MANIFEST.md`. Each
weight set remains under its own upstream license (model card / repository terms);
several families in the catalog are Apache-2.0, others carry restrictions — always
check the source model card before redistribution or commercial use.

## No redistribution of engine binaries beyond the app bundle

The `runtimes-v1` release publishes only `runtime-catalog.json` (official upstream
URLs, sizes and SHA-256 digests). Optional CUDA engine packages are fetched by the app
directly from the official upstream release and verified before use.
