"""Bounded SSE bridge for the synchronous gateway and native Ollama transport."""
import asyncio
import json
from queue import Empty, Full, Queue
from threading import Event
from time import perf_counter

from fastapi.responses import StreamingResponse

from .inference import ProviderError


def sse(data, event=None):
    prefix = f"event: {event}\n" if event else ""
    return prefix + "data: " + (data if data == "[DONE]" else json.dumps(data, ensure_ascii=False)) + "\n\n"


class Stream:
    def __init__(self, started, resources):
        self.events = Queue(maxsize=16)
        self.cancelled = Event()
        self.resources = resources
        self.started = started
        self.metrics = dict(requested=True, mode="native", ttft_ms=None, partial=False,
                            client_disconnected=False, upstream_termination=None)
        self.model = None
        self.visible = False

    def check(self):
        if self.cancelled.is_set():
            self.metrics["client_disconnected"] = True
            raise ProviderError("client_cancelled", "Client cancelled the stream", 499)
        if self.resources.stopped or self.resources.monitor_fault:
            raise ProviderError("gpu_safety_stop", "GPU monitoring stopped the stream", 503)

    def emit(self, kind, data):
        while True:
            self.check()
            try:
                self.events.put((kind, data), timeout=.1)
                return
            except Full:
                continue

    def content(self, content):
        if not content:
            return
        self.check()
        if self.metrics["ttft_ms"] is None:
            self.metrics["ttft_ms"] = (perf_counter() - self.started) * 1000
        self.emit("content", {"content": content, "model": self.model})
        self.visible = True

    def uncertain(self):
        self.metrics["upstream_termination"] = "unconfirmed"
        # Closing HTTP does not prove Ollama stopped; inhibit further dispatch.
        with self.resources.lock:
            self.resources.monitor_fault = True


def response_for(stream, invoke, encode, release):
    async def events():
        loop = asyncio.get_running_loop()
        try:
            worker = loop.run_in_executor(None, invoke)
        except RuntimeError:
            release()
            raise
        worker.add_done_callback(lambda _: release())
        heartbeat = loop.time() + 5
        try:
            while True:
                try:
                    kind, data = stream.events.get_nowait()
                except Empty:
                    if worker.done():
                        try:
                            result = worker.result()
                        except ProviderError as error:
                            yield from_error(encode, error)
                        except Exception:
                            yield from_error(encode, ProviderError("stream_failed", "Gateway could not complete the stream", 500))
                        else:
                            for frame in encode("done", result):
                                yield frame
                        break
                    if loop.time() >= heartbeat:
                        yield ": keepalive\n\n"
                        heartbeat = loop.time() + 5
                    await asyncio.sleep(.01)
                else:
                    if kind == "content" and stream.resources.stopped:
                        continue
                    for frame in encode(kind, data):
                        yield frame
        finally:
            if not worker.done():
                stream.cancelled.set()

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def from_error(encode, error):
    return "".join(encode("error", {"code": error.code, "message": str(error), "status": error.status}))
