"""Domain HTTP endpoints with original paths and response contracts."""
from __future__ import annotations
from fastapi import APIRouter
import json
from fastapi import HTTPException, Request
from fastapi.responses import StreamingResponse
from backend.webui.streams import HEARTBEAT, SSE_HEADERS, queue_messages
from backend.webui.auto_loop import CONTROLLER as AUTO_LOOP
from backend.webui.schemas import AutoLoopStartReq

router = APIRouter()


@router.post("/api/auto/start")
def api_auto_start(req: AutoLoopStartReq):
    res = AUTO_LOOP.start(req.model_dump())
    if not res.get("ok"):
        raise HTTPException(400, res.get("error", "启动失败"))
    return res


@router.post("/api/auto/pause")
def api_auto_pause():
    res = AUTO_LOOP.pause()
    if not res.get("ok"):
        raise HTTPException(400, res.get("error", "暂停失败"))
    return res


@router.post("/api/auto/resume")
def api_auto_resume():
    res = AUTO_LOOP.resume()
    if not res.get("ok"):
        raise HTTPException(400, res.get("error", "恢复失败"))
    return res


@router.post("/api/auto/stop")
def api_auto_stop():
    res = AUTO_LOOP.stop()
    if not res.get("ok"):
        raise HTTPException(400, res.get("error", "停止失败"))
    return res


@router.get("/api/auto/status")
def api_auto_status():
    return {"ok": True, **AUTO_LOOP.status()}


@router.get("/api/auto/stream")
async def api_auto_stream(request: Request):
    q = AUTO_LOOP.subscribe()

    async def gen():
        try:
            async for msg in queue_messages(q, request, heartbeat=30):
                if msg is HEARTBEAT:
                    yield ": heartbeat\n\n"
                elif msg is not None:
                    kind = msg.get("kind", "state")
                    data = msg.get("data", {})
                    yield f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
        finally:
            AUTO_LOOP.unsubscribe(q)

    return StreamingResponse(gen(), media_type="text/event-stream", headers=SSE_HEADERS)
