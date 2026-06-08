"""日志配置"""
import logging
import os
from datetime import datetime

log_dir = os.path.join(os.path.dirname(__file__), "..", "logs")
os.makedirs(log_dir, exist_ok=True)

log_file = os.path.join(log_dir, f"ops_agent_{datetime.now().strftime('%Y%m%d')}.log")

formatter = logging.Formatter(
    fmt="%(asctime)s | %(levelname)-5s | %(message)s",
    datefmt="%H:%M:%S",
)

# 文件日志（全部级别）
fh = logging.FileHandler(log_file, encoding="utf-8")
fh.setLevel(logging.DEBUG)
fh.setFormatter(formatter)

# 控制台日志（只 INFO 以上，不走 print）
ch = logging.StreamHandler()
ch.setLevel(logging.INFO)
ch.setFormatter(formatter)

logger = logging.getLogger("ops_agent")
logger.setLevel(logging.DEBUG)
logger.addHandler(fh)
logger.addHandler(ch)
logger.propagate = False  # 避免重复
