#!/usr/bin/env python3
"""
hi2_smtp_test.py — check hi2.in / telegmail.com via SMTP RCPT TO
API dead → use MX (mail.hi2.in:25)

IMPORTANT:
  Outbound port 25 is blocked on many home/ISP/mobile/cloud networks.
  If you get TimeoutError → run this on a VPS / server where port 25 is open,
  or use a SOCKS5 proxy that allows SMTP (set PROXY below).

Observed:
  250 Accepted                              → taken
  550 blocked by the FakeMail User          → taken
  550 does not exist or Owner deleted       → available
"""

import smtplib
import socket
import time
import os

MX_HOST = "mail.hi2.in"
MX_PORT = 25
TIMEOUT = 20  # seconds

# Optional SOCKS5 proxy (leave empty if not using)
# Format: "socks5://user:pass@host:port"  or  "socks5://host:port"
PROXY = os.environ.get("SMTP_PROXY", "").strip()


def _make_socket():
    """Create socket, optionally through SOCKS5 proxy."""
    if not PROXY:
        return socket.create_connection((MX_HOST, MX_PORT), timeout=TIMEOUT)

    try:
        import socks  # PySocks
    except ImportError:
        raise RuntimeError(
            "PROXY set but PySocks not installed. Run: pip install PySocks"
        )

    url = PROXY
    if "://" in url:
        url = url.split("://", 1)[1]
    auth = None
    if "@" in url:
        creds, url = url.rsplit("@", 1)
        if ":" in creds:
            user, pwd = creds.split(":", 1)
            auth = (user, pwd)
    host, port_s = url.rsplit(":", 1)
    port = int(port_s)

    sock = socks.socksocket()
    sock.set_proxy(
        socks.SOCKS5, host, port,
        username=auth[0] if auth else None,
        password=auth[1] if auth else None,
    )
    sock.settimeout(TIMEOUT)
    sock.connect((MX_HOST, MX_PORT))
    return sock


def check_one(email: str) -> tuple[str, int, str]:
    """
    Returns (status, smtp_code, raw_msg)
    status: available | taken | error
    """
    email = email.strip().lower()
    try:
        sock = _make_socket()
        s = smtplib.SMTP(timeout=TIMEOUT)
        s.sock = sock
        s.file = sock.makefile("rb")
        code, msg = s.getreply()
        if code != 220:
            return "error", code, f"banner: {msg}"

        s.ehlo("probe.local")
        code, _ = s.mail("<>")
        if code != 250:
            try:
                s.quit()
            except Exception:
                pass
            return "error", code, f"MAIL FROM rejected ({code})"

        code, msg = s.rcpt(email)
        try:
            s.quit()
        except Exception:
            pass

        raw = msg.decode(errors="replace") if isinstance(msg, bytes) else str(msg)
        raw_l = raw.lower()

        if code == 250:
            return "taken", code, raw

        if code == 550:
            if "blocked by the fakemail user" in raw_l:
                return "taken", code, raw
            if "does not exist" in raw_l:
                return "available", code, raw
            return "taken", code, raw

        return "error", code, raw

    except socket.timeout:
        return "error", 0, "TimeoutError: timed out (port 25 likely blocked on your network)"
    except ConnectionRefusedError:
        return "error", 0, "Connection refused"
    except Exception as e:
        return "error", 0, f"{type(e).__name__}: {e}"


def main():
    print(f"MX      : {MX_HOST}:{MX_PORT}")
    print(f"timeout : {TIMEOUT}s")
    print(f"proxy   : {PROXY or '(none)'}")
    print()

    # quick connectivity check first
    print("connectivity check...")
    try:
        sock = _make_socket()
        sock.close()
        print("  → port 25 reachable\n")
    except Exception as e:
        print(f"  → FAIL: {e}")
        print()
        print("Port 25 is blocked on this network.")
        print("Fix options:")
        print("  1. Run on a VPS (Hetzner / DO / Contabo) where outbound 25 works")
        print("  2. Use SOCKS5 proxy that allows SMTP:")
        print("       export SMTP_PROXY=socks5://user:pass@host:port")
        print("       python3 hi2_smtp_test.py")
        print("  3. pip install PySocks  (needed for proxy)")
        return

    tests = [
        "test@hi2.in",
        "admin@hi2.in",
        "info@hi2.in",
        "user@telegmail.com",
        f"darkempire{int(time.time())}@hi2.in",
        "zzzztest99999xyz@hi2.in",
        "randomxyz123456789@hi2.in",
        "freebox999888@hi2.in",
    ]

    print(f"checking {len(tests)} emails...\n")
    results = []
    for email in tests:
        status, code, raw = check_one(email)
        results.append((email, status))
        icon = {"available": "✅", "taken": "❌", "error": "⚠️"}.get(status, "?")
        print(f"{icon} {email}")
        print(f"   status : {status}")
        print(f"   smtp   : {code}")
        print(f"   msg    : {raw[:140]}")
        print()
        time.sleep(0.4)

    avail = sum(1 for _, s in results if s == "available")
    taken = sum(1 for _, s in results if s == "taken")
    err = sum(1 for _, s in results if s == "error")
    print("=" * 50)
    print(f"available: {avail}  |  taken: {taken}  |  error: {err}")


if __name__ == "__main__":
    main()
