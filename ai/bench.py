"""Вимірювання латентності, пам'яті й процесора для варіанта розміщення.
Запуск з кореня репозиторію: python ai/bench.py edge float32
місце: edge (периферія) або server (сервер); модель: float32 або int8
Кожен запуск — один прогін: додає рядок до results/inference.csv.
"""
import csv
import json
import os
import subprocess
import sys
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
import cv2
import numpy as np
import psutil
from detect import Detector, sample

N, WARMUP = 200, 20  # вимірювань і прогрівальних запусків
EDGE_THREADS = int(os.environ.get("EDGE_THREADS", "1"))  # потоки вузла
UPLINK = 1000 * float(os.environ.get("UPLINK_KBPS", "1000"))  # C, біт/с
RTT = float(os.environ.get("RTT_MS", "20")) / 1000  # t_RTT, с
URL = "http://127.0.0.1:8765/"  # сервер на цьому ж комп'ютері
CSV_FILE = os.environ.get("CSV_FILE", "results/inference.csv")
COLS = [
    "place", "model", "threads", "n", "pre_ms", "model_ms", "post_ms",
    "net_ms", "med_ms", "p95_ms", "mem_mb", "cpu", "frame_kb",
]


def stages(det, frame):
    """Один кадр аналізу; повертає тривалості етапів [t_пд, t_м, t_пс], с."""
    t0 = time.perf_counter()
    x = det.pre(frame)
    t1 = time.perf_counter()
    out = det.infer(x)
    t2 = time.perf_counter()
    det.post(out)
    return [t1 - t0, t2 - t1, time.perf_counter() - t2]


def serve(variant):
    """Сервер: приймає кадр JPEG за HTTP, повертає тривалості етапів."""
    det = []  # сеанс створюється з першим кадром

    class Handler(BaseHTTPRequestHandler):
        def reply(self, data):
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):  # готовність сервера і номер його процесу
            self.reply(str(os.getpid()).encode())

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            if not det:
                det.append(Detector(variant))  # усі ядра сервера
            t0 = time.perf_counter()
            frame = cv2.imdecode(
                np.frombuffer(body, np.uint8), cv2.IMREAD_COLOR
            )
            t = stages(det[0], frame)
            t[0] += time.perf_counter() - t0 - sum(t)  # декодування JPEG
            self.reply(json.dumps(t).encode())

        def log_message(self, *args):  # без журналу запитів
            pass

    HTTPServer(("127.0.0.1", 8765), Handler).serve_forever()


def remote(frame):
    """Вузол -> сервер: кадр JPEG туди, результат назад; мережа за (2)."""
    t0 = time.perf_counter()
    jpg = cv2.imencode(".jpg", frame)[1].tobytes()
    enc = time.perf_counter() - t0
    with urllib.request.urlopen(URL, data=jpg) as reply:
        t = json.load(reply)
    local = time.perf_counter() - t0 - enc - sum(t)  # обмін на localhost
    net = local + 8 * len(jpg) / UPLINK + RTT  # 8*S/C + t_RTT
    return [t[0] + enc, t[1], t[2], net], len(jpg)


def start_server(variant):
    """Запускає сервер окремим процесом; повертає номер його процесу."""
    subprocess.Popen([sys.executable, __file__, "serve", variant])
    for _ in range(150):  # чекати до 30 с, поки сервер відповість
        try:
            with urllib.request.urlopen(URL) as reply:
                return int(reply.read())
        except OSError:
            time.sleep(0.2)
    raise SystemExit("Сервер не запустився")


def measure(place, variant):
    pid = start_server(variant) if place == "server" else None
    proc = psutil.Process(pid)  # процес, що виконує модель
    threads = EDGE_THREADS if place == "edge" else 0
    rss0 = peak = proc.memory_info().rss  # до створення сеансу
    det = Detector(variant, threads) if place == "edge" else None

    def run(frame):
        if place == "edge":
            return stages(det, frame) + [0.0], 0
        return remote(frame)

    try:
        black = np.zeros((480, 640, 3), np.uint8)
        for _ in range(WARMUP):  # прогрівання: відкидаємо
            run(black)
        peak = max(peak, proc.memory_info().rss)  # після заміру пам'яті
        frames = sample(50)  # кадри
        cpu0, wall0 = sum(proc.cpu_times()[:2]), time.perf_counter()
        rows, sizes = zip(*[run(frames[i % len(frames)]) for i in range(N)])
        cpu = (sum(proc.cpu_times()[:2]) - cpu0) / (time.perf_counter() - wall0)
    finally:
        if pid:
            proc.terminate()
            proc.wait(timeout=5)

    ms = 1000 * np.array(rows)  # N x 4: t_пд, t_м, t_пс, мережа
    total = ms.sum(axis=1)  # час кадру t_к
    row = [
        place,
        variant,
        threads or psutil.cpu_count(logical=False),
        N,
        *[round(float(v), 2) for v in np.median(ms, axis=0)],
        round(float(np.median(total)), 2),
        round(float(np.percentile(total, 95)), 2),
        round((peak - rss0) / 1e6, 1),
        round(cpu, 2),
        round(float(np.mean(sizes)) / 1000, 1),
    ]
    new = not os.path.exists(CSV_FILE)
    with open(CSV_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if new:
            writer.writerow(COLS)
        writer.writerow(row)
    print(dict(zip(COLS, row)))


if __name__ == "__main__":
    if sys.argv[1] == "serve":
        serve(sys.argv[2])
    else:
        measure(sys.argv[1], sys.argv[2])