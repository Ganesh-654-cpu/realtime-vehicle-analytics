"""Headless DeepStream runner with queued crossing-event HTTP writes.

Run inside the DeepStream 8 Linux environment with its matching pyds binding.
"""
from __future__ import annotations

import os
import queue
import signal
import sys
import threading
from pathlib import Path

import gi
gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst
import pyds

try:
    import requests
except ImportError as exc:
    raise SystemExit("Install requests in the DeepStream Python environment") from exc

ROOT = Path(__file__).resolve().parents[2]
RTSP_URL = os.getenv("RTSP_URL", "rtsp://127.0.0.1:8554/traffic")
API_URL = os.getenv("VEHICLE_API_URL", "http://127.0.0.1:8000").rstrip("/")
EVENT_URL = API_URL + os.getenv("API_EVENT_PATH", "/events")
PGIE = ROOT / "deepstream/configs/config_infer_primary_yolo.txt"
SGIE = ROOT / "deepstream/configs/config_infer_secondary_color.txt"
SDK_TRACKER = Path("/opt/nvidia/deepstream/deepstream/samples/configs/deepstream-app/config_tracker_NvDCF_perf.yml")
TRACKER = Path(os.getenv("TRACKER_CONFIG", SDK_TRACKER if SDK_TRACKER.exists() else ROOT / "deepstream/configs/tracker_config.yml"))
ANALYTICS = ROOT / "deepstream/configs/config_nvdsanalytics.txt"
EVENT_QUEUE: queue.Queue[dict | None] = queue.Queue(maxsize=1000)
STOP = threading.Event()
SEEN: set[tuple[int, int]] = set()
VEHICLES = {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}


def event_worker() -> None:
    session = requests.Session()
    while not STOP.is_set():
        try:
            event = EVENT_QUEUE.get(timeout=0.5)
        except queue.Empty:
            continue
        if event is None:
            EVENT_QUEUE.task_done()
            break
        try:
            response = session.post(EVENT_URL, json=event, timeout=4)
            response.raise_for_status()
        except requests.RequestException as exc:
            print(f"Event POST failed (event dropped): {exc}", file=sys.stderr)
        finally:
            EVENT_QUEUE.task_done()


def label_for(obj) -> str:
    try:
        node = obj.classifier_meta_list
        while node:
            classifier = pyds.NvDsClassifierMeta.cast(node.data)
            label_node = classifier.label_info_list
            while label_node:
                label = pyds.NvDsLabelInfo.cast(label_node.data)
                text = label.result_label
                if text:
                    return text.decode("utf-8").strip().lower() if isinstance(text, bytes) else str(text).strip().lower()
                label_node = label_node.next
            node = node.next
    except (StopIteration, AttributeError, TypeError):
        pass
    return "unknown"


def crossing_probe(_pad, info, _user_data):
    buffer = info.get_buffer()
    if buffer is None:
        return Gst.PadProbeReturn.OK
    batch = pyds.gst_buffer_get_nvds_batch_meta(hash(buffer))
    frame_node = batch.frame_meta_list
    while frame_node:
        try:
            frame = pyds.NvDsFrameMeta.cast(frame_node.data)
        except StopIteration:
            break
        object_node = frame.obj_meta_list
        while object_node:
            try:
                obj = pyds.NvDsObjectMeta.cast(object_node.data)
            except StopIteration:
                break
            if int(obj.class_id) in VEHICLES:
                crossing_labels: list[str] = []
                user_node = obj.obj_user_meta_list
                while user_node:
                    try:
                        user = pyds.NvDsUserMeta.cast(user_node.data)
                        analytics_type = pyds.nvds_get_user_meta_type("NVIDIA.DSANALYTICSOBJ.USER_META")
                        if user.base_meta.meta_type == analytics_type:
                            data = pyds.NvDsAnalyticsObjInfo.cast(user.user_meta_data)
                            crossing_labels.extend(str(x) for x in (data.lcStatus or []))
                    except (StopIteration, AttributeError, TypeError):
                        pass
                    user_node = user_node.next
                track_id = int(obj.object_id)
                key = (int(frame.pad_index), track_id)
                if crossing_labels and track_id != int(pyds.NVDS_OBJECT_ID_NONE) and key not in SEEN:
                    SEEN.add(key)
                    joined = " ".join(crossing_labels).upper()
                    payload = {
                        "vehicle_id": f"stream{frame.pad_index}-{track_id}",
                        "vehicle_type": VEHICLES[int(obj.class_id)],
                        "color": label_for(obj),
                        "direction": "OUT" if "OUT" in joined else "IN",
                    }
                    try:
                        EVENT_QUEUE.put_nowait(payload)
                    except queue.Full:
                        print("Event queue full; crossing event dropped", file=sys.stderr)
            object_node = object_node.next
        frame_node = frame_node.next
    return Gst.PadProbeReturn.OK


