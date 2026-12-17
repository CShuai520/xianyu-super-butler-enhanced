#!/usr/bin/env bash
# 闲鱼超级管家守护脚本 - 前台循环，自动拉起服务
APP_DIR="/opt/Disk-Data/xianyu-super-butler"
PID_FILE="$APP_DIR/data/service.pid"
LOCK_FILE="$APP_DIR/data/daemon.lock"
LOG_FILE="$APP_DIR/data/service.log"

mkdir -p "$APP_DIR/data"
cd "$APP_DIR" || exit 1

# 单实例锁
exec 200>"$LOCK_FILE"
flock -n 200 || { echo "daemon already running"; exit 0; }

echo "[$(date '+%F %T')] daemon starting" >> "$LOG_FILE"

while true; do
    # 检查是否已有服务在跑
    if [ -f "$PID_FILE" ]; then
        PID=$(cat "$PID_FILE")
        if kill -0 "$PID" 2>/dev/null; then
            sleep 10
            continue
        fi
    fi

    echo "[$(date '+%F %T')] starting Start.py" >> "$LOG_FILE"
    # 用 python subprocess 启动，不依赖 nohup
    PLAYWRIGHT_BROWSERS_PATH=/opt/data/home/.cache/ms-playwright \
        python3 -c "
import subprocess, sys
p = subprocess.Popen(['.venv/bin/python', 'Start.py'], stdout=open('$LOG_FILE','a'), stderr=subprocess.STDOUT)
open('$PID_FILE','w').write(str(p.pid))
p.wait()
" &
    echo "[$(date '+%F %T')] python wrapper started" >> "$LOG_FILE"

    for i in $(seq 1 30); do
        sleep 2
        if grep -qiE ":1F90 " /proc/net/tcp 2>/dev/null; then
            echo "[$(date '+%F %T')] service is up (port 8080)" >> "$LOG_FILE"
            break
        fi
    done
done
