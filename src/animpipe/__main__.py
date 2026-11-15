import argparse

from .pipeline import run


def main():
    ap = argparse.ArgumentParser(prog="python -m src.animpipe")
    ap.add_argument("concept", nargs="?", help="story concept (omit if --storyboard)")
    ap.add_argument("--storyboard", help="use an existing storyboard.json instead of calling the LLM")
    ap.add_argument("--work", help="work/cache dir (default out/anim/<slug>)")
    ap.add_argument("--dry-run", action="store_true", help="placeholder art/voice, no paid APIs")
    ap.add_argument("--sheets", action="store_true", help="also render turnaround + expression sheets")
    a = ap.parse_args()
    if not a.concept and not a.storyboard:
        ap.error("give a concept or --storyboard")
    run(a.concept, a.storyboard, a.work, a.dry_run, a.sheets)


main()
