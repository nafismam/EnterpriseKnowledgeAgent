"""Serve the local, browser-based Polimi chatbot."""

from argparse import ArgumentParser

from webapp.server import serve


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    options = parser.parse_args()
    serve(options.port)
