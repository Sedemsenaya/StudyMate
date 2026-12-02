"""
Check a CCNA lab: compare a device's running-config with what the lab asks for.

    python engine/ccna_check.py LAB.pdf running-config.txt
    python engine/ccna_check.py LAB.pdf R1.txt S1.txt          (several devices at once)
    python engine/ccna_check.py LAB.pdf R1.txt --device R1     (if the config has no hostname yet)

Get the config from the device (Packet Tracer CLI tab, or a real router) with:
    show running-config
and save the output as a .txt file.

The lab's goals come from its text: the Addressing Table (interface IPs, masks, default gateways),
hostnames, VLANs and their names, trunks, OSPF, SSH, enable secret, password encryption, banner,
no ip domain-lookup. Each failed goal shows the commands that fix it.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ccna  # noqa: E402


def lab_text(path):
    path = Path(path)
    if path.suffix.lower() != ".pdf":
        return path.read_text(encoding="utf-8", errors="replace")
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(str(path))
    try:
        return "\n".join(doc[i].get_textpage().get_text_range() for i in range(len(doc)))
    finally:
        doc.close()


def report(text, config, device=None):
    checks = ccna.check_config(text, config, device)
    host = device or next((l.split()[1] for l in config.split("\n") if l.lower().startswith("hostname ")), "?")
    return host, checks


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check a CCNA lab's running-config against the lab")
    ap.add_argument("lab", help="the lab PDF (or a .txt of its text)")
    ap.add_argument("configs", nargs="+", help="show running-config output saved as .txt (one per device)")
    ap.add_argument("--device", help="the device name to check as (when the config has no hostname)")
    args = ap.parse_args(argv)
    text = lab_text(args.lab)
    total_bad = 0
    for cfg in args.configs:
        host, checks = report(text, Path(cfg).read_text(encoding="utf-8", errors="replace"), args.device)
        bad = [c for c in checks if not c["ok"]]
        total_bad += len(bad)
        print(f"\n=== {host} ({Path(cfg).name}): {len(checks) - len(bad)} of {len(checks)} goals done ===")
        if not checks:
            print("  No goals found for this device in the lab (is its name in the Addressing Table?)")
        for c in checks:
            print(f"  {'OK ' if c['ok'] else 'NO '} {c['goal']}" + (f"   <- {c['why']}" if not c["ok"] else ""))
        for c in bad:
            if c.get("fix"):
                print(f"\n  To fix '{c['goal']}':")
                for line in c["fix"].split("\n"):
                    print(f"      {line}")
    return 1 if total_bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
