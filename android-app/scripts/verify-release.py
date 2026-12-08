"""Verify both APKs against their signed identities and recorded source revisions."""
import argparse
from pathlib import Path

from release_tools import (API, CHANNELS, DOWNLOADS, PUBLISHED_APIS, filename, inspect_apk, read_record,
                           sha256, verify_source)


def verify(channel, signer, manifest=None, origins=(API,)):
    manifest = DOWNLOADS / (manifest or CHANNELS[channel][0])
    record = read_record(manifest)
    accepted = read_record(CHANNELS[channel][1])
    name = filename(record["version"], record["apk_sha256"])
    apk = DOWNLOADS / name
    if (record["url"] != "/downloads/" + name or record["api_origin"] not in origins
            or record["package"] != accepted["package"]
            or record["certificate_sha256"] != accepted["certificate_sha256"]
            or record["versionCode"] <= accepted["versionCode"]):
        raise ValueError(f"Invalid {channel} release record in {manifest.name}")
    if apk.stat().st_size != record["bytes"] or sha256(apk) != record["apk_sha256"]:
        raise ValueError(f"{channel} APK size or SHA-256 differs from the release record")
    count = verify_source(apk, record["source_commit"], record["version"])
    if signer:
        for key, value in inspect_apk(apk, signer, channel, expected_api=record["api_origin"]).items():
            if record[key] != value:
                raise ValueError(f"{channel} APK {key} differs from the release record")
    print(f"{manifest.name}: {record['package']} {record['version']} build {record['versionCode']} "
          f"for {record['api_origin']}, SHA-256 and {count} UI files match {record['source_commit']}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apksigner", type=Path, help="Android SDK apksigner to validate the signature and manifest")
    args = parser.parse_args()
    if read_record(DOWNLOADS / "team.json") != read_record(DOWNLOADS / "current.json"):
        raise ValueError("Compatibility manifest differs from the canonical release")
    verify("website", args.apksigner)
    # The site may promote a build bound to either published server.
    verify("team", args.apksigner, origins=PUBLISHED_APIS)
    # A wallet whose server differs from the site's build serves the APK pinned to its own host.
    for pin in sorted(DOWNLOADS.glob("wallet-*.json")):
        host = pin.stem.removeprefix("wallet-")
        verify("team", args.apksigner, pin.name, origins=("https://" + host,))
