import asyncio
import json
import os
import sys

sys.path.insert(0, r"D:\Github\weread-exporter")

from weread_exporter import utils
from weread_exporter.__main__ import patch_windows

patch_windows()  # 加载项目自带的 cairo/pango DLL，否则 weasyprint 无法导入

from weread_exporter.export import WeReadExporter

SAVE_DIR = r"D:\Github\weread-exporter\cache\64b322d0813ab6cf6g015e11"
OUTPUT_DIR = r"D:\Github\weread-exporter\output"


class CachedPage:
    async def get_book_info(self):
        with open(os.path.join(SAVE_DIR, "meta.json"), encoding="utf-8") as fp:
            return json.load(fp)


async def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    exporter = WeReadExporter(CachedPage(), SAVE_DIR)
    title = utils.format_filename(await exporter.get_book_title())
    print("title:", title.encode("ascii", "backslashreplace").decode())

    txt_path = os.path.join(OUTPUT_DIR, title + ".txt")
    if os.path.isfile(txt_path):
        os.remove(txt_path)
    await exporter.markdown_to_txt(txt_path)
    print("TXT_OK", os.path.getsize(txt_path), "bytes")

    pdf_path = os.path.join(OUTPUT_DIR, title + ".pdf")
    await exporter.markdown_to_pdf(pdf_path, image_format="png")
    print("PDF_OK", os.path.getsize(pdf_path), "bytes")


asyncio.run(main())
