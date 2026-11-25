# Colab T4 run guide

Use the existing Colab VM for GPU inference; the laptop's Intel UHD is not used. These instructions do not assume the previously reported runtime is still active.

## Verify first (read-only)

```bash
nvidia-smi
lsb_release -a
deepstream-app --version
gst-inspect-1.0 nvstreammux nvtracker nvinfer nvdsanalytics
```

DeepStream 8.0's dGPU guide lists Ubuntu 24.04, CUDA 12.8, GStreamer 1.24.2, TensorRT 10.9+ and a supported driver. If missing, use NVIDIA's official install/container path; installing DeepStream from scratch may take much longer than ten minutes and several GB. Avoid blindly changing a managed Colab image.

## Reuse the RTSP source

The default URI is `rtsp://127.0.0.1:8554/traffic`; loopback only works when MediaMTX runs in the same Colab VM. Otherwise point `RTSP_URL` to a reachable host. Confirm the stream before starting inference.

## Prepare model artifacts

Open `Vehicle_Analytics_Colab.ipynb` and run its model-preparation cell, or from the extracted project root run:

```bash
python3 colab/prepare_models.py
```

This downloads/exports YOLOv8s, compiles the DeepStream-Yolo parser with `CUDA_VER=12.8`, and exports an MIT-tagged EfficientNet-B4 vehicle-color checkpoint. ONNX, labels and parser files go under `/content/models/`, not Git. It needs internet and a working DeepStream build toolchain. COCO vehicle class IDs are 2, 3, 5, 7. DeepStream generates TensorRT engines on first inference.

## Run

Make the API reachable from Colab. Windows/Colab loopback addresses are separate. If the existing API is on your PC, start it locally and expose port 8000 through a temporary protected tunnel; use that public URL in Colab. Keep tunnel tokens private. Set:

```bash
export VEHICLE_API_URL='https://your-secure-api.example'
export RTSP_URL='rtsp://127.0.0.1:8554/traffic'
python3 deepstream/python/run_pipeline.py
```

`VEHICLE_API_URL` is the base URL; event path defaults to `/events`. Requires DeepStream 8, compatible `pyds`, GStreamer Python introspection, and `requests`. The Python runner queues crossing events to a worker thread. `deepstream-app -c deepstream/configs/vehicle_analytics.txt` runs the configured reference app but does not load the Python event probe.

## Show live video in the dashboard

MediaMTX's HLS web player is available at `http://<mediamtx-host>:8888/traffic` when the `traffic` path is published. MediaMTX must be reachable from the laptop browser; Colab's `127.0.0.1` is not the laptop. Use a browser-reachable tunnel/proxy URL for Colab's HLS web player, then set it in `frontend/.env.local` as `VITE_STREAM_PAGE_URL=<reachable-player-page>` and restart Vite. The panel displays the MediaMTX input video; the current DeepStream Python runner does not encode boxes back into the video.

The sample line is horizontal at y=540 in a 1920x1080 view. Adjust coordinates and direction for the camera. Check API `/health`, `/events/recent`, `/analytics/counts`, `/analytics/colors`, and open the dashboard. Verify color labels against the classifier model's labels.
