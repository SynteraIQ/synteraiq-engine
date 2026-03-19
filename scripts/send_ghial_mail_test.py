#!/usr/bin/env python3
"""
Send a test email via GMR GHIAL Mail API (multipart form).

Uses curl when available (same as CLI; returns reliably). Falls back to httpx.

Usage:
  python3 scripts/send_ghial_mail_test.py
  python3 scripts/send_ghial_mail_test.py --no-curl   # force httpx only
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys

DEFAULT_URL = "https://ghialpaxloads.ghialapps.in/MailApi/mail/sendMail"
DEFAULT_TO = "roja.rani@gmrgroup.in"


def log(msg: str) -> None:
    print(msg, flush=True)


def send_via_curl(
    url: str,
    to_list: list[str],
    subject: str,
    message: str,
    cc: list[str],
    bcc: list[str],
    timeout_sec: int,
) -> tuple[int, str]:
    cmd: list[str] = [
        "curl",
        "-sS",
        "-m",
        str(timeout_sec),
        "-w",
        "\n%{http_code}",
        "--location",
        url,
    ]
    for addr in to_list:
        cmd.extend(["--form", f"to={addr}"])
    for c in cc:
        cmd.extend(["--form", f"cc={c.strip()}"])
    for b in bcc:
        cmd.extend(["--form", f"bcc={b.strip()}"])
    cmd.extend(["--form", f"subject={subject}", "--form", f"message={message}"])

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_sec + 10,
        )
    except subprocess.TimeoutExpired:
        return 0, "error: curl subprocess timed out"

    raw = (proc.stdout or "").rstrip()
    err = (proc.stderr or "").strip()
    if proc.returncode != 0:
        return -1, err or raw or f"curl exit {proc.returncode}"
    if "\n" in raw:
        body, _, code_s = raw.rpartition("\n")
        try:
            http = int(code_s.strip())
        except ValueError:
            http = 0
        return http, body.strip()
    return 0, raw


def send_via_httpx(
    url: str,
    to_list: list[str],
    subject: str,
    message: str,
    cc: list[str],
    bcc: list[str],
    timeout_sec: int,
) -> tuple[int, str]:
    import httpx

    files: list[tuple[str, tuple[None, str]]] = []
    for addr in to_list:
        files.append(("to", (None, addr)))
    for c in cc:
        files.append(("cc", (None, c.strip())))
    for b in bcc:
        files.append(("bcc", (None, b.strip())))
    files.append(("subject", (None, subject)))
    files.append(("message", (None, message)))

    timeout = httpx.Timeout(timeout_sec, connect=min(15, timeout_sec))
    with httpx.Client(timeout=timeout, http2=False) as client:
        r = client.post(url, files=files)
    body = (r.text or "").strip()
    return r.status_code, body


def main() -> int:
    parser = argparse.ArgumentParser(description="GHIAL Mail API test client")
    parser.add_argument("--to", default=os.getenv("MAIL_TEST_TO", DEFAULT_TO))
    parser.add_argument("--cc", action="append", default=[])
    parser.add_argument("--bcc", action="append", default=[])
    parser.add_argument("--subject", default="SynteraIQ — Mail API test")
    parser.add_argument("--message", default="Test from send_ghial_mail_test.py.")
    parser.add_argument("--url", default=os.getenv("MAIL_API_URL", DEFAULT_URL).strip())
    parser.add_argument("--timeout", type=int, default=45, help="Max seconds for request")
    parser.add_argument(
        "--no-curl",
        action="store_true",
        help="Use httpx only (curl is default when installed)",
    )
    args = parser.parse_args()

    to_list = [a.strip() for a in args.to.split(",") if a.strip()]
    if not to_list:
        log("No valid --to addresses.")
        return 1

    log(f"POST {args.url}")
    log(f"  to={to_list}")
    log("Sending…")

    use_curl = not args.no_curl and shutil.which("curl")

    try:
        if use_curl:
            http_code, body = send_via_curl(
                args.url, to_list, args.subject, args.message, args.cc, args.bcc, args.timeout
            )
            if http_code < 0:
                log(f"curl failed: {body}")
                return 1
            log(f"HTTP {http_code}")
            if body:
                log(body[:2000])
            return 0 if http_code in (200, 201, 202) else 1

        try:
            import httpx
        except ImportError:
            print("httpx not installed and curl not found.", file=sys.stderr, flush=True)
            return 1

        status, body = send_via_httpx(
            args.url, to_list, args.subject, args.message, args.cc, args.bcc, args.timeout
        )
        log(f"Status: {status}")
        if body:
            log(body[:2000])
        return 0 if status in (200, 201, 202) else 1

    except Exception as e:
        log(f"Error: {e}")
        return 1
    finally:
        log("Exiting.")


if __name__ == "__main__":
    raise SystemExit(main())
