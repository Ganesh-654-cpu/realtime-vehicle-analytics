# Real-Time Vehicle Analytics

RTSP video from MediaMTX is processed by NVIDIA DeepStream 8.0 on a Colab T4. A YOLO primary detector, NvDCF tracker, secondary vehicle-color classifier, and `nvdsanalytics` line crossing produce events for the existing FastAPI/PostgreSQL API. A React dashboard reads the API.

## Existing work reused

`backend/` already contains the FastAPI routes, SQLAlchemy event model, schemas, and database connection configuration. This implementation does not recreate the reported MediaMTX/PostgreSQL setup. The reported Colab and service status is not verified by this repository. The local `.env` is ignored; never publish credentials.

## New source

`deepstream/` has pipeline, primary/secondary inference, tracker, and line-crossing configs plus a Python DeepStream runner that queues HTTP event writes away from the GStreamer probe. `frontend/` is a Vite/React dashboard polling counts, color breakdown, and recent events. `colab/prepare_models.py` prepares downloadable model artifacts in Colab, and `colab/Vehicle_Analytics_Colab.ipynb` guides the run.

## Important prerequisites

- Colab with NVIDIA T4 and DeepStream 8.0 already available. NVIDIA documents DeepStream 8.0 dGPU for Ubuntu 24.04, CUDA 12.8, GStreamer 1.24.2, TensorRT 10.9+ and supported NVIDIA drivers. Colab images can change; verify the active runtime.
- RTSP endpoint reachable **from that same Colab VM**. `127.0.0.1` works only if MediaMTX is in that VM.
- FastAPI endpoint reachable from Colab. A Colab loopback URL cannot reach a Windows-hosted API. Use a secured tunnel or reachable hosted service and keep credentials secret.
- Network access in Colab for first-run model preparation. The included script exports pretrained YOLOv8s and builds a matching community DeepStream parser, and exports an MIT-tagged vehicle-color checkpoint to ONNX. Review model licenses before reuse. First preparation downloads hundreds of MB and can take several minutes.
- Node.js 20+ for the dashboard.

Install/runtime references: [DeepStream 8.0 installation](https://docs.nvidia.com/metropolis/deepstream/8.0/text/DS_Installation.html), [NvDsAnalytics line crossing](https://docs.nvidia.com/metropolis/deepstream/8.0/text/DS_plugin_gst-nvdsanalytics.html), [Python bindings](https://docs.nvidia.com/metropolis/deepstream/8.0/text/DS_Python_Sample_Apps.html).

## Run frontend

```powershell
cd frontend
npm install
npm run dev
```

Set `VITE_API_BASE_URL` and `VITE_STREAM_PAGE_URL` in `frontend/.env.local` if needed. The existing API CORS allowlist already allows Vite on localhost. Start the existing API with `uvicorn app:app --host 0.0.0.0 --port 8000` from `backend/`, only when its configured database is reachable. The video panel embeds MediaMTX's HLS web player; the default `http://127.0.0.1:8888/traffic` works only when MediaMTX runs on the same PC. If it runs in Colab, set the variable to a browser-reachable HLS player URL for that Colab stream and restart Vite.

## Run inference

Open `colab/Vehicle_Analytics_Colab.ipynb`, select the T4 runtime, extract this source into `/content/vehicle-analytics`, run the environment check and model-preparation cell, then set the RTSP/API URLs before starting the pipeline. The runner uses the SDK-matched `pyds` binding and GStreamer introspection. Dashboard polling interval is 2 seconds.

The event payload matches existing `POST /events`: `vehicle_id`, `vehicle_type`, `color`, `direction`; the database generates `detected_at`. Verify PostgreSQL's existing `vehicle_events.id` column has an identity/sequence default before insertion (the Python model does not migrate or create tables). MediaMTX must be serving the `traffic` path over HLS on port 8888 for the default player URL. The embedded feed is the MediaMTX source video; this runner does not draw DeepStream bounding boxes into the video.

## GitHub hygiene

The provided repository is `Ganesh-654-cpu/realtime-vehicle-analytics`. The repository contains source and configuration only. Never commit `.env`, tokens, tunnel URLs, model weights, TensorRT engines, local videos, or `venv/`.
