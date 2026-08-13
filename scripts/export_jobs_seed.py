"""把本机库里的岗位导出为 data/jobs-seed.json（不含简历、不含已投）。"""

from qiutou.jobs import export_jobs_seed
from qiutou.paths import JOBS_SEED_PATH


def main() -> None:
    n = export_jobs_seed()
    size = JOBS_SEED_PATH.stat().st_size if JOBS_SEED_PATH.exists() else 0
    print("已写入", JOBS_SEED_PATH, "共", n, "条，", size, "字节")
    print("不含简历、不含投递记录。提交这个文件后，别人克隆第一次启动会灌进自己的本机库。")


if __name__ == "__main__":
    main()
