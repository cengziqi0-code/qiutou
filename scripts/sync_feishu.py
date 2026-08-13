"""把你自己的飞书多维表格写入秋投本地库。必须自己提供 URL，仓库不内置任何岗位表地址。"""

from __future__ import annotations

import argparse
import datetime
import json
import time
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import sync_playwright

from qiutou.jobs import map_row, save_jobs
from qiutou.paths import DATA_DIR

PROFILE = DATA_DIR / "feishu-profile"


def parse_bitable_url(url: str) -> tuple[str, str, str]:
    parsed = urlparse(url.strip())
    qs = parse_qs(parsed.query)
    table_id = (qs.get("table") or [""])[0]
    view_id = (qs.get("view") or [""])[0]
    if not table_id:
        raise SystemExit("URL 需要带 table= 参数（打开多维表格后看地址栏）。")
    return url.strip(), table_id, view_id


def _cell_text(raw: Any, ui_type: str, options: Optional[Dict[str, str]]) -> str:
    if raw is None:
        return ""
    if ui_type == "Text":
        if isinstance(raw, list):
            return "".join(seg.get("text", "") for seg in raw if isinstance(seg, dict))
        return str(raw)
    if ui_type == "SingleSelect":
        if options and isinstance(raw, str):
            return options.get(raw, raw)
        return str(raw) if raw else ""
    if ui_type == "MultiSelect":
        if isinstance(raw, list):
            names = [options.get(oid, str(oid)) if options else str(oid) for oid in raw]
            return ", ".join(names)
        return str(raw)
    if ui_type == "DateTime" and isinstance(raw, (int, float)):
        try:
            return datetime.datetime.fromtimestamp(raw / 1000).strftime("%Y-%m-%d")
        except Exception:
            return str(raw)
    if ui_type == "Url" and isinstance(raw, list):
        parts = []
        for seg in raw:
            if isinstance(seg, dict):
                parts.append(seg.get("link") or seg.get("text") or "")
        return " ".join(p for p in parts if p)
    if isinstance(raw, (dict, list)):
        return json.dumps(raw, ensure_ascii=False)
    return str(raw)


def main() -> None:
    parser = argparse.ArgumentParser(description="从飞书多维表格导入岗位到本机库")
    parser.add_argument("--url", required=True, help="你自己的飞书多维表格地址（须含 table=）")
    args = parser.parse_args()
    feishu_url, table_id, view_id = parse_bitable_url(args.url)

    PROFILE.mkdir(parents=True, exist_ok=True)
    print("将弹出浏览器。若出现登录页，请在该窗口登录飞书（不是你平时的 Chrome 标签）。")
    print("打开:", feishu_url)

    with sync_playwright() as p:
        try:
            context = p.chromium.launch_persistent_context(
                user_data_dir=str(PROFILE),
                channel="msedge",
                headless=False,
                viewport={"width": 1440, "height": 900},
            )
        except Exception:
            context = p.chromium.launch_persistent_context(
                user_data_dir=str(PROFILE),
                headless=False,
                viewport={"width": 1440, "height": 900},
            )
        page = context.pages[0] if context.pages else context.new_page()
        page.goto(feishu_url, wait_until="domcontentloaded", timeout=90000)

        deadline = time.time() + 180
        count = 0
        while time.time() < deadline:
            if "accounts.feishu.cn" in page.url:
                print("等待飞书登录...")
                time.sleep(3)
                continue
            try:
                count = page.evaluate(
                    """(tid) => {
                        if (!window.bitableStore || !window.bitableStore.base) return 0;
                        const t = window.bitableStore.base.getTableById(tid);
                        return t ? t.getRecordIds().length : 0;
                    }""",
                    table_id,
                )
            except Exception:
                count = 0
            print("已加载记录:", count)
            if count >= 100:
                time.sleep(4)
                count2 = page.evaluate(
                    """(tid) => {
                        const t = window.bitableStore.base.getTableById(tid);
                        return t ? t.getRecordIds().length : 0;
                    }""",
                    table_id,
                )
                if count2 >= count:
                    count = count2
                    break
            time.sleep(3)

        if count < 1:
            context.close()
            raise SystemExit("没有读到记录。请确认弹出的窗口已登录，且能看到表格。")

        fields_raw = page.evaluate(
            """([tableId, viewId]) => {
                const state = window.store.getState().bitable;
                const fieldsState = state.Fields[tableId];
                if (!fieldsState) return null;
                return fieldsState.fieldList.map(fid => {
                    const f = fieldsState.fieldMap[fid];
                    if (!f) return {id: fid, name: fid, uiType: 'Unknown', options: null};
                    const options = (f.property && f.property.options)
                        ? Object.fromEntries(f.property.options.map(o => [o.id, o.name]))
                        : null;
                    return {id: f.id, name: f.name, uiType: f.fieldUIType, options};
                });
            }""",
            [table_id, view_id],
        )
        if not fields_raw:
            context.close()
            raise SystemExit("读不到字段定义。")

        record_ids = page.evaluate(
            """([tableId, viewId]) => {
                const table = window.bitableStore.base.getTableById(tableId);
                if (!table) return [];
                try {
                    const sorted = table.getSortedRecordsByView(viewId);
                    if (sorted && sorted.length) return sorted;
                } catch (e) {}
                return table.getRecordIds();
            }""",
            [table_id, view_id],
        )
        field_ids = [f["id"] for f in fields_raw]
        print("字段", len(fields_raw), "记录", len(record_ids))

        raw_rows: List[Dict[str, str]] = []
        batch = 300
        for start in range(0, len(record_ids), batch):
            ids = record_ids[start : start + batch]
            batch_raw = page.evaluate(
                """([tableId, recordIds, fieldIds]) => {
                    const out = [];
                    for (const recId of recordIds) {
                        const row = {};
                        for (const fid of fieldIds) {
                            try { row[fid] = window.bitableStore.getCellValue(tableId, recId, fid); }
                            catch (e) { row[fid] = null; }
                        }
                        out.push(row);
                    }
                    return out;
                }""",
                [table_id, ids, field_ids],
            )
            for cells in batch_raw:
                named = {}
                for f in fields_raw:
                    named[f["name"]] = _cell_text(cells.get(f["id"]), f["uiType"], f.get("options"))
                raw_rows.append(named)
            print("读取进度", min(start + batch, len(record_ids)), "/", len(record_ids))

        context.close()

    jobs = []
    for raw in raw_rows:
        item = map_row(raw)
        if item:
            jobs.append(item)
    n = save_jobs(jobs)
    print("已写入本地库", n, "条。刷新 http://127.0.0.1:8787 即可。")


if __name__ == "__main__":
    main()
