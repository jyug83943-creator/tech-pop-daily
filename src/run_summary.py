"""Report actual platform publication IDs, separately from successful rendering."""
import os

from .common import OUT, load_history


def summarize(history, rendered_files):
    files = set(rendered_files)
    entries = [entry for entry in history.get("videos", []) if entry.get("file") in files]
    lines = ["## Actual publication results", ""]
    youtube = instagram = 0
    for entry in entries:
        title = entry.get("title", entry.get("topic", entry["file"])).replace("\n", " ").replace("|", "/")
        if entry.get("video_id"):
            youtube += 1
            lines.append(f"- YouTube published: [{title}](https://youtube.com/shorts/{entry['video_id']})")
        elif entry.get("upload_blocked"):
            lines.append(f"- Not published: {title} — quality review blocked upload ({entry.get('visual_check', 'see master report')}).")
        else:
            lines.append(f"- YouTube not published: {title} — check upload step/credentials.")
        if entry.get("ig_id"):
            instagram += 1
            lines.append(f"- Instagram published: {title} (media ID {entry['ig_id']}).")
    lines += ["", f"Actual YouTube uploads: **{youtube}**. Actual Instagram uploads: **{instagram}**."]
    if not entries:
        lines.append("No publication record matches this run's rendered files. A rendered artifact or passing test is not an upload.")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    text = summarize(load_history(), [path.name for path in OUT.glob("*.mp4")])
    print(text)
    destination = os.environ.get("GITHUB_STEP_SUMMARY")
    if destination:
        with open(destination, "a", encoding="utf-8") as stream:
            stream.write(text)
