"""Start the studio.

python run.py            desktop window (pywebview)
python run.py --browser  open in the default web browser instead
python run.py --server   API + UI only, no window (for development)
"""
import socket
import sys
import threading
import time
import webbrowser

import uvicorn

HOST = "127.0.0.1"


def free_port(preferred=8765):
    with socket.socket() as s:
        if s.connect_ex((HOST, preferred)) != 0:
            return preferred
    with socket.socket() as s:
        s.bind((HOST, 0))
        return s.getsockname()[1]


def main():
    port = free_port()
    url = f"http://{HOST}:{port}/"
    server = uvicorn.Server(uvicorn.Config("server.app:app", host=HOST, port=port, log_level="warning"))
    if "--server" in sys.argv:
        print(f"학습 스튜디오: {url}")
        server.run()
        return
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    if "--browser" in sys.argv:
        webbrowser.open(url)
        print(f"학습 스튜디오: {url}  (Ctrl+C로 종료)")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            return
    import webview
    webview.create_window("학습 스튜디오", url, width=1360, height=900, min_size=(900, 640))
    webview.start()


if __name__ == "__main__":
    main()
