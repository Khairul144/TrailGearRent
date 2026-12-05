"""Rate limiting sederhana berbasis Django cache (tanpa layanan eksternal).

Sifat: sementara (sliding window kasar), BUKAN permanent IP ban.
Counter disimpan di cache; saat TTL habis, hitungan kembali nol.

Konfigurasi (settings.py):
- RATE_LIMIT_REGISTER_ATTEMPTS / RATE_LIMIT_REGISTER_WINDOW
- RATE_LIMIT_LOGIN_ATTEMPTS    / RATE_LIMIT_LOGIN_WINDOW

Catatan: CACHES di settings memakai FileBasedCache agar counter bertahan
melewati restart `runserver`.
"""

import hashlib
import ipaddress

from django.conf import settings
from django.core.cache import cache


def _valid_ip(raw):
    """Validasi dan normalisasi alamat IPv4/IPv6; kembalikan None jika tidak valid."""
    candidate = (raw or "").strip()
    if not candidate:
        return None
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def client_ip(request):
    """Ambil IP klien secara aman (mendukung 1 hop Nginx maupun 2 hop Load Balancer).

    Header X-Real-IP / X-Forwarded-For HANYA dipercaya apabila REMOTE_ADDR
    terdaftar di settings.TRUSTED_PROXY_IPS. Selain itu (koneksi langsung atau
    proxy tak tepercaya), header proxy diabaikan total untuk mencegah IP spoofing.
    """
    remote_addr = _valid_ip(request.META.get("REMOTE_ADDR")) or "0.0.0.0"
    trusted_raw = getattr(settings, "TRUSTED_PROXY_IPS", set()) or set()
    trusted = {ip for ip in (_valid_ip(t) for t in trusted_raw) if ip}

    if trusted and remote_addr in trusted:
        # 1. Jika X-Forwarded-For tersedia, pindai dari kanan ke kiri dan lewati
        #    semua IP trusted proxy (aman untuk multi-hop: Client -> LB -> Web -> Django).
        xff = (request.META.get("HTTP_X_FORWARDED_FOR") or "").strip()
        if xff:
            parts = [ip for ip in (_valid_ip(p) for p in xff.split(",")) if ip]
            for ip in reversed(parts):
                if ip not in trusted:
                    return ip
            if parts:
                return parts[0]

        # 2. Fallback ke X-Real-IP (di-set langsung oleh Nginx dengan $remote_addr).
        real_ip = _valid_ip(request.META.get("HTTP_X_REAL_IP"))
        if real_ip:
            return real_ip

    return remote_addr


def identity_hash(identifier):
    """Hash identifier agar cache key tidak berisi email/username mentah."""
    return hashlib.sha256(identifier.strip().lower().encode("utf-8")).hexdigest()[:16]


def register_key(ip):
    return f"rl:register:{ip}"


def login_keys(ip, identifier):
    keys = [f"rl:login:ip:{ip}"]
    if identifier:
        keys.append(f"rl:login:id:{ip}:{identity_hash(identifier)}")
    return keys


def attempt_count(key):
    return int(cache.get(key, 0) or 0)


def is_blocked(key, limit):
    return attempt_count(key) >= limit


def bump(key, window):
    """Naikkan counter. Kembalikan nilai setelah dinaikkan."""
    if cache.add(key, 1, window):
        return 1
    try:
        return cache.incr(key)
    except ValueError:
        # Key hilang di antara get dan incr.
        cache.set(key, 1, window)
        return 1


def register_bump(ip):
    return bump(register_key(ip), settings.RATE_LIMIT_REGISTER_WINDOW)


def register_blocked(ip):
    return is_blocked(register_key(ip), settings.RATE_LIMIT_REGISTER_ATTEMPTS)


def login_blocked(ip, identifier):
    limit = settings.RATE_LIMIT_LOGIN_ATTEMPTS
    return any(is_blocked(k, limit) for k in login_keys(ip, identifier))


def login_bump(ip, identifier):
    window = settings.RATE_LIMIT_LOGIN_WINDOW
    for key in login_keys(ip, identifier):
        bump(key, window)


def login_reset(ip, identifier):
    for key in login_keys(ip, identifier):
        cache.delete(key)


def reset_ip(ip, identifiers=()):
    """Hapus seluruh counter rate-limit (register & login) untuk satu IP."""
    if not ip:
        return
    ip = ip.strip()
    cache.delete(register_key(ip))
    cache.delete(f"rl:login:ip:{ip}")
    for ident in identifiers:
        if ident:
            cache.delete(f"rl:login:id:{ip}:{identity_hash(ident)}")


def reset_all():
    """Bersihkan seluruh cache rate-limit."""
    cache.clear()


def ip_status(ip):
    """Status counter rate-limit saat ini untuk satu IP."""
    reg_cnt = attempt_count(register_key(ip))
    reg_lim = settings.RATE_LIMIT_REGISTER_ATTEMPTS
    log_cnt = attempt_count(f"rl:login:ip:{ip}")
    log_lim = settings.RATE_LIMIT_LOGIN_ATTEMPTS
    return {
        "ip": ip,
        "register_count": reg_cnt,
        "register_limit": reg_lim,
        "register_blocked": reg_cnt >= reg_lim,
        "login_count": log_cnt,
        "login_limit": log_lim,
        "login_blocked": log_cnt >= log_lim,
        "any_active": reg_cnt > 0 or log_cnt > 0,
        "any_blocked": (reg_cnt >= reg_lim) or (log_cnt >= log_lim),
    }
