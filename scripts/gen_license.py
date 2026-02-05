from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from huzhu_app.license import create_license


def parse_exp(value: str) -> int:
    # Supports YYYY-MM-DD or YYYY-MM-DD HH:MM:SS
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return int(datetime.strptime(value, fmt).timestamp())
        except ValueError:
            continue
    raise ValueError("日期格式错误，请使用 YYYY-MM-DD 或 YYYY-MM-DD HH:MM:SS")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate license key")
    parser.add_argument("--days", type=int, default=0, help="Valid days from now")
    parser.add_argument("--exp", type=str, default="", help="Expiry time, e.g. 2026-12-31 or 2026-12-31 23:59:59")
    args = parser.parse_args()

    if args.exp:
        exp_ts = parse_exp(args.exp)
    elif args.days > 0:
        exp_ts = int((datetime.now() + timedelta(days=args.days)).timestamp())
    else:
        raise SystemExit("Please provide --days or --exp")

    print(create_license(exp_ts))


if __name__ == "__main__":
    main()
