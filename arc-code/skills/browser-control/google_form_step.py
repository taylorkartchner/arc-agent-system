"""Fill one page of a Google Form in the dedicated Edge, optionally press Next, and dump the page.

usage (via edge.py): python3 edge.py run google_form_step.py actions.json [next]
actions: [["check", label, (question title if labels repeat)], ["radio", question, label], ["text", question, answer]]
Writes the page text plus every control and its state to %TEMP%\form_page.txt. Never clicks Submit."""
import os, sys, json
from playwright.sync_api import sync_playwright
TMP = os.environ["TEMP"]   # the Windows temp folder edge.py reads results from
acts = json.load(open(sys.argv[1], encoding="utf-8"))
go_next = len(sys.argv) > 2 and sys.argv[2] == "next"
with sync_playwright() as pw:
    browser = pw.chromium.connect_over_cdp(os.environ["ARC_CDP_URL"])
    page = next(p for p in browser.contexts[0].pages if "docs.google.com/forms" in p.url)
    for a in acts:
        if a[0] == "check":   # ["check", label] or ["check", label, question title] when labels repeat
            scope = page.get_by_role("listitem").filter(has_text=a[2]) if len(a) > 2 else page
            cb = scope.get_by_role("checkbox", name=a[1], exact=True)
            if cb.get_attribute("aria-checked") != "true": cb.click()
        elif a[0] == "radio":
            item = page.get_by_role("listitem").filter(has_text=a[1])
            item.get_by_role("radio", name=a[2], exact=True).click()
        elif a[0] == "text":
            item = page.get_by_role("listitem").filter(has_text=a[1])
            box = item.locator("input[type=text], input[type=email], textarea").first
            box.fill(a[2])
        page.wait_for_timeout(300)
    if go_next:
        page.get_by_role("button", name="Next").click()
        page.wait_for_timeout(2500)
    txt = page.evaluate("() => document.body.innerText")
    ctl = page.evaluate("""() => [...document.querySelectorAll('[role=radio],[role=checkbox],[role=listbox],input[type=text],input[type=email],input[type=date],textarea')]
        .map(e => (e.getAttribute('role')||e.type) + ' | ' + (e.getAttribute('aria-label')||e.getAttribute('data-value')||'') + ' | ' + (e.value||e.getAttribute('aria-checked')||''))""")
    open(TMP + r"\form_page.txt", "w", encoding="utf-8").write(txt + "\n\n=== CONTROLS ===\n" + "\n".join(ctl))
