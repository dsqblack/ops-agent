#!/usr/bin/env python3
"""解析运维知识库 MD → MySQL"""
import sys, os, re, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from database import SessionLocal
from knowledge_repo import insert_knowledge


def parse_doc(fp: str) -> list[dict]:
    with open(fp, encoding="utf-8") as f:
        content = f.read()
    entries = []
    for part in content.split("---\ncategory:"):
        if not part.strip():
            continue
        m = re.search(r'"(.*?)"', part[:200])
        dt = m.group(1) if m else ""
        if "故障处理记录" in dt:
            entries += _incidents(part)
        elif "常见问题FAQ" in dt:
            entries += _faqs(part)
    return entries


def _incidents(text: str) -> list[dict]:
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


def _faqs(text: str) -> list[dict]:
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


def main():
    if len(sys.argv) < 2:
        print("用法: python seed_kb.py <md文件>"); sys.exit(1)
    fp = sys.argv[1]
    if not os.path.exists(fp):
        print(f"文件不存在: {fp}"); sys.exit(1)
    entries = parse_doc(fp)
    print(f"📊 解析到 {len(entries)} 条 (故障 {sum(1 for e in entries if e['doc_type']=='故障处理记录')} + FAQ {sum(1 for e in entries if e['doc_type']=='常见问题FAQ')})")
    db = SessionLocal()
    try:
        for i, e in enumerate(entries, 1):
            insert_knowledge(db=db, **e)
            if i % 30 == 0: print(f"   {i}/{len(entries)}")
        db.commit()
        print(f"✅ 完成! {len(entries)} 条 → ops_agent.ops_knowledge")
    except Exception as ex:
        db.rollback()
        print(f"❌ {ex}"); import traceback; traceback.print_exc()
    finally:
        db.close()


if __name__ == "__main__":
    main()
