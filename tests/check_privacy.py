"""Check published refs and HEAD text/gzip history without printing private values."""

import gzip
import re
import subprocess
import sys

HOME = re.compile(rb"/(?:Users|home)/[^\s\"'<>]+")
PERSONAL_PROVIDERS = {b"gmail.com", b"outlook.com", b"hotmail.com", b"icloud.com",
                      b"yahoo.com", b"proton.me", b"protonmail.com"}
PERSONAL_EMAIL = re.compile(rb"[A-Z0-9._%+-]+@(?:gmail\.com|outlook\.com|hotmail\.com|icloud\.com|yahoo\.com|proton\.me|protonmail\.com)\b", re.IGNORECASE)


def main():
    refs = subprocess.check_output(["git", "for-each-ref", "--format=%(refname)",
                                    "refs/heads", "refs/remotes", "refs/tags"]).decode().splitlines()
    revisions = ["HEAD", *refs]
    identities = set(subprocess.check_output(["git", "log", "--format=%ae%n%ce", *revisions]).splitlines())
    bad_identities = sum(value.rpartition(b"@")[2].lower() in PERSONAL_PROVIDERS for value in identities)
    objects = subprocess.check_output(["git", "rev-list", "--objects", *revisions]).splitlines()
    findings = []
    checked = 0
    for row in objects:
        sha, _, filename = row.partition(b" ")
        if not filename or subprocess.check_output(["git", "cat-file", "-t", sha]).strip() != b"blob":
            continue
        data = subprocess.check_output(["git", "cat-file", "blob", sha])
        if data.startswith(b"\x1f\x8b"):
            try:
                data = gzip.decompress(data)
            except (OSError, EOFError):
                findings.append("Invalid compressed report")
                continue
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            continue
        checked += 1
        if HOME.search(data):
            findings.append("Home-directory path in a reachable text object")
        if PERSONAL_EMAIL.search(data):
            findings.append("Personal email in a reachable text object")
    print(f"Privacy audit: {checked} text objects; {bad_identities} personal commit identities; {len(findings)} content findings")
    return int(bool(bad_identities or findings))


if __name__ == "__main__":
    sys.exit(main())
