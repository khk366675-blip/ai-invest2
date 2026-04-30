from pathlib import Path
import frontmatter


def load_report(path: Path) -> dict:
    post = frontmatter.load(str(path))
    metadata = dict(post.metadata)
    body = post.content.strip()

    name = metadata.get("종목명") or path.stem
    ticker = str(metadata.get("종목코드", "")).strip('"') or path.stem

    full_text = f"# {name} ({ticker})\n\n"
    for k, v in metadata.items():
        full_text += f"{k}: {v}\n"
    full_text += f"\n{body}"

    return {
        "metadata": metadata,
        "body": body,
        "full_text": full_text,
        "ticker": ticker,
        "name": name,
        "path": path,
    }


def load_reports_from_dir(dir_path: Path) -> list[dict]:
    reports = []
    for md_file in sorted(dir_path.glob("*.md")):
        if md_file.name.startswith("_"):
            continue
        try:
            reports.append(load_report(md_file))
        except Exception as e:
            print(f"[loader] WARNING: {md_file.name} 파싱 실패 — {e}")
    return reports
