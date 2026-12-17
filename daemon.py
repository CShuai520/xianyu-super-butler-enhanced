#!/usr/bin/env python3
"""闲鱼超级管家守护进程 - 服务挂了自动拉起"""
import os
import sys
import time
import fcntl
import subprocess
import signal

APP_DIR = "/opt/Disk-Data/xianyu-super-butler"
PID_FILE = os.path.join(APP_DIR, "data", "service.pid")
LOCK_FILE = os.path.join(APP_DIR, "data", "daemon.lock")
LOG_FILE = os.path.join(APP_DIR, "data", "daemon.log")
START_PY = os.path.join(APP_DIR, "Start.py")
VENV_PYTHON = os.path.join(APP_DIR, ".venv", "bin", "python")
BROWSERS_PATH = "/opt/data/home/.cache/ms-playwright"

def log(msg):
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    with open(LOG_FILE, "a") as f:
        f.write(line + "\n")

def is_port_up():
    try:
        with open("/proc/net/tcp") as f:
            for line in f:
                if "00000000:1F90" in line.upper() or ":1F90 " in line:
                    # 1F90 = 8080 hex, 0A = LISTEN
                    parts = line.split()
                    if parts[3] == "0A":
                        return True
        return False
    except:
        return False

def main():
    os.makedirs(os.path.join(APP_DIR, "data"), exist_ok=True)
    os.chdir(APP_DIR)

    # 单实例锁
    lock_fd = open(LOCK_FILE, "w")
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log("daemon already running, exit")
        sys.exit(0)

    log("daemon starting")

    child_proc = None

    def cleanup(signum, frame):
        log("daemon shutting down")
        if child_proc and child_proc.poll() is None:
            child_proc.terminate()
            try:
                child_proc.wait(timeout=5)
            except:
                child_proc.kill()
        sys.exit(0)

    signal.signal(signal.SIGTERM, cleanup)
    signal.signal(signal.SIGINT, cleanup)

    while True:
        # 检查子进程是否还在
        if child_proc is None or child_proc.poll() is not None:
            if child_proc is not None:
                log(f"service exited with code {child_proc.returncode}, restarting...")
            else:
                log("starting service...")

            # 启动 Start.py
            env = os.environ.copy()
            env["PLAYWRIGHT_BROWSERS_PATH"] = BROWSERS_PATH
            log_fd = open(LOG_FILE, "a")
            child_proc = subprocess.Popen(
                [VENV_PYTHON, START_PY],
                stdout=log_fd,
                stderr=subprocess.STDOUT,
                env=env,
                cwd=APP_DIR,
            )
            # 写 PID 文件
            with open(PID_FILE, "w") as f:
                f.write(str(child_proc.pid))
            log(f"started with PID {child_proc.pid}")

        # 等待端口起来
        for _ in range(30):
            time.sleep(2)
            if is_port_up():
                log("service is up (port 8080)")
                break

        # 每 10 秒检查一次
        time.sleep(10)

if __name__ == "__main__":
    main()
