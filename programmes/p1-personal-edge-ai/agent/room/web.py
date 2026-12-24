"""One step in the browser on Cauta's own desktop, which stays open between the steps. The job comes as JSON on standard input."""

import json
import subprocess
import sys
import time
import urllib.request

from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.chrome.service import Service

FIND = """
const seen = [], out = [];
for (const one of document.querySelectorAll('a[href],button,input:not([type=hidden]),textarea,select,[role=button],[role=link],[role=tab],[role=menuitem],[role=checkbox],[contenteditable=true]')) {
  const box = one.getBoundingClientRect(), style = getComputedStyle(one);
  if (box.width < 3 || box.height < 3 || style.visibility === 'hidden' || style.display === 'none') continue;
  if (box.bottom < -200 || box.top > innerHeight * 3) continue;
  const words = (one.getAttribute('aria-label') || one.innerText || one.placeholder || one.value || one.title || one.name || '').trim().replace(/\\s+/g, ' ').slice(0, 80);
  if (!words && one.tagName === 'A') continue;
  seen.push(one); out.push(`${seen.length} ${one.tagName.toLowerCase()}${one.type ? ' ' + one.type : ''}: ${words}`);
  if (seen.length >= 90) break;
}
window.__cauta = seen;
return [document.title, location.href, out.join('\\n'), document.body.innerText.replace(/\\n{3,}/g, '\\n\\n')];
"""


# "Verify you are human": Cauta is not, so it never touches such a page.
ASKS_FOR_A_HUMAN = """
const words = (document.title + ' ' + (document.body?.innerText ?? '').slice(0, 1500)).toLowerCase();
return document.body?.innerText.length < 1500 && /verify you are human|just a moment|are you a robot|not a robot|security verification|unusual traffic/.test(words)
  || !!document.querySelector('iframe[src*="challenges.cloudflare.com"], iframe[src*="recaptcha/api2/bframe"], iframe[src*="hcaptcha.com/captcha"]') && document.body.innerText.length < 1500;
"""


def is_open() -> bool:
    try:
        return bool(urllib.request.build_opener(urllib.request.ProxyHandler({})).open("http://127.0.0.1:9222/json/version", timeout=1).read())
    except OSError:
        return False


def browser() -> webdriver.Chrome:
    if not is_open():
        subprocess.Popen(["chromium", "--remote-debugging-port=9222", "--user-data-dir=/home/cauta/.config/cauta-browser", "--proxy-server=http://127.0.0.1:3128", "--no-first-run", "--no-default-browser-check", "--password-store=basic", "--start-maximized", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        for _ in range(60):
            if is_open():
                break
            time.sleep(0.25)
    options = webdriver.ChromeOptions()
    options.debugger_address = "127.0.0.1:9222"
    one = webdriver.Chrome(options=options, service=Service("/usr/bin/chromedriver"))
    one.set_page_load_timeout(45)
    return one


def main() -> None:
    job, one = json.load(sys.stdin), browser()
    what = job.get("action") or "read"
    one.switch_to.window(one.window_handles[-1])
    if what == "open":
        address = job["address"]
        one.get(address if "://" in address else f"https://{address}")
    elif what == "search":
        one.get("https://duckduckgo.com/?q=" + urllib.request.quote(job["words"]))
    elif what in ("click", "type"):
        if one.execute_script(ASKS_FOR_A_HUMAN):
            raise SystemExit("This page asks for a human, so it is not for you. Use another source")
        found = one.execute_script("return (window.__cauta || [])[arguments[0] - 1]", int(job["number"]))
        if found is None:
            raise SystemExit("That number is not on the page now. Read the page again")
        one.execute_script("arguments[0].scrollIntoView({block: 'center'})", found)
        if what == "click":
            try:
                found.click()
            except WebDriverException:
                one.execute_script("arguments[0].click()", found)
        else:
            found.clear()
            found.send_keys(job.get("words", "") + ("\n" if job.get("enter") else ""))
    elif what == "back":
        one.back()
    elif what == "scroll":
        one.execute_script("scrollBy(0, innerHeight * 0.9 * arguments[0])", -1 if job.get("words") == "up" else 1)
    time.sleep(0.3 if what in ("read", "scroll") else 1.2)
    one.switch_to.window(one.window_handles[-1])
    if one.execute_script(ASKS_FOR_A_HUMAN):
        print(json.dumps({"text": f"{one.current_url}\nThis page asks for a human, so it is not for you. Use another source, or say that you could not read it."}))
        return
    title, address, things, words = one.execute_script(FIND)
    start = 7000 * max(0, int(job.get("part") or 1) - 1)
    more = f"\n(part {start // 7000 + 1} of {len(words) // 7000 + 1})" if len(words) > 7000 else ""
    print(json.dumps({"text": f"{title}\n{address}\n\nTHINGS YOU CAN USE:\n{things}\n\nTEXT:\n{words[start : start + 7000]}{more}"}))


main()
