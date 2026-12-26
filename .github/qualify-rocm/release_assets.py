#!/usr/bin/env python3
"""
Which release assets make up the release, and whether they are complete.

This fork publishes a single Linux x64 CUDA 12 archive. The rules live here so
both jobs that need them agree:

  check-dir      the release job: drop the archive from the folder of built
                 artifacts if it is missing. Exits non-zero when nothing at all
                 is left to publish. Outputs missing, summary and dropped.
  check-release  the resolve-upstream job, on a release run: does the release
                 for this tag already hold the archive, checksums.txt and (with
                 --body-file) its notes? Outputs complete, gaps. The release
                 job also runs it after the upload, so it fails only for what
                 the release really lacks, and uploads checksums.txt when that
                 is the only gap.

Usage:
    python3 release_assets.py check-dir --dir artifact --branch master \
        --short abc1234
    python3 release_assets.py check-release --assets-json assets.json --branch master \
        --short abc1234 --body-file body.md --checksums-file checksums.txt
"""

import argparse
import fnmatch
import json
import os
import sys

# release_notes.py starts the notes with it; a release whose notes were never written has only the summary.
NOTES_MARKER = "<details open>"
# What the release job lists in checksums.txt.
ARCHIVE_SUFFIXES = (".zip", ".tar.xz")

# The architecture list the Linux CUDA 12 build compiles into one archive.
CUDA12_ARCHS = "61;70;75;80;86;89;90;100;120"


def asset_name(branch, short):
    return f"sd-{branch}-{short}-ubuntu-cuda12-x64.tar.xz"


def families(branch, short, rocm_versions=None):
    return {"cuda12-linux": [asset_name(branch, short)]}


def missing_by_family(names, fams):
    return {family: [pat for pat in patterns if not fnmatch.filter(names, pat)]
            for family, patterns in fams.items()}


def write_outputs(**values):
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as handle:
            for key, value in values.items():
                handle.write(f"{key}={value}\n")


def check_dir(args, fams):
    names = sorted(os.listdir(args.dir))
    missing, summary, dropped = 0, [], []
    for family, patterns in missing_by_family(names, fams).items():
        for pattern in patterns:
            print(f"::error::[{family}] Missing artifact: {pattern}")
        if not patterns:
            continue
        print(f"::warning::{family} family is incomplete ({len(patterns)} artifact(s) missing) "
              f"- not uploading any {family} artifact.")
        for pattern in fams[family]:
            for name in fnmatch.filter(names, pattern):
                os.remove(os.path.join(args.dir, name))
                print(f"removed {name}")
        missing += len(patterns)
        summary.append(f"{family}: {len(patterns)} missing, family dropped")
        dropped.append(family)

    write_outputs(missing=missing, summary=", ".join(summary), dropped=" ".join(dropped))
    left = [n for n in os.listdir(args.dir) if n.endswith(ARCHIVE_SUFFIXES)]
    if not left:
        print(f"::error::No release artifacts left in {args.dir}; refusing to publish nothing.")
        sys.exit(1)
    print(f"{len(left)} artifact(s) ready to publish" + (f"; {', '.join(summary)}" if summary else ""))


def read_assets(args):
    """The release's uploaded asset names, and {name: digest} when --assets-json gives them."""
    if args.assets_json:
        with open(args.assets_json, encoding="utf-8") as handle:
            assets = [a for a in json.load(handle)["assets"] if a.get("state") == "uploaded"]
        return [a["name"] for a in assets], {a["name"]: a.get("digest") or "" for a in assets}
    with open(args.names_file, encoding="utf-8") as handle:
        return [line.strip() for line in handle if line.strip()], None


def checksums_problems(digests, path):
    """What checksums.txt gets wrong: it lists each archive with GitHub's digest of it, and nothing else."""
    try:
        with open(path, encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    except (OSError, UnicodeDecodeError):
        return ["could not be read"]
    problems, listed = [], {}
    for line in lines:
        parts = line.split()
        if len(parts) != 2:
            if parts:
                problems.append(f"has a malformed line: {line.strip()}")
            continue
        name = parts[1].lstrip("*")
        if name in listed:
            problems.append(f"lists {name} twice")
        listed[name] = parts[0].lower()
    archives = {n: d for n, d in digests.items() if n.endswith(ARCHIVE_SUFFIXES)}
    problems += [f"does not list {n}" for n in sorted(archives) if n not in listed]
    problems += [f"lists {n}, which the release does not hold" for n in sorted(listed) if n not in archives]
    # An archive GitHub has no digest for can only be checked by name.
    problems += [f"has the wrong digest for {n}" for n, d in sorted(archives.items())
                 if n in listed and d.startswith("sha256:") and listed[n] != d[len("sha256:"):].lower()]
    return problems


def check_release(args, fams):
    names, digests = read_assets(args)
    gaps = {f: m for f, m in missing_by_family(names, fams).items() if m}
    if "checksums.txt" not in names:
        gaps["checksums"] = ["checksums.txt"]
    elif args.checksums_file:
        # Only a warning: checksums.txt is never replaced, so no rebuild could fix it.
        for problem in checksums_problems(digests, args.checksums_file):
            print(f"::warning::checksums.txt {problem}")
    if args.body_file:
        with open(args.body_file, encoding="utf-8") as handle:
            if NOTES_MARKER not in handle.read():
                gaps["notes"] = ["release notes"]
    for family, patterns in gaps.items():
        print(f"[{family}] not yet published: {', '.join(patterns)}")
    write_outputs(complete="false" if gaps else "true",
                  gaps=" ".join(gaps))
    print("The release already holds every artifact." if not gaps else "The release is incomplete.")


def main():
    parser = argparse.ArgumentParser(description="Check whether the release assets are complete")
    parser.add_argument("mode", choices=["check-dir", "check-release"])
    parser.add_argument("--branch", required=True)
    parser.add_argument("--short", required=True, help="fork commit in the asset names")
    parser.add_argument("--dir", help="check-dir: folder of built artifacts")
    parser.add_argument("--names-file", help="check-release: asset names, one per line")
    parser.add_argument("--assets-json", help="check-release, instead of --names-file: "
                        "what 'gh release view --json assets' prints, with each asset's state and digest")
    parser.add_argument("--body-file", help="check-release: the release's notes; without it they are not checked")
    parser.add_argument("--checksums-file", help="check-release, with --assets-json: the release's checksums.txt; "
                        "without it only its presence is checked")
    args = parser.parse_args()
    if args.mode == "check-release" and not (args.names_file or args.assets_json):
        parser.error("check-release needs --names-file or --assets-json")
    if args.checksums_file and not args.assets_json:
        parser.error("--checksums-file needs --assets-json for the digests")
    fams = families(args.branch, args.short)
    (check_dir if args.mode == "check-dir" else check_release)(args, fams)


if __name__ == "__main__":
    main()
