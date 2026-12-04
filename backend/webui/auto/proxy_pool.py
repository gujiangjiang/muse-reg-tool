"""Sticky 代理的原子领取与引用计数；复用控制器的锁和租用状态。"""
import logging
import random
from typing import Optional

from backend.network.proxy_cli import proxy_endpoint

logger = logging.getLogger("auto_loop")


def pick_proxy(owner, *, current: Optional[str] = None, avoid: Optional[str] = None) -> str:
    with owner._lock:
        if not owner._proxy_pool:
            return (owner._options.get("proxy") or "").strip()

        if current and current not in owner._pool_bad and current != avoid:
            owner._proxy_claims.setdefault(current, 1)
            return current

        free_candidates = [
            p for p in owner._proxy_pool
            if p not in owner._pool_bad and p not in owner._proxy_claims and p != avoid
        ]
        if free_candidates:
            chosen = random.choice(free_candidates)
            owner._proxy_claims[chosen] = owner._proxy_claims.get(chosen, 0) + 1
            return chosen

        fallback_free = [
            p for p in owner._proxy_pool
            if p not in owner._pool_bad and p not in owner._proxy_claims
        ]
        if fallback_free:
            chosen = random.choice(fallback_free)
            owner._proxy_claims[chosen] = owner._proxy_claims.get(chosen, 0) + 1
            return chosen

        # 池耗尽时保留 WebUI 原有共享策略，每个持有者都计数。
        non_bad = [p for p in owner._proxy_pool if p not in owner._pool_bad]
        pool = non_bad or list(owner._proxy_pool)
        chosen = random.choice(pool)
        logger.info(f"[auto_loop] 代理池已满载，共享代理节点: {proxy_endpoint(chosen)}")
        owner._proxy_claims[chosen] = owner._proxy_claims.get(chosen, 0) + 1
        return chosen


def release_proxy(owner, line: Optional[str]) -> None:
    if not line:
        return
    with owner._lock:
        remaining = owner._proxy_claims.get(line, 0) - 1
        if remaining > 0:
            owner._proxy_claims[line] = remaining
        else:
            owner._proxy_claims.pop(line, None)
