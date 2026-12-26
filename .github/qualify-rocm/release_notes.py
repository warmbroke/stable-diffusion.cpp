#!/usr/bin/env python3
"""
Write the release notes from the assets actually attached to the release, so a
missing archive gets no link and is listed under "Not in this release".

Usage:
    python3 release_notes.py --tag master-1106-abc1234 --repo warmbroke/stable-diffusion.cpp \
        --assets-file assets.txt --summary "..." --output notes.md
"""

import argparse
import re

from release_assets import asset_name


def render(tag, repo, names, summary):
    branch, _count, short = tag.split("-")
    attached = set(names)
    name = asset_name(branch, short)
    url = f"https://github.com/{repo}/releases/download/{tag}/{name}"

    body = ["<details open>", "", summary, "", "</details>", ""]
    if name in attached:
        body += [
            "**Linux x64**",
            "",
            "| Package | Runs on | Download |",
            "|---|---|---|",
            f"| CUDA 12 | Ubuntu 22.04 or newer | [download]({url}) |",
            "",
        ]
    else:
        body += [
            "**Not in this release**",
            f"- Linux CUDA 12 x64: did not build.",
        ]
    return "\n".join(body).rstrip() + "\n"


def main():
    parser = argparse.ArgumentParser(description="Render release notes")
    parser.add_argument("--tag", required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--assets-file", required=True)
    parser.add_argument("--summary", default="")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    with open(args.assets_file, encoding="utf-8") as handle:
        names = [line.strip() for line in handle if line.strip()]
    body = render(args.tag, args.repo, names, args.summary)
    with open(args.output, "w", encoding="utf-8") as handle:
        handle.write(body)
    print(body)


if __name__ == "__main__":
    main()
