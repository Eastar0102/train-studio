"""Start the studio.

python run.py            desktop window (pywebview)
python run.py --browser  open in the default web browser instead
python run.py --server   API + UI only, no window (for development)
"""
import os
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


def may_close(window=None):
    """Closing the window stops every job. Ask first if something is still running."""
    from server.jobs import manager
    act = manager.active()
    if not act:
        return True
    names = "\n".join("· " + j.title for j in act[:4])
    msg = (f"아직 진행 중인 작업이 있어요.\n{names}\n\n"
           "지금 닫으면 작업이 멈춰요. 학습은 다음에 ‘내 모델’에서 ‘멈춘 곳부터 이어 하기’를 누르면 "
           "마지막으로 저장한 지점부터 다시 할 수 있어요. 그래도 닫을까요?")
    if os.name == "nt":
        import ctypes
        MB_YESNO, MB_ICONWARNING, MB_DEFBUTTON2, MB_TOPMOST, IDYES = 0x4, 0x30, 0x100, 0x40000, 6
        return ctypes.windll.user32.MessageBoxW(None, msg, "학습 스튜디오",
                                                MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2 | MB_TOPMOST) == IDYES
    return bool(window and window.create_confirmation_dialog("학습 스튜디오", msg))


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
    window = webview.create_window("학습 스튜디오", url, width=1360, height=900, min_size=(900, 640))
    window.events.closing += lambda: may_close(window)   # returning False keeps the window open
    webview.start()


if __name__ == "__main__":
    main()