def make_pipeline() -> Gst.Pipeline:
    Gst.init(None)
    pipeline = Gst.Pipeline.new("vehicle-analytics")
    if pipeline is None:
        raise RuntimeError("Could not create GStreamer pipeline")

    def make(factory: str, name: str):
        element = Gst.ElementFactory.make(factory, name)
        if element is None:
            raise RuntimeError(f"Missing GStreamer element {factory}; check DeepStream installation")
        pipeline.add(element)
        return element

    source = make("nvurisrcbin", "source")
    source.set_property("uri", RTSP_URL)
    source.set_property("latency", 200)
    mux = make("nvstreammux", "stream-muxer")
    mux.set_property("batch-size", 1)
    mux.set_property("width", 1920)
    mux.set_property("height", 1080)
    mux.set_property("live-source", 1)
    mux.set_property("batched-push-timeout", 40000)
    pgie = make("nvinfer", "primary-detector")
    pgie.set_property("config-file-path", str(PGIE))
    tracker = make("nvtracker", "nvdcf-tracker")
    tracker.set_property("tracker-width", 640)
    tracker.set_property("tracker-height", 384)
    tracker.set_property("ll-lib-file", "/opt/nvidia/deepstream/deepstream/lib/libnvds_nvmultiobjecttracker.so")
    tracker.set_property("ll-config-file", str(TRACKER))
    sgie = make("nvinfer", "color-classifier")
    sgie.set_property("config-file-path", str(SGIE))
    analytics = make("nvdsanalytics", "line-crossing")
    analytics.set_property("config-file", str(ANALYTICS))
    sink = make("fakesink", "headless-output")
    sink.set_property("sync", False)

    mux_sink = mux.request_pad_simple("sink_0")
    if mux_sink is None:
        raise RuntimeError("Could not request nvstreammux sink pad")

    def on_source_pad(_source, pad):
        if mux_sink.is_linked():
            return
        result = pad.link(mux_sink)
        if result != Gst.PadLinkReturn.OK:
            print(f"Could not link RTSP source pad: {result}", file=sys.stderr)

    source.connect("pad-added", on_source_pad)
    if not Gst.Element.link_many(mux, pgie, tracker, sgie, analytics, sink):
        raise RuntimeError("Could not link DeepStream pipeline elements")
    analytics.get_static_pad("src").add_probe(Gst.PadProbeType.BUFFER, crossing_probe, None)
    return pipeline


def main() -> int:
    for config in (PGIE, SGIE, TRACKER, ANALYTICS):
        if not config.is_file():
            raise SystemExit(f"Missing config file: {config}")
    if not API_URL.startswith(("http://", "https://")):
        raise SystemExit("VEHICLE_API_URL must start with http:// or https://")
    writer = threading.Thread(target=event_worker, name="event-writer", daemon=True)
    writer.start()
    pipeline = make_pipeline()
    loop = GLib.MainLoop()
    bus = pipeline.get_bus()
    bus.add_signal_watch()

    def on_message(_bus, message, _loop):
        if message.type == Gst.MessageType.ERROR:
            error, debug = message.parse_error()
            print(f"Pipeline error: {error}; {debug}", file=sys.stderr)
            loop.quit()
        elif message.type == Gst.MessageType.EOS:
            loop.quit()

    bus.connect("message", on_message, loop)
    signal.signal(signal.SIGINT, lambda *_: loop.quit())
    signal.signal(signal.SIGTERM, lambda *_: loop.quit())
    try:
        if pipeline.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
            raise RuntimeError("Pipeline could not enter PLAYING state")
        print(f"RTSP: {RTSP_URL}\nEvent API: {EVENT_URL}")
        loop.run()
    finally:
        pipeline.set_state(Gst.State.NULL)
        STOP.set()
        try:
            EVENT_QUEUE.put_nowait(None)
        except queue.Full:
            pass
        writer.join(timeout=5)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
