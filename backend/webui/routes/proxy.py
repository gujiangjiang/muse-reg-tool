"""Domain HTTP endpoints with original paths and response contracts."""
from __future__ import annotations
from fastapi import APIRouter
import time
from concurrent.futures import ThreadPoolExecutor
from fastapi import HTTPException
from backend.webui.schemas import ProxyTestReq

router = APIRouter()


@router.post("/api/proxy/test")
def api_proxy_test(req: ProxyTestReq):
    from backend.network.http_client import create_http_session

    timeout = max(1, min(int(req.timeout or 8), 60))
    test_url = (req.test_url or "https://api.ipify.org?format=json").strip()
    proxies = [p.strip() for p in (req.proxies or []) if p and p.strip()]
    if not proxies:
        raise HTTPException(400, "proxies 不能为空")

    def _test_one(proxy: str):
        t0 = time.perf_counter()
        sess = None
        try:
            sess = create_http_session(proxy=proxy, impersonate="chrome142")
            resp = sess.get(test_url, timeout=timeout)
            latency = int((time.perf_counter() - t0) * 1000)
            if resp.status_code != 200:
                return {"ok": False, "latency_ms": latency, "error": f"HTTP {resp.status_code}"}
            try:
                ip = resp.json().get("ip", "")
            except Exception:
                ip = (resp.text or "").strip()[:64]
            return {"ok": True, "latency_ms": latency, "ip": ip}
        except Exception as e:
            latency = int((time.perf_counter() - t0) * 1000)
            return {"ok": False, "latency_ms": latency, "error": str(e)[:140]}
        finally:
            if sess is not None:
                try:
                    sess.close()
                except Exception:
                    pass

    results = {}
    with ThreadPoolExecutor(max_workers=min(20, len(proxies))) as ex:
        for proxy, res in zip(proxies, ex.map(_test_one, proxies)):
            results[proxy] = res
    return {"ok": True, "results": results}
