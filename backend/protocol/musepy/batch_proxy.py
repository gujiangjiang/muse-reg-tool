"""CLI proxy ownership; runner instance retains all scheduling state."""
import random
from backend.network.proxy_cli import mkproxy, proxy_endpoint


def _resolve_ip(self, line):
    if not self.resolve_ip:
        return None, True
    with self._lk:
        if line in self._ipcache:
            cached = self._ipcache[line]
            return cached, cached is not None
    try:
        ip = self.ip_resolver(mkproxy(line))
        if ip is not None and not (isinstance(ip, str) and ip.count(".") == 3):
            ip = None
    except Exception:
        ip = None
    with self._lk:
        self._ipcache[line] = ip
    return ip, ip is not None


def _pick_proxy(self, *, current=None, avoid=None):
    for _ in range(400):
        line = random.choice(self.PX)
        with self._lk:
            if line in self._pool_bad or line == avoid:
                continue
            if line != current and line in self._proxy_claims:
                continue
            self._proxy_claims.add(line)
        ip, ok = self._resolve_ip(line)
        if not ok:
            with self._lk:
                self._pool_bad.add(line)
                self._proxy_claims.discard(line)
            continue
        with self._lk:
            self._proxy_claims.add(line)
        return line, ip
    if current is not None and current not in self._pool_bad:
        with self._lk:
            self._proxy_claims.add(current)
        return current, self._ipcache.get(current)
    for _ in range(len(self.PX)):
        with self._lk:
            free = [item for item in self.PX
                    if item not in self._pool_bad and item not in self._proxy_claims
                    and item != avoid]
            if not free:
                break
            line = random.choice(free)
            self._proxy_claims.add(line)
        ip, ok = self._resolve_ip(line)
        if ok:
            return line, ip
        with self._lk:
            self._proxy_claims.discard(line)
    if current is not None:
        with self._lk:
            self._proxy_claims.add(current)
        return current, self._ipcache.get(current)
    with self._lk:
        shared = list(self._proxy_claims) or list(self.PX)
    line = random.choice(shared)
    print(f"[i] proxy pool exhausted; sharing {proxy_endpoint(line)}", flush=True)
    with self._lk:
        self._proxy_claims.add(line)
    return line, self._ipcache.get(line)


def _release(self, line):
    if not line:
        return
    with self._lk:
        self._proxy_claims.discard(line)
