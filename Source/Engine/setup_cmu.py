"""Optional CMU recordings for the desktop motion launcher. No model data is sent."""
import argparse
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPRedirectHandler


ROOT = Path(__file__).resolve().parents[1]
BASE = ("https://raw.githubusercontent.com/una-dinosauria/cmu-mocap/"
        "09a07f54f3bbb58797325f009282d0b2048a2871/data")
CATALOG_SHA256 = "1b87550b45265ca1ad83a16e7b6f89209980b9f99697ac497d00d1cbb7d3b53a"
MAX_FILE = 18_000_000


def catalog():
    entries = json.loads((ROOT / "Engine/cmu_clips.json").read_text(encoding="utf-8"))
    # Pin the titles, names and hashes even on checkouts with CRLF conversion.
    encoded = json.dumps(entries, sort_keys=True, separators=(",", ":")).encode()
    if hashlib.sha256(encoded).hexdigest() != CATALOG_SHA256:
        raise ValueError("Restore Engine/cmu_clips.json from the original release.")
    return entries


def target():
    motion = ROOT / "Motion"
    folder = motion / "CMU"
    for path in (motion, folder):
        if (path.is_symlink() or path.is_junction()
                or (path.exists() and not path.is_dir())):
            raise ValueError(f"Expected a local directory at {path}.")
    return folder


def valid(path, expected):
    if path.is_symlink() or path.is_junction():
        raise ValueError(f"Refusing a linked file at {path}.")
    if not path.is_file() or path.stat().st_size > MAX_FILE:
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == expected


def ready():
    """Safe to call during offline playback. Never create files or use the network."""
    try:
        folder = target()
        return folder.is_dir() and all(
            valid(folder / (label + ".bvh"), item["sha256"])
            for label, item in catalog().items()
        )
    except (OSError, ValueError):
        return False


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise HTTPError(req.full_url, code, "Unexpected mirror redirect", headers, fp)


def fetch(label, path, expected):
    subject = int(label.split("_")[0])
    url = f"{BASE}/{subject:03d}/{label}.bvh"
    with build_opener(NoRedirects()).open(url, timeout=90) as response, path.open("xb") as out:
        if response.status != 200 or response.geturl() != url:
            raise ValueError(f"Unexpected response for {label}.")
        total = 0
        while chunk := response.read(256 * 1024):
            total += len(chunk)
            if total > MAX_FILE:
                raise ValueError(f"Download too large for {label}.")
            out.write(chunk)
    if not valid(path, expected):
        raise ValueError(f"SHA-256 mismatch for {label}.")


def install():
    entries = catalog()
    folder = target()
    pending = [label for label, item in entries.items()
               if not valid(folder / (label + ".bvh"), item["sha256"])]
    if not pending:
        return
    folder.parent.mkdir(exist_ok=True)
    # Stage the whole selection beside the bank. Network failure leaves the
    # existing files alone and never exposes a partially downloaded clip.
    with TemporaryDirectory(prefix="CMU-", dir=folder.parent) as temp:
        for i, label in enumerate(pending, 1):
            print(f"[{i}/{len(pending)}] {label}  {entries[label]['title']}", flush=True)
            fetch(label, Path(temp) / (label + ".bvh"), entries[label]["sha256"])
        target().mkdir(exist_ok=True)
        for label in pending:
            name = label + ".bvh"
            os.replace(Path(temp) / name, folder / name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choices = parser.add_mutually_exclusive_group()
    choices.add_argument("--check", action="store_true", help="verify files locally without downloading")
    choices.add_argument("--install", action="store_true", help="download missing or damaged recordings")
    args = parser.parse_args()
    print("CMU Graphics Lab Motion Capture Database | https://mocap.cs.cmu.edu/")
    print("Bruce Hahne's 2010 BVH conversion, via una-dinosauria/cmu-mocap on GitHub.")
    try:
        if not args.check:
            if not args.install:
                print("Adds 20 recordings to Motion/CMU (up to 72 MB).")
                print("Setup replaces damaged copies of the listed recordings.")
                if input("Download and verify the optional recordings? [y/N] ").strip().lower() not in ("y", "yes"):
                    return 0
            install()
        if ready():
            print("Verified 20 recordings. Use Motion Library with --bank cmu or play all 157 motions.")
            return 0
        print("The optional CMU bank is missing or incomplete. Run Setup CMU to install it.")
    except (OSError, ValueError, EOFError, HTTPException) as exc:
        print(f"Could not finish setup. {exc}", file=sys.stderr)
    print("The 137 Studio motions remain available offline.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
