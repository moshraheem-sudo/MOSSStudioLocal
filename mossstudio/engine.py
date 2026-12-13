from __future__ import annotations

import os
import re
import subprocess
import threading
import time
from pathlib import Path

import psutil
from PySide6.QtCore import QThread, Signal
from mossstudio.job_manager import output_media_type


_HELP_CACHE: dict[tuple[str, int, int], str] = {}


def inspect_help(engine) -> str:
    """Return sd-cli --help text, cached per engine file version.

    Spawning the engine only to read its options is a fixed cost on every job.
    The cache key includes size and modification time, so a new build is
    re-inspected automatically.
    """
    path = Path(engine)
    try:
        stat = path.stat()
    except OSError as exc:
        raise RuntimeError(f"Could not read the engine file: {exc}") from exc
    key = (str(path.resolve()), stat.st_size, stat.st_mtime_ns)
    cached = _HELP_CACHE.get(key)
    if cached is not None:
        return cached
    run = subprocess.run(
        [str(path), "--help"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if run.returncode not in (0, 1):
        raise RuntimeError(f"Could not inspect --help (exit {run.returncode})")
    text = run.stdout + "\n" + run.stderr
    if len(_HELP_CACHE) > 8:
        _HELP_CACHE.clear()
    _HELP_CACHE[key] = text
    return text


def build_generation_args(paths,opts,prompt,output,help_text):
    """Build only flags advertised by the selected sd-cli --help output."""
    def require(flag):
        if flag not in help_text: raise RuntimeError(f"The selected sd-cli build does not support option {flag}. Generation was not started.")
    def append_runtime_options(args):
        threads=int(opts.get("cpu_threads",0) or 0)
        if threads>0:
            require("--threads"); args += ["--threads",str(threads)]
        params_backend=opts.get("params_backend","auto")
        if params_backend!="auto":
            require("--params-backend"); args += ["--params-backend",params_backend]
        compute_backend=str(opts.get("compute_backend") or "auto")
        if compute_backend=="cpu":
            require("--backend"); args += ["--backend","cpu"]
        if compute_backend in ("cpu","hybrid"):
            if "--offload-to-cpu" in help_text and "--offload-to-cpu" not in args:
                args.append("--offload-to-cpu")
            if "--auto-fit" in help_text and "--auto-fit" not in args:
                args += ["--auto-fit","on"]
        if opts.get("mmap_models") or compute_backend=="cpu":
            if "--mmap" in help_text and "--mmap" not in args:
                args.append("--mmap")
        if "--vae-tiling" in help_text and (opts.get("vae_tiling") or opts.get("compute_backend")=="cpu" or opts.get("offload")):
            if "--vae-tiling" not in args:
                args.append("--vae-tiling")
    if opts.get("upscale_model"):
        for flag in ("--mode","--upscale-model","-i","-o"): require(flag)
        return ["--mode","upscale","--upscale-model",str(opts["upscale_model"]),"-i",str(opts["upscale_image"]),"-o",output],prompt.strip()
    family = opts.get("model_family")
    if family == "p_h3_image":
        raise RuntimeError("P-H3-Image W4A8 is a ComfyUI-only format and cannot be loaded by stable-diffusion.cpp. Use a ComfyUI workflow for this model.")
    if family in ("z_image", "flux2_klein", "flux1_schnell"):
        config = {
            "z_image": ("z_image_diffusion", "z_image_encoder", "z_image_vae"),
            "flux2_klein": ("flux2_klein_diffusion", "flux2_klein_encoder", "flux2_klein_vae"),
        }
        if family in config:
            diffusion_key, encoder_key, vae_key = config[family]
            for flag in ("--diffusion-model", "--llm", "--vae", "--steps", "--cfg-scale", "--sampling-method", "-W", "-H", "-p", "-o"):
                require(flag)
            args = ["--diffusion-model", str(paths[diffusion_key]), "--llm", str(paths[encoder_key]), "--vae", str(paths[vae_key]),
                    "--steps", str(opts.get("steps", 8 if family == "z_image" else 4)), "--cfg-scale", str(opts.get("cfg", 1.0)),
                    "--sampling-method", "euler", "-W", str(opts["width"]), "-H", str(opts["height"]), "-p", prompt]
            if family == "flux2_klein":
                args += ["--vae-format", "flux2"]
                require("--vae-format")
                if opts.get("reference_image"):
                    require("-r"); args += ["-r", str(opts["reference_image"])]
            if "--diffusion-fa" in help_text and family == "z_image": args.append("--diffusion-fa")
        else:
            for flag in ("--diffusion-model", "--vae", "--clip_l", "--t5xxl", "--steps", "--cfg-scale", "--sampling-method", "-W", "-H", "-p", "-o"):
                require(flag)
            args = ["--diffusion-model", str(paths["flux1_schnell_diffusion"]), "--vae", str(paths["flux1_schnell_vae"]),
                    "--clip_l", str(paths["flux1_schnell_clip"]), "--t5xxl", str(paths["flux1_schnell_t5"]),
                    "--steps", str(opts.get("steps", 4)), "--cfg-scale", str(opts.get("cfg", 1.0)),
                    "--sampling-method", "euler", "-W", str(opts["width"]), "-H", str(opts["height"]), "-p", prompt]
        if opts.get("negative") and "--negative-prompt" in help_text: args += ["--negative-prompt", opts["negative"]]
        if str(opts.get("seed", "-1")) not in ("", "-1", "random") and "--seed" in help_text: args += ["--seed", str(int(opts["seed"]))]
        if opts.get("offload") and "--offload-to-cpu" in help_text: args.append("--offload-to-cpu")
        append_runtime_options(args)
        args += ["-o", output]
        return args, prompt.strip()
    if opts.get("model_family") == "qwen_turbo":
        for flag in ("--diffusion-model", "--llm", "--vae", "-W", "-H", "-p", "-o"):
            require(flag)
        diff = paths.get("qwen_turbo_diffusion") or paths.get("qwen_turbo_diffusion_q8") or paths.get("base")
        llm = paths.get("qwen_turbo_encoder") or paths.get("qwen")
        vae = paths.get("qwen_turbo_vae") or paths.get("vae")
        args = [
            "--diffusion-model", str(diff),
            "--llm", str(llm),
            "--vae", str(vae),
            "--steps", str(opts.get("steps", 8)),
            "--cfg-scale", str(opts.get("cfg", 1.0)),
            "--sampling-method", opts.get("sampler", "euler"),
            "--scheduler", opts.get("scheduler", "simple"),
            "-W", str(opts["width"]),
            "-H", str(opts["height"]),
            "-p", prompt
        ]
        if "--sigmas" in help_text:
            args += ["--sigmas", "qwen-image-2.1-turbo"]
        if opts.get("negative") and "--negative-prompt" in help_text:
            args += ["--negative-prompt", opts["negative"]]
        if str(opts.get("seed", "-1")) not in ("", "-1", "random") and "--seed" in help_text:
            args += ["--seed", str(int(opts["seed"]))]
        if opts.get("reference_image"):
            ref = str(opts["reference_image"])
            if "--ref-image" in help_text:
                args += ["--ref-image", ref]
            elif "-r" in help_text:
                args += ["-r", ref]
            vision = paths.get("llm_vision") or paths.get("qwen_turbo_encoder")
            if vision and "--llm_vision" in help_text:
                args += ["--llm_vision", str(vision)]
            if "--ref-image-args" in help_text:
                args += ["--ref-image-args", "preset=qwen"]
        elif opts.get("init_image") and "--init-img" in help_text:
            args += ["--init-img", str(opts["init_image"]), "--strength", str(opts.get("strength", 0.65))]
        if opts.get("offload") and "--offload-to-cpu" in help_text:
            args.append("--offload-to-cpu")
        append_runtime_options(args)
        args += ["-o", output]
        return args, prompt.strip()

    if opts.get("model_family") == "p_h3_image":
        for flag in ("--diffusion-model", "--llm", "--vae", "-W", "-H", "-p", "-o"):
            require(flag)
        diff = paths.get("p_h3_diffusion") or paths.get("base")
        llm = paths.get("p_h3_text_encoder") or paths.get("qwen")
        vae = paths.get("p_h3_vae") or paths.get("vae")
        args = [
            "--diffusion-model", str(diff),
            "--llm", str(llm),
            "--vae", str(vae),
            "--steps", str(opts.get("steps", 8)),
            "--cfg-scale", str(opts.get("cfg", 1.0)),
            "--sampling-method", opts.get("sampler", "euler"),
            "--scheduler", opts.get("scheduler", "simple"),
            "-W", str(opts["width"]),
            "-H", str(opts["height"]),
            "-p", prompt
        ]
        if opts.get("negative") and "--negative-prompt" in help_text:
            args += ["--negative-prompt", opts["negative"]]
        if str(opts.get("seed", "-1")) not in ("", "-1", "random") and "--seed" in help_text:
            args += ["--seed", str(int(opts["seed"]))]
        if opts.get("reference_image"):
            ref = str(opts["reference_image"])
            if "-r" in help_text:
                args += ["-r", ref]
            elif "--ref-image" in help_text:
                args += ["--ref-image", ref]
        elif opts.get("init_image") and "--init-img" in help_text:
            args += ["--init-img", str(opts["init_image"]), "--strength", str(opts.get("strength", 0.65))]
        if opts.get("lora_enabled") and paths.get("p_h3_lora") and "--lora-model-dir" in help_text:
            lora = Path(paths["p_h3_lora"])
            if lora.is_file():
                args += ["--lora-model-dir", str(lora.parent), "--lora-apply-mode", "at_runtime"]
        if opts.get("offload") and "--offload-to-cpu" in help_text:
            args.append("--offload-to-cpu")
        append_runtime_options(args)
        args += ["-o", output]
        return args, prompt.strip()

    if opts.get("model_family")=="wan22_i2v":
        for flag in ("--mode","--diffusion-model","--high-noise-diffusion-model","--t5xxl","--vae","-i","-W","-H","-p","-o"):
            require(flag)
        init_image=str(opts.get("init_image") or "")
        if not init_image or not Path(init_image).is_file():
            raise RuntimeError("Wan2.2 image-to-video needs a source image. Attach an image first.")
        frames=int(opts.get("video_frames") or opts.get("frames") or 33)
        if frames<5 or (frames-1)%4:
            raise RuntimeError("Wan2.2 video frame count must be 5 or more and equal to 4n+1 (for example 33 or 49).")
        args=[
            "--mode","vid_gen",
            "--diffusion-model",str(paths["wan22_i2v_low"]),
            "--high-noise-diffusion-model",str(paths["wan22_i2v_high"]),
            "--t5xxl",str(paths["wan22_i2v_encoder"]),
            "--vae",str(paths["wan22_i2v_vae"]),
            "--vae-format","wan",
            "--steps",str(opts.get("steps",8)),
            "--cfg-scale",str(opts.get("cfg",3.5)),
            "--flow-shift",str(opts.get("flow_shift",5.0)),
            "--sampling-method","euler",
            "--video-frames",str(frames),
            "--fps",str(int(opts.get("fps") or 16)),
            "-W",str(opts["width"]),
            "-H",str(opts["height"]),
            "-i",init_image,
            "-p",prompt,
        ]
        full_prompt=prompt.strip()
        lora_tags=[]
        if opts.get("lora_enabled"):
            strength=float(opts.get("lora_strength",0.8) or 0.0)
            loras=[Path(paths[key]) for key in ("wan22_i2v_lora_high","wan22_i2v_lora_low") if paths.get(key) and Path(paths[key]).is_file()]
            if loras:
                require("--lora-model-dir")
                folder=loras[0].parent
                if any(lora.parent!=folder for lora in loras):
                    raise RuntimeError("Both Wan2.2 LoRA files must be in the same folder for --lora-model-dir.")
                args += ["--lora-model-dir",str(folder),"--lora-apply-mode","at_runtime"]
                require("--lora-apply-mode")
                lora_tags=[f"<lora:{lora.stem}:{strength:.2f}>" for lora in loras]
                args[args.index("-p")+1]=" ".join([full_prompt,*lora_tags])
        if opts.get("negative") and "--negative-prompt" in help_text:
            args += ["--negative-prompt",opts["negative"]]
        if str(opts.get("seed","-1")) not in ("","-1","random") and "--seed" in help_text:
            args += ["--seed",str(int(opts["seed"]))]
        if opts.get("offload") and "--offload-to-cpu" in help_text:
            args.append("--offload-to-cpu")
        append_runtime_options(args)
        args += ["-o",output]
        return args, " ".join([full_prompt,*lora_tags])

    if opts.get("model_family")=="sdxl":
        for flag in ("--model","--cfg-scale","--steps","--sampling-method","--scheduler","-W","-H","-p","-o"): require(flag)
        checkpoint=paths.get("sdxl_checkpoint") or paths["lustify_sdxl"]
        args=["--model",str(checkpoint),"--cfg-scale",str(opts["cfg"]),"--steps",str(opts["steps"]),"--sampling-method",opts["sampler"],"--scheduler",opts["scheduler"],"-W",str(opts["width"]),"-H",str(opts["height"]),"-p",prompt]
        if opts.get("negative"):
            require("--negative-prompt"); args += ["--negative-prompt",opts["negative"]]
        if str(opts.get("seed","-1")) not in ("","-1","random"):
            require("--seed"); args += ["--seed",str(int(opts["seed"]))]
        if opts.get("init_image"):
            require("--init-img"); require("--strength"); args += ["--init-img",str(opts["init_image"]),"--strength",str(opts.get("strength",0.65))]
        if opts.get("offload"):
            require("--offload-to-cpu"); args.append("--offload-to-cpu")
        append_runtime_options(args)
        args += ["-o",output]
        return args,prompt.strip()
    args=["--diffusion-model",str(paths["base"]),"--llm",str(paths["qwen"]),"--vae",str(paths["vae"]),"--cfg-scale",str(opts["cfg"]),"--steps",str(opts["steps"]),"--sampling-method",opts["sampler"],"--scheduler",opts["scheduler"],"--flow-shift",str(opts["flow_shift"]),"-W",str(opts["width"]),"-H",str(opts["height"]),"-p",prompt]
    required=("--diffusion-model","--llm","--vae","--cfg-scale","--steps","--sampling-method","--scheduler","--flow-shift","-W","-H","-p")
    if not opts.get("reference_image"):
        args += ["--tokenizer",str(paths["tokenizer"])]
        required += ("--tokenizer",)
    for flag in required:
        require(flag)
    full_prompt=prompt.strip()
    if opts.get("lora_enabled"):
        require("--lora-apply-mode")
        lora=Path(opts["lora_path"])
        tag=f"<lora:{lora.stem}:{opts['lora_strength']:.2f}>"
        full_prompt=("moss_xvstyle, " if not re.match(r"^moss_xvstyle\b",full_prompt,re.I) else "")+full_prompt+" "+tag
        args[args.index("-p")+1]=full_prompt
        args += ["--lora-model-dir",str(lora.parent),"--lora-apply-mode","at_runtime"]
        require("--lora-model-dir")
    if opts.get("negative"):
        require("--negative-prompt"); args += ["--negative-prompt",opts["negative"]]
    if str(opts.get("seed","-1")) not in ("","-1","random"):
        require("--seed")
        args += ["--seed",str(int(opts["seed"]))]
    if opts.get("offload"):
        require("--offload-to-cpu"); args.append("--offload-to-cpu")
    if opts.get("init_image"):
        require("--init-img"); require("--strength")
        args += ["--init-img",str(opts["init_image"]),"--strength",str(opts.get("strength",0.65))]
    if opts.get("reference_image"):
        for flag in ("--ref-image","--ref-image-args","--llm_vision"): require(flag)
        args += ["--llm_vision",str(paths["llm_vision"]),"--ref-image",str(opts["reference_image"]),"--ref-image-args","preset=qwen"]
    if opts.get("hires"):
        require("--hires"); require("--hires-scale"); require("--hires-upscaler")
        args += ["--hires","--hires-scale",str(opts.get("hires_scale",2.0)),"--hires-upscaler","Latent"]
    append_runtime_options(args)
    require("-o"); args += ["-o",output]
    return args,full_prompt


class GenerationWorker(QThread):
    output=Signal(str)
    completed=Signal(bool,str,dict)
    progress=Signal(int,int,str,str)

    def __init__(self,engine,paths,opts,prompt,outfile,log_dir):
        super().__init__(); self.engine=engine; self.paths=paths; self.opts=opts; self.prompt=prompt; self.outfile=outfile; self.log_dir=Path(log_dir); self.process=None; self.cancelled=False

    def cancel(self):
        self.cancelled=True
        if self.process and self.process.poll() is None:
            try: self.process.terminate()
            except OSError: pass

    def run(self):
        log_path=self.log_dir/f"generation_{time.strftime('%Y%m%d_%H%M%S')}_{threading.get_ident()}.log"
        started=time.monotonic()
        try:
            self.output.emit("Checking engine options (--help)...")
            help_started=time.monotonic()
            help_text=inspect_help(self.engine)
            help_seconds=time.monotonic()-help_started
            if self.cancelled: raise RuntimeError("Cancelled before generation started.")
            args,full_prompt=build_generation_args(self.paths,self.opts,self.prompt,self.outfile,help_text)
            command=[self.engine]+args
            self.output.emit("Starting local engine...")
            self.progress.emit(0,1,"Loading model","")
            env=os.environ.copy()
            launched=time.monotonic()
            self.process=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding="utf-8",errors="replace",bufsize=1,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),env=env)
            if os.name=="nt":
                try: psutil.Process(self.process.pid).nice(psutil.ABOVE_NORMAL_PRIORITY_CLASS)
                except (psutil.Error,OSError): pass
            lines=[]
            sampling_started=False
            sampling_at=None
            sampling_done_at=None
            first_line_at=None
            with log_path.open("w",encoding="utf-8") as log:
                prompt_index=args.index("-p") if "-p" in args else len(args)
                log.write("Command args (prompt omitted for privacy): "+repr(args[:prompt_index])+"\n")
                for line in self.process.stdout:
                    lines.append(line); log.write(line); log.flush()
                    clean=line.strip()
                    if first_line_at is None: first_line_at=time.monotonic()
                    if clean: self.output.emit(clean)
                    lower=clean.lower()
                    if not sampling_started and "generating image:" in lower:
                        sampling_started=True; sampling_at=time.monotonic()
                    if sampling_started:
                        progress_match=re.search(r"\|\s*[#=> ]+\s*\|\s*(\d+)\s*/\s*(\d+)",clean)
                        if progress_match:
                            eta_match=re.search(r"\bETA\s+([0-9:]+)",clean,re.I)
                            self.progress.emit(int(progress_match.group(1)),int(progress_match.group(2)),"Generating image",eta_match.group(1) if eta_match else "")
                        elif "sampling completed" in lower:
                            sampling_done_at=time.monotonic()
                            self.progress.emit(1,1,"Decoding output","")
                    if not sampling_started and ("loading" in lower or "load model" in lower or "model loaded" in lower):
                        self.progress.emit(0,1,"Loading model","")
                    if self.cancelled: break
            if self.cancelled and self.process.poll() is None:
                self.process.terminate()
                try: self.process.wait(timeout=5)
                except subprocess.TimeoutExpired: self.process.kill()
            code=self.process.wait(timeout=10)
            finished_at=time.monotonic()
            if not sampling_done_at and sampling_started:
                sampling_done_at=finished_at
            text="".join(lines)
            if self.cancelled: raise RuntimeError("Generation cancelled.")
            if code!=0: raise RuntimeError(f"Engine exited with code {code}. See log: {log_path}")
            if not Path(self.outfile).exists(): raise RuntimeError("Engine finished without creating an output file.")
            if output_media_type(Path(self.outfile)) is None: raise RuntimeError("Engine output is not a supported image or video file.")
            lora_ok=bool(re.search(r"apply_loras completed",text,re.I) or re.search(r"504\s*/\s*504",text))
            if self.opts.get("lora_enabled") and not lora_ok:
                raise RuntimeError(f"The log did not confirm LoRA application (apply_loras completed or 504/504). Log: {log_path}")
            def _gap(start,end):
                return round(max(0.0,end-start),2)
            load_end=sampling_at or sampling_done_at or finished_at
            timings={
                "help_s":_gap(started,started+help_seconds),
                "process_start_s":_gap(started,launched),
                "model_load_s":_gap(launched,load_end),
                "sampling_s":_gap(sampling_at or load_end,sampling_done_at or finished_at),
                "decode_s":_gap(sampling_done_at or finished_at,finished_at),
                "output_mb":round(Path(self.outfile).stat().st_size/1e6,2) if Path(self.outfile).is_file() else 0.0,
                "worker_total_s":_gap(started,finished_at),
            }
            self.progress.emit(1,1,"Saving output","")
            profile=" · ".join(f"{k}={v}" for k,v in timings.items())
            with log_path.open("a",encoding="utf-8") as log: log.write("[profile] "+profile+"\n")
            self.output.emit("[profile] "+profile)
            data={"output":self.outfile,"seed":self.opts.get("seed"),"engine_log":str(log_path),"effective_prompt":full_prompt,"timings":timings,"lora_confirmed":lora_ok if self.opts.get("lora_enabled") else None,"lora_tensor_count_reported":bool(re.search(r"504\s*/\s*504",text))}
            self.completed.emit(True,"Local generation complete",data)
        except Exception as exc:
            self.completed.emit(False,str(exc),{"output":self.outfile,"engine_log":str(log_path)})
