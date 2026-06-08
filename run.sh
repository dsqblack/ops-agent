#!/bin/bash
cd "$(dirname "$0")"
if [ ! -d ".venv" ]; then
    echo "❌ 请先执行: python3 -m venv .venv && source .venv/bin/activate && pip install -r backend/requirements.txt"
    exit 1
fi
source .venv/bin/activate

# 向量模型离线缓存路径
export FASTEMBED_CACHE_PATH=/home/dsqzz/.cache/fastembed_hub
export HF_HUB_OFFLINE=1

echo "🚀 http://localhost:8082"
cd backend && python main.py
