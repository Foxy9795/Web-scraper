"""
desktop_app.py — Dual-Mode Native Desktop Client for PriceHound Gen 6.

Supports:
  - High-performance PyWebview native frameless window with Win32 taskbar icon integration
  - Lightweight Tkinter standalone GUI fallback if pywebview is unavailable
"""

import sys
import os
import subprocess
import threading
import time
import urllib.request
import json
import logging

logger = logging.getLogger("pricehound.desktop")

BACKEND_URL = "http://127.0.0.1:8010"
FRONTEND_URL = "http://127.0.0.1:3010"


def _set_win32_app_id():
    """Set Windows Taskbar Application ID so icon pins and groups properly."""
    try:
        import ctypes
        myappid = "pricehound.pricehound.gen6.desktop"
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
    except Exception:
        pass


def _wait_for_backend(timeout: int = 15) -> bool:
    """Polls backend /health until it responds or times out."""
    start = time.time()
    while time.time() - start < timeout:
        try:
            with urllib.request.urlopen(f"{BACKEND_URL}/health", timeout=1) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def run_pywebview_window(target_url: str):
    """Run native desktop window via PyWebview."""
    try:
        import webview
        _set_win32_app_id()

        window = webview.create_window(
            title="PriceHound Gen 6 — Autonomous Price Intelligence",
            url=target_url,
            width=1280,
            height=820,
            min_size=(900, 600),
            background_color="#000000",
            text_select=True,
            confirm_close=False
        )
        webview.start(debug=False)
        return True
    except ImportError:
        logger.info("pywebview not installed, falling back to Tkinter...")
        return False
    except Exception as e:
        logger.error(f"pywebview failed: {e}")
        return False


def run_tkinter_fallback():
    """Fallback Tkinter interface if PyWebview is not installed."""
    import tkinter as tk
    from tkinter import ttk, messagebox

    root = tk.Tk()
    root.title("PriceHound Gen 6 - Desktop Companion")
    root.geometry("860x580")
    root.configure(bg="#000000")

    # Header
    header = tk.Frame(root, bg="#09090b", height=60)
    header.pack(fill=tk.X, padx=10, pady=10)

    tk.Label(
        header, text="🐕 PriceHound Gen 6", font=("Helvetica", 16, "bold"), fg="#10b981", bg="#09090b"
    ).pack(side=tk.LEFT, padx=15, pady=10)

    # Quick Add
    add_frame = tk.Frame(root, bg="#12161f")
    add_frame.pack(fill=tk.X, padx=10, pady=5)

    tk.Label(add_frame, text="Product URL:", fg="#e2e8f0", bg="#12161f", font=("Helvetica", 10, "bold")).pack(side=tk.LEFT, padx=10)
    url_entry = tk.Entry(add_frame, width=50, bg="#1e293b", fg="#ffffff", insertbackground="#ffffff")
    url_entry.pack(side=tk.LEFT, padx=5, pady=8, fill=tk.X, expand=True)

    def _track():
        u = url_entry.get().strip()
        if not u:
            messagebox.showwarning("URL Required", "Please enter a product URL.")
            return

        def _do():
            try:
                headers = {"Content-Type": "application/json"}
                api_key = os.environ.get("PRICEHOUND_API_KEY", "").strip()
                if api_key:
                    headers["X-API-Key"] = api_key
                req = urllib.request.Request(
                    f"{BACKEND_URL}/api/v1/products/scrape",
                    data=json.dumps({"url": u}).encode("utf-8"),
                    headers=headers,
                )
                with urllib.request.urlopen(req, timeout=30) as resp:
                    res = json.loads(resp.read().decode())
                    root.after(0, lambda: messagebox.showinfo("Scrape Success", f"Tracked: {res.get('title')} at {res.get('currency', '')} {res.get('price')}"))
                    root.after(0, lambda: url_entry.delete(0, tk.END))
            except urllib.error.HTTPError as e:
                msg = "Authentication required (set PRICEHOUND_API_KEY)." if e.code == 401 else str(e)
                root.after(0, lambda m=msg: messagebox.showerror("Scrape Failed", m))
            except Exception as e:
                root.after(0, lambda err=str(e): messagebox.showerror("Scrape Failed", err))

        threading.Thread(target=_do, daemon=True).start()

    tk.Button(
        add_frame, text="Scrape & Track", bg="#10b981", fg="#000000", font=("Helvetica", 9, "bold"), command=_track
    ).pack(side=tk.LEFT, padx=10)

    # Table
    table_frame = tk.Frame(root, bg="#0a0c10")
    table_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

    columns = ("id", "title", "price", "mrp", "discount", "store")
    tree = ttk.Treeview(table_frame, columns=columns, show="headings", height=15)
    tree.heading("id", text="ID")
    tree.heading("title", text="Product Title")
    tree.heading("price", text="Price")
    tree.heading("mrp", text="MRP")
    tree.heading("discount", text="Discount")
    tree.heading("store", text="Store")

    tree.column("id", width=40)
    tree.column("title", width=340)
    tree.column("price", width=80)
    tree.column("mrp", width=80)
    tree.column("discount", width=90)
    tree.column("store", width=110)

    tree.pack(fill=tk.BOTH, expand=True)
    root.mainloop()


def main():
    _wait_for_backend(timeout=5)
    # Prefer PyWebview loading frontend or backend, with Tkinter fallback
    if not run_pywebview_window(FRONTEND_URL):
        run_tkinter_fallback()


if __name__ == "__main__":
    main()
