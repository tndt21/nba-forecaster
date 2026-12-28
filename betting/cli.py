"""betting all | download | build | update | train | record"""

import argparse


def main() -> None:
    parser = argparse.ArgumentParser(prog="betting", description="NBA win-probability forecaster")
    parser.add_argument(
        "step",
        nargs="?",
        default="all",
        choices=["all", "download", "build", "update", "train", "record"],
        help="all (the default) is download, build, train. update is download, build. "
        "record saves forecasts for the next games and grades the finished ones",
    )
    parser.add_argument(
        "--refresh-all", action="store_true", help="download finished seasons again too"
    )
    args = parser.parse_args()

    if args.step in ("all", "update", "download"):
        from betting import ingest, injuries, kalshi

        ingest.main(refresh_all=args.refresh_all)
        injuries.main()
        kalshi.main()
    if args.step in ("all", "update", "build"):
        from betting import warehouse

        warehouse.build()
    if args.step in ("all", "train"):
        from betting import train

        train.main()
    if args.step == "record":
        from betting import forecasts

        forecasts.main()


if __name__ == "__main__":
    main()
