"""知识库重建：解析 MD → 清空 MySQL → 重建向量库"""
import os, re, json, time
from sqlalchemy import text
from database import SessionLocal, engine
from knowledge_repo import TABLE
from logger import logger as log

# MD 文档路径（与脚本同级的 doc/ 目录）
DOC_DIR = os.path.join(os.path.dirname(__file__), "..", "backend", "doc")
DEFAULT_DOC = "运维知识库_向量数据库版.txt"


def parse_md(filepath: str) -> list[dict]:
    """解析运维知识库文档（支持 .md 或 .txt），返回条目列表"""
    with open(filepath, encoding="utf-8") as f:
        content = f.read()
    entries = []
    for part in content.split("---\ncategory:"):
        if not part.strip():
            continue
        m = re.search(r'"(.*?)"', part[:200])
        dt = m.group(1) if m else ""
        if "故障处理记录" in dt:
            entries += _parse_incidents(part)
        elif "常见问题FAQ" in dt:
            entries += _parse_faqs(part)
    return entries


def _parse_incidents(text: str) -> list[dict]:
    entries = []
    for block in re.split(r"\n### ", text):
        if not block.strip():
            continue
        tl = block.split("\n")[0].strip()
        title = re.sub(r"^\[.*?\]\s*", "", tl)
        cm = re.search(r"^\[(.*?)\]", tl)
        cat = cm.group(1) if cm else ""
        f = {k: "" for k in ["业务场景", "异常现象", "原因分析", "处理方案", "备注",
                              "模块编码", "动作编码", "主服务编码", "环节", "通道"]}
        for k in f:
            m = re.search(rf'\*\*{k}\*\*:\s*(.*?)(?=\n\*\*|\n###|\n\n---|\Z)', block, re.DOTALL)
            if m:
                f[k] = re.sub(r"\n\s*\n", "\n", m.group(1)).strip()
        tags = cat
        if f["模块编码"]: tags += f",{f['模块编码']}"
        if f["主服务编码"]: tags += f",{f['主服务编码']}"
        entries.append(dict(doc_type="故障处理记录", category=cat or "未知",
            title=title if f["业务场景"] in title else f"{f['业务场景']} — {title}",
            symptoms=f["异常现象"][:1000], causes=f["原因分析"][:1000],
            solutions=f["处理方案"][:2000], tags=tags.strip(","),
            module_code=f["模块编码"], action_code=f["动作编码"],
            service_code=f["主服务编码"],
            extra=json.dumps({"备注": f["备注"]}, ensure_ascii=False)))
    return entries


def _parse_faqs(text: str) -> list[dict]:
    entries = []
    for block in re.split(r"\n### ", text):
        if not block.strip():
            continue
        q = re.search(r"\*\*问题\*\*:\s*(.*)", block)
        a = re.search(r"\*\*回答\*\*:\s*(.*?)(?=\n---|\Z)", block, re.DOTALL)
        if not q:
            continue
        ans = re.sub(r"\nA：", "\n", a.group(1)).strip() if a else ""
        ans = re.sub(r"\n\s*\n", "\n", ans)
        cat = "个人业务类" if "个人业务" in block else ("家庭业务类" if "家庭业务" in block else "常见问题")
        entries.append(dict(doc_type="常见问题FAQ", category=cat,
            title=q.group(1).strip(), symptoms="", causes="", solutions=ans,
            tags=f"FAQ,{cat}", module_code="", action_code="", service_code="", extra="{}"))
    return entries


def rebuild(full_reset: bool = True) -> dict:
    """
    重建知识库：解析 MD → 清空 MySQL → 重建向量库
    full_reset=True: 全量重建（清表+重建向量）
    """
    t0 = time.time()

    # 1. 找文档
    doc_path = os.path.join(DOC_DIR, DEFAULT_DOC)
    if not os.path.exists(doc_path):
        # 尝试 doc 目录下任意 .md 文件
        files = [f for f in os.listdir(DOC_DIR) if f.endswith((".md", ".txt"))] if os.path.exists(DOC_DIR) else []
        if files:
            doc_path = os.path.join(DOC_DIR, sorted(files)[-1])
        else:
            return {"success": False, "error": f"doc 目录下未找到 .md 文件: {DOC_DIR}"}

    # 2. 解析
    log.info(f"[Rebuild] 解析文档: {doc_path}")
    entries = parse_md(doc_path)
    if not entries:
        return {"success": False, "error": "文档解析结果为 0 条"}
    log.info(f"[Rebuild] 解析到 {len(entries)} 条 (故障 {sum(1 for e in entries if e['doc_type']=='故障处理记录')} + FAQ {sum(1 for e in entries if e['doc_type']=='常见问题FAQ')})")

    # 3. 清空 MySQL + 重新写入
    db = SessionLocal()
    try:
        db.execute(text(f"TRUNCATE TABLE {TABLE}"))
        db.commit()

        cols = ["doc_type", "category", "title", "symptoms", "causes", "solutions",
                "tags", "module_code", "action_code", "service_code", "extra"]
        placeholders = ", ".join([f":{c}" for c in cols])
        col_names = ", ".join(cols)
        insert_sql = text(f"INSERT INTO {TABLE} ({col_names}) VALUES ({placeholders})")

        for i, e in enumerate(entries, 1):
            db.execute(insert_sql, {c: e.get(c, "") for c in cols})
            if i % 30 == 0:
                db.commit()
                log.info(f"[Rebuild] 写入 {i}/{len(entries)}")
        db.commit()
        log.info(f"[Rebuild] ✅ MySQL 写入完成: {len(entries)} 条")
    except Exception as ex:
        db.rollback()
        log.error(f"[Rebuild] ❌ MySQL 写入失败: {ex}")
        return {"success": False, "error": str(ex)}
    finally:
        db.close()

    # 4. 重建向量库
    if full_reset:
        try:
            import rag_pipeline as rp
            rp._vector_store = None
            rp.init_vector_store()
            log.info(f"[Rebuild] ✅ 向量库重建完成")
        except Exception as ex:
            log.warning(f"[Rebuild] ⚠ 向量库重建失败（降级 MySQL only）: {ex}")

    elapsed = time.time() - t0
    incident_count = sum(1 for e in entries if e["doc_type"] == "故障处理记录")
    faq_count = sum(1 for e in entries if e["doc_type"] == "常见问题FAQ")

    return {
        "success": True,
        "total": len(entries),
        "incidents": incident_count,
        "faqs": faq_count,
        "elapsed": round(elapsed, 1),
        "doc": os.path.basename(doc_path),
    }
