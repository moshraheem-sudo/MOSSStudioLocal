from __future__ import annotations

import json
import os
import sys
from pathlib import Path


class ModerationRejected(Exception):
    pass


def _require_d_drive(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    if resolved.drive.upper() != "D:":
        raise ValueError("Model and output paths must remain on D:.")
    return resolved


def main() -> int:
    reference_images = []
    try:
        request = json.load(sys.stdin)
        if not isinstance(request, dict):
            raise ValueError("Invalid job request.")
        prompt = request.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("A prompt is required.")
        model_root = _require_d_drive(Path(str(request["model_root"])))
        output_path = _require_d_drive(Path(str(request["output"])))
        references = [Path(path).expanduser().resolve() for path in request.get("references", [])]
        if any(not path.is_file() for path in references):
            raise ValueError("A reference image is missing.")
        text_key = os.environ.get("HIVE_TEXT_MODERATION_KEY", "")
        visual_key = os.environ.get("HIVE_VISUAL_MODERATION_KEY", "")
        if not text_key or not visual_key:
            raise ValueError("Both Hive moderation keys are required for Ideogram inference.")

        import torch
        from PIL import Image
        from ideogram4 import (
            PRESETS_4_6,
            Ideogram4_6Pipeline,
            Ideogram4_6PipelineConfig,
            Qwen3VlLoraMagicPrompt,
            aspect_ratio_from_size,
            check_sizes,
            moderate_image,
            moderate_prompt,
            resolve_lora_dir,
        )

        for path in references:
            with Image.open(path) as image:
                reference_images.append(image.convert("RGB"))
        width = request.get("width")
        height = request.get("height")
        config = Ideogram4_6PipelineConfig()
        config.weights_repo = str(model_root)
        check_sizes([reference_images], height=height, width=width, config=config)

        if moderate_prompt(prompt, text_key):
            raise ModerationRejected
        for image in reference_images:
            if moderate_image(image, visual_key):
                raise ModerationRejected

        device = str(request.get("device", "cpu"))
        pipe = Ideogram4_6Pipeline.from_pretrained(
            config=config,
            device=device,
            dtype=torch.bfloat16,
        )
        seed = int(request.get("seed", 0))
        if request.get("magic_prompt", True):
            lora_dir = resolve_lora_dir(config.weights_repo)
            magic = Qwen3VlLoraMagicPrompt.from_pipeline(pipe, lora_dir, seed=seed)
            aspect_ratio = "1:1" if width is None else aspect_ratio_from_size(width, height)
            prompt = magic.expand(prompt, aspect_ratio=aspect_ratio, reference_images=reference_images)

        preset = PRESETS_4_6[str(request.get("sampler_preset", "V4_6_TURBO_12"))]
        images = pipe(
            prompt,
            reference_images=[reference_images],
            height=height,
            width=width,
            num_steps=preset.num_steps,
            mu=preset.mu,
            std=preset.std,
            alpha=preset.alpha,
            seed=seed,
            snapback=bool(request.get("snapback", True)),
        )
        if not images:
            raise RuntimeError("The pipeline returned no images.")
        if moderate_image(images[0], visual_key):
            raise ModerationRejected

        output_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = output_path.with_name(output_path.name + ".part")
        try:
            images[0].save(temporary, format="PNG")
            temporary.replace(output_path)
        finally:
            if temporary.exists():
                temporary.unlink()
        print("IDEOGRAM_RESULT:complete", file=sys.stderr)
        return 0
    except ModerationRejected:
        print("IDEOGRAM_ERROR:ModerationRejected", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"IDEOGRAM_ERROR:{type(exc).__name__}", file=sys.stderr)
        return 1
    finally:
        for image in reference_images:
            image.close()
        for name in ("HIVE_TEXT_MODERATION_KEY", "HIVE_VISUAL_MODERATION_KEY"):
            os.environ.pop(name, None)


if __name__ == "__main__":
    raise SystemExit(main())
