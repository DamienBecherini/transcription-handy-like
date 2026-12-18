"""Starts the server: python -m transcription [--model cohere-transcribe-2] [--device gpu] [--port 8000]

The options are the environment variables of server.py, for a program or a shortcut that starts the server by itself.
"""
import argparse
import os
import sys

import uvicorn

from . import models


def main():
    p = argparse.ArgumentParser(prog="python -m transcription")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    settings = [p.add_argument("--model", choices=list(models.SPEECH)), p.add_argument("--quantization"),
                p.add_argument("--device", help="cpu, gpu, or a part of the name of a device"), p.add_argument("--threads"),
                p.add_argument("--language")]
    a = p.parse_args()
    for s in settings:
        if value := getattr(a, s.dest):
            os.environ[f"TRANSCRIPTION_{s.dest.upper()}"] = value
    uvicorn.run("transcription.server:app", host=a.host, port=a.port)      # server.py reads the variables when imported
    return 0


if __name__ == "__main__":
    sys.exit(main())
