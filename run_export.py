import os
import sys

sys.path.insert(0, r"D:\Github\weread-exporter")
os.environ["PATH"] += r";C:\Program Files\Google\Chrome\Application"
os.environ["PYTHONIOENCODING"] = "utf-8"

from weread_exporter.__main__ import main

sys.argv = [
    "weread-exporter",
    "-b",
    "64b322d0813ab6cf6g015e11",
    "-o",
    "txt",
    "-o",
    "pdf",
]

sys.exit(main())
