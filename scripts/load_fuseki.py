from __future__ import annotations

import time
from pathlib import Path

import httpx

from backend.app.core.config import get_settings


def main() -> None:
    settings = get_settings()
    graph_file = Path(settings.data_dir) / "graph" / "highway-knowledge.ttl"
    if not graph_file.exists():
        raise SystemExit(f"RDF 文件不存在：{graph_file}；请先运行 python data_pipeline/process_all.py")
    endpoint = f"{settings.fuseki_url}/{settings.fuseki_dataset}/data?default"
    content = graph_file.read_bytes()
    last_error: Exception | None = None
    for attempt in range(1, 31):
        try:
            response = httpx.put(endpoint, content=content, headers={"Content-Type": "text/turtle; charset=utf-8"}, timeout=120)
            response.raise_for_status()
            print(f"Fuseki 图谱加载完成：{len(content)} bytes -> {endpoint}")
            return
        except Exception as exc:  # pragma: no cover
            last_error = exc
            print(f"Fuseki 尚未就绪（{attempt}/30）：{exc}")
            time.sleep(2)
    raise SystemExit(f"Fuseki 图谱加载失败：{last_error}")


if __name__ == "__main__":
    main()
