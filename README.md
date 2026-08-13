# 秋投

本地秋招投递台：导入岗位表，对照多份简历筛值得填的网申，填完打钩记时间。

简历和投递记录只存在你这台电脑。岗位列表以仓库里的 `data/jobs-seed.json` 为公共起点，克隆后第一次启动会灌进本机库。**不要把带简历的实例映射到公网**（不要用 ngrok / 花生壳 / `--host 0.0.0.0`）。

## 最短路径

1. `python -m qiutou`，打开 http://127.0.0.1:8787（克隆后应已有岗位种子）
2. 上传一份或多份**自己的**简历，点选当前用来匹配的那份
3. 按城市、行业、届次、学历筛选；打开投递链接填网申
4. 填完勾「已投」（只写在你这台电脑，别人看不见）

「官网目录」只是几十个公开校招入口，不是主岗位数据。

## 启动

需要 Python 3.9+。

```bash
python -m pip install -r requirements.txt
python -m qiutou
```

Windows 也可双击 `start.bat`。浏览器打开 http://127.0.0.1:8787

Docker：

```bash
docker compose up --build
```

同样只应绑在本机：`http://127.0.0.1:8787`

两套数据，不要混：

| 文件 | 进 GitHub？ | 内容 |
|---|---|---|
| `data/jobs-seed.json` | 进 | 岗位种子：公司、岗位、链接、城市、学历、截止等 |
| `data/qiutou.db` | **不进** | 你的简历、已投打钩、以及运行后从种子灌出来的本机岗位副本 |
| `data/uploads/` | **不进** | 简历原件 |
| `data/feishu-profile/` | **不进** | 浏览器登录态 |

克隆后第一次启动：若本机还没有岗位，会把种子灌进自己的 `qiutou.db`。之后打钩、上传简历都只写在那台电脑的库里，互不影响。

更新岗位后重新导出种子再提交：

```bash
python -m scripts.export_jobs_seed
```

也可继续用页面导入 CSV/Excel 覆盖本机岗位（不会自动改仓库里的种子，要改种子必须再导出并提交）。

建议列名：公司名称、招聘岗位、投递链接、工作地点、行业分类、企业性质、学历要求、截止时间、届次。至少要有「公司名称」。

内置 `data/companies.json` 只是公开校招官网入口清单。

## 开发

```bash
python -m pytest
```

匹配规则在 `qiutou/match.py` 和 `data/lexicon.json`。

## 许可

MIT。不要把简历原件或 `data/qiutou.db` 提交进仓库。岗位种子可以提交。
