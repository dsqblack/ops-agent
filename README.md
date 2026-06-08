# 运维智能问答 Agent

单页对话 + FastAPI + LangChain + MySQL 全文检索。

## 快速部署

```bash
cd /mnt/d/ai_workspace/hermes/ops-agent

# 1. 装依赖（不下载CUDA，很快）
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt

# 2. 粘贴你的 DeepSeek Key
# 打开 backend/.env，把 DEEPSEEK_API_KEY 改成你的
# 你的 Key 在 /mnt/d/ai_workspace/hermes/agent-study/vanilla-react/.env 里

# 3. 导入知识库
python scripts/seed_kb.py "/mnt/c/Users/dsqzz/Desktop/运维知识库_向量数据库版.md"

# 4. 启动
bash run.sh
```

浏览器打开 http://localhost:8082

## 架构

用户输入 → MySQL 全文检索（匹配症状/原因/标签）→ DeepSeek API → 三段式回答（原因/排查/方案）
