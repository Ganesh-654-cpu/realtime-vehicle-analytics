"""Prepare YOLOv8 + vehicle-color ONNX and DeepStream parser inside Colab.

Run only after selecting the Colab T4 runtime and confirming DeepStream 8.0.
Large binaries stay in /content/models and are intentionally excluded from Git.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
BUILD = Path("/content/vehicle-model-build")
MODELS = Path("/content/models")
YOLO_REPO = BUILD / "DeepStream-Yolo"
CUDA_VER = os.getenv("CUDA_VER", "12.8")


def run(*args: str, cwd: Path | None = None, env=None) -> None:
    print("+", " ".join(args), flush=True)
    subprocess.run(args, cwd=cwd, env=env, check=True)


def require(command: str) -> None:
    if shutil.which(command) is None:
        raise SystemExit(f"Required command not found: {command}")


def main() -> None:
    require("git")
    require("make")
    if not shutil.which("deepstream-app"):
        raise SystemExit("DeepStream is not installed in this Colab runtime. Select the prepared DeepStream 8.0 environment first.")
    BUILD.mkdir(parents=True, exist_ok=True)
    MODELS.mkdir(parents=True, exist_ok=True)

    # Lightweight tools only; Torch is expected from the active Colab image.
    run(sys.executable, "-m", "pip", "install", "-q", "ultralytics", "onnx", "onnxslim", "timm", "huggingface_hub", "requests")
    import torch
    if not torch.cuda.is_available():
        raise SystemExit("CUDA is not visible to Python. Re-select the T4 runtime and rerun.")
    print("CUDA device:", torch.cuda.get_device_name(0))

    if not YOLO_REPO.exists():
        run("git", "clone", "--depth", "1", "https://github.com/marcoslucianops/DeepStream-Yolo.git", str(YOLO_REPO))
    export_helper = YOLO_REPO / "utils" / "export_yoloV8.py"
    if not export_helper.exists():
        raise SystemExit("DeepStream-Yolo YOLOv8 export helper was not found")

    from ultralytics import YOLO
    detector = YOLO("yolov8s.pt")  # official pretrained COCO vehicle detector
    weight_path = Path(detector.ckpt_path).resolve()
    shutil.copy2(weight_path, YOLO_REPO / "yolov8s.pt")
    run(sys.executable, str(export_helper), "-w", "yolov8s.pt", "--dynamic", cwd=YOLO_REPO)
    onnx_candidates = list(YOLO_REPO.glob("*.onnx"))
    if not onnx_candidates:
        raise SystemExit("YOLO exporter finished without an ONNX file; inspect the export output")
    # Export script writes the ONNX next to the weights; use its result.
    detector_onnx = next((p for p in onnx_candidates if "yolov8s" in p.name), onnx_candidates[0])
    shutil.copy2(detector_onnx, MODELS / "vehicle_yolo.onnx")
    labels = detector.names
    with (MODELS / "vehicle_labels.txt").open("w", encoding="utf-8") as handle:
        for class_id in range(len(labels)):
            handle.write(f"{labels[class_id]}\n")

    build_env = os.environ.copy()
    build_env["CUDA_VER"] = CUDA_VER
    parser_dir = YOLO_REPO / "nvdsinfer_custom_impl_Yolo"
    run("make", "clean", cwd=parser_dir, env=build_env)
    run("make", cwd=parser_dir, env=build_env)
    parser = parser_dir / "libnvds_infercustomparser.so"
    if not parser.exists():
        parser = parser_dir / "libnvdsinfer_custom_impl_Yolo.so"
    if not parser.exists():
        candidates = list(parser_dir.glob("*.so"))
        if not candidates:
            raise SystemExit("YOLO parser build produced no shared library")
        parser = candidates[0]
    shutil.copy2(parser, MODELS / "libnvdsinfer_custom_impl_Yolo.so")

    # Published MIT-licensed EfficientNet-B4 vehicle color checkpoint.
    from huggingface_hub import hf_hub_download
    checkpoint = hf_hub_download(repo_id="piotreksl/vehicle-color-recognition", filename="best_model.pth")
    state = torch.load(checkpoint, map_location="cpu", weights_only=False)
    state_dict = state.get("model_state_dict", state)
    colors = ["beige", "black", "blue", "brown", "gold", "green", "grey", "orange", "pink", "purple", "red", "silver", "white", "yellow"]
    import timm
    import torch.nn as nn
    classifier = timm.create_model("efficientnet_b4", pretrained=False, num_classes=len(colors), drop_rate=0.4)
    classifier.load_state_dict(state_dict)
    classifier.eval()

    class NormalizeAndClassify(nn.Module):
        def __init__(self, model):
            super().__init__()
            self.model = model
            self.register_buffer("mean", torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1))
            self.register_buffer("std", torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1))

        def forward(self, image):
            return self.model((image / 255.0 - self.mean) / self.std)

    wrapped = NormalizeAndClassify(classifier).eval()
    torch.onnx.export(
        wrapped, torch.zeros(1, 3, 380, 380), str(MODELS / "vehicle_color_classifier.onnx"),
        input_names=["input"], output_names=["output"], dynamic_axes={"input": {0: "batch"}, "output": {0: "batch"}},
        opset_version=17,
    )
    (MODELS / "vehicle_color_labels.txt").write_text("".join(f"{name}\n" for name in colors), encoding="utf-8")
    print("Prepared detector, YOLO parser, and color classifier in", MODELS)
    print("Now start the API and RTSP stream, set notebook endpoints, then run the pipeline.")


if __name__ == "__main__":
    main()
