"""Browser acceptance tests; run only against an isolated local test server."""
import os
from pathlib import Path
from urllib.parse import urlparse
BASE_URL=os.environ.get("FIHAY_TEST_BASE_URL","http://127.0.0.1:8765").rstrip("/")
if urlparse(BASE_URL).hostname not in {"127.0.0.1","localhost"}:
    raise RuntimeError("Browser tests may only use a disposable local app.")
PROOF_DIR=Path(os.environ.get("FIHAY_TEST_SCREENSHOTS","/tmp/fihay-browser-proof"))
PROOF_DIR.mkdir(parents=True,exist_ok=True)
from playwright.sync_api import sync_playwright
from datetime import date
from uuid import uuid4
today=date.today().isoformat()
def fill_form(page,action,fields):
    f=page.locator(f'form[action="{action}"]')
    for name,val in fields.items():
        item=f.locator(f'[name="{name}"]')
        if item.evaluate('e=>e.tagName')=="SELECT":item.select_option(val)
        else:item.fill(val)
    return f
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.environ.get("FIHAY_BROWSER_EXECUTABLE"),headless=True,args=["--no-sandbox"])
    context=browser.new_context(viewport={"width":1365,"height":900})
    page=context.new_page()
    page.goto(BASE_URL+"/register")
    fill_form(page,"/register",{"full_name":"Browser QA owner","email":f"qa-{uuid4().hex[:7]}@example.invalid","password":"synthetic-test-password","farm_name":"Synthetic demonstration farm"}).locator("button").click()
    page.wait_for_url(BASE_URL+"/")
    page.goto(BASE_URL+"/employees")
    fill_form(page,"/employees",{"employee_code":"EMP-QA","full_name":"Demo Farm Worker","job_role":"Field officer","start_date":today}).locator("button").click()
    page.wait_for_url("**/employees/*")
    employee_id=page.url.split("/")[-1]
    action=f"/employees/{employee_id}/wages"
    fill_form(page,action,{"period_start":today,"period_end":today,"payment_date":today,"amount":"2000.00","method":"Cash"}).locator("button").click()
    page.wait_for_url("**/employees/wages/*")
    assert page.get_by_text("P2,000.00",exact=True).is_visible()
    page.locator("[name=signer_name]").fill("Demo Farm Worker")
    page.locator("#signaturePad").scroll_into_view_if_needed()
    box=page.locator("#signaturePad").bounding_box()
    for i,(x,y) in enumerate([(0.10,0.55),(0.2,0.28),(0.3,0.65),(0.4,0.28),(0.48,0.59),(0.66,0.42)]):
        page.mouse.move(box["x"]+x*box["width"],box["y"]+y*box["height"],steps=3)
        if i==0:page.mouse.down()
    page.mouse.up()
    assert page.locator("#signatureData").input_value()
    page.locator('[name=acknowledge]').check()
    assert page.locator("#signatureSubmit").is_enabled()
    page.screenshot(path=str(PROOF_DIR/"sign-before.png"),full_page=True)
    page.locator("#signatureSubmit").click()
    page.get_by_text("Worker signature",exact=True).wait_for()
    assert page.locator("svg.receipt-signature polyline").count()>0
    assert not page.locator("#signatureSubmit").count()
    page.screenshot(path=str(PROOF_DIR/"receipt-desktop.png"),full_page=True)
    page.set_viewport_size({"width":390,"height":844})
    page.screenshot(path=str(PROOF_DIR/"receipt-mobile.png"),full_page=True)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
    assert page.locator(".receipt-details").evaluate("el => el.scrollWidth <= el.clientWidth + 1")
    print("PASS: browser-driven employee creation, wage payment, canvas signing, stored receipt rendering, no mobile horizontal overflow.")
    # Offline basic text entry from an opened form, then same account/farm sync.
    page.set_viewport_size({"width":1365,"height":900})
    page.goto(BASE_URL+"/crops")
    form=page.locator('form[action="/crops"]')
    form.locator('[name="crop"]').fill("Offline QA crop") if form.locator('[name="crop"]').evaluate('e=>e.tagName')!="SELECT" else form.locator('[name="crop"]').select_option(index=1)
    if form.locator('[name="variety"]').count():
        var=form.locator('[name="variety"]')
        if var.evaluate('e=>e.tagName')!="SELECT":var.fill("Offline QA crop")
    # Record a text-only plot instead, whose name is explicit and searchable.
    page.goto(BASE_URL+"/plots")
    form=fill_form(page,"/plots",{"name":"Offline QA plot","area_ha":"1"})
    page.wait_for_timeout(800)
    context.set_offline(True)
    form.locator("button").click()
    page.wait_for_timeout(500)
    queued=page.evaluate("""new Promise((resolve,reject)=>{const r=indexedDB.open('fihay-offline-v2',1);r.onsuccess=()=>{const db=r.result;const q=db.transaction('queue').objectStore('queue').getAll();q.onsuccess=()=>{db.close();resolve(q.result.length);};q.onerror=reject;};r.onerror=reject;})""")
    assert queued>=1,queued
    context.set_offline(False)
    page.get_by_text("Offline QA plot",exact=True).wait_for(timeout=12000)
    print("PASS: real offline plot entry queued and synchronised after reconnection.")
    browser.close()
