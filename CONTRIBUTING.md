# 给秋投提贡献

优先收这三类改动：

1. **校招官网目录** `data/companies.json`（补充入口，不是主岗位库）
2. **关键词表** `data/lexicon.json`
3. **解析 / 匹配 bug**

不要提交 `data/qiutou.db`、`data/uploads/`、`data/feishu-profile/`、真实简历。
岗位列表更新请改本机数据后运行 `python -m scripts.export_jobs_seed`，提交 `data/jobs-seed.json`。
不要把带简历的实例默认暴露到 0.0.0.0 / 公网。

## 官网条目格式

```json
{
  "id": "example-co",
  "name": "示例公司",
  "industry": "互联网",
  "cities": ["深圳", "广州"],
  "tags": ["数据分析", "产品"],
  "keywords": ["Python", "SQL", "数据分析"],
  "url": "https://example.com/campus",
  "note": "网申唯一入口"
}
```

`id` 用小写英文短名，全文件唯一。`tags` 是筛选芯片，`keywords` 拿来和简历重叠打分。

## 不要做的

- 不要提交 `data/qiutou.db`、`data/uploads/`、真实简历
- 不要加会默认打到外网、把简历传走的功能
- 不要写「自动投递」「群发网申」
