import asyncio
import sys

sys.path.insert(0, r"D:\Github\weread-exporter")

from weread_exporter import utils, webpage

BID = "64b322d0813ab6cf6g015e11"


async def main():
    url = "https://weread.qq.com/web/bookDetail/" + BID
    html = (await utils.fetch(url)).decode()
    print("fetch_ok", len(html))
    print("state_pos", html.find("window.__INITIAL_STATE__"))
    print("soldout", '"soldout":1' in html)
    page = webpage.WeReadWebPage(
        BID, webcache_path=r"D:\Github\weread-exporter\cache_verify"
    )
    try:
        info = await page.get_book_info()
        print("title:", info["title"])
        print("author:", info["author"])
        print("chapters:", len(info["chapters"]))
        print("first_chapter:", info["chapters"][0]["title"])
    except Exception as ex:
        print("parse_error:", type(ex).__name__, ex)


asyncio.run(main())
