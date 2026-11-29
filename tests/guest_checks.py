"""Guest registration payload, consent, failure recovery and anonymous gameplay."""
import os
from pathlib import Path
from urllib.parse import parse_qs, urljoin
from playwright.sync_api import sync_playwright
from guest_helpers import complete_guest_form
URL=os.environ.get('FOODFIGHT_BASE_URL','http://127.0.0.1:8000').rstrip('/')+'/Food_Fight_Development.html'
with sync_playwright() as p:
    chromium='/usr/bin/chromium'
    browser=p.chromium.launch(executable_path=chromium if Path(chromium).exists() else None,args=['--no-sandbox'])
    for label,width,height in [('desktop',1280,800),('iPad portrait',820,1180),('iPad landscape',1180,820)]:
        ctx=browser.new_context(viewport={'width':width,'height':height},has_touch=True)
        page=ctx.new_page();errors=[];posts=[];outcome='success'
        page.on('pageerror',lambda e:errors.append(str(e)))
        def handle_registration(route):
            posts.append((route.request.method,route.request.headers,parse_qs(route.request.post_data or '')))
            if outcome=='offline':route.abort('internetdisconnected')
            else:route.fulfill(status=503 if outcome=='unavailable' else 200,body='')
        page.route(urljoin(URL,'/'),handle_registration)
        page.goto(URL)
        def tap(s):page.locator(s).tap()
        def admin():
            tap('#adminOpenButton');page.locator('#adminPasswordInput').fill('RGE123');tap('#adminLoginButton')
        tap('#guestPlayButton')
        form=page.locator('#guestForm')
        assert form.is_visible()
        assert form.get_attribute('data-netlify')=='true'
        assert form.get_attribute('name')=='guest-registration'
        assert form.evaluate("form=>[...form.elements].filter(el=>el.name).map(el=>el.name)")==['nickname']
        tap('#guestRegister')
        assert page.locator('#guestScreen').is_visible()
        tap('#guestCancel')
        assert page.locator('#endlessButton').is_disabled()
        assert not page.locator('#adminFormsLink').is_visible()
        admin()
        assert page.locator('#activePlayerStatus').inner_text()=='No active player.'
        assert page.locator('#adminFormsLink').is_visible()
        assert page.locator('#adminFormsLink').get_attribute('href')=='https://app.netlify.com/projects/ezyplay/forms'
        tap('#adminHomeButton');tap('#guestPlayButton')
        nickname=page.locator('#guestUsername');consent=page.locator('#guestConsent')
        nickname.fill('Alex_42');tap('#guestRegister')
        assert not consent.is_checked() and page.locator('#guestScreen').is_visible()
        complete_guest_form(page)
        assert 'Playing anonymously' in page.locator('#guestStatus').inner_text()
        assert not posts
        tap('#guestPlayButton');nickname.fill('bad name');consent.check();tap('#guestRegister')
        assert page.locator('#guestScreen').is_visible() and not posts
        nickname.fill('Alex_42')
        tap('#guestRegister')
        assert 'unavailable' in page.locator('#guestFormStatus').inner_text() and not posts
        form.evaluate("""form=>{
            form.removeAttribute('data-netlify');
            form.insertAdjacentHTML('afterbegin','<input type="hidden" name="form-name" value="guest-registration">');
        }""")
        for outcome in ('unavailable','offline'):
            tap('#guestRegister')
            page.wait_for_function("document.querySelector('#guestFormStatus').textContent.includes('confirm')")
            assert page.locator('#guestSkip').is_enabled()
        complete_guest_form(page)
        assert 'Playing anonymously' in page.locator('#guestStatus').inner_text()
        assert len(posts)==2
        tap('#guestPlayButton');nickname.fill('Alex_42');consent.check()
        outcome='success'
        form.evaluate("form=>{form.requestSubmit();form.dispatchEvent(new Event('submit',{cancelable:true}));}")
        page.locator('#homeScreen').wait_for()
        assert len(posts)==3
        for method,headers,fields in posts:
            assert method=='POST' and headers['content-type']=='application/x-www-form-urlencoded'
            assert fields=={'form-name':['guest-registration'],'nickname':['Alex_42']}
            assert 'cookie' not in headers
        assert page.locator('#endlessButton').is_enabled()
        assert '@Alex_42' in page.locator('#guestStatus').inner_text()
        # Exercise gameplay, then check the profile persists for this play session.
        tap('#endlessButton');page.wait_for_timeout(2100);tap('#homeButton')
        tap('#puzzleButton');page.locator('#levelCards button').first.tap();tap('#homeButton')
        admin()
        assert page.locator('#activePlayerUsername').inner_text()=='@Alex_42'
        tap('#adminHomeButton');tap('#guestPlayButton')
        assert nickname.input_value()=='Alex_42' and not consent.is_checked()
        consent.check();tap('#guestRegister')
        assert page.locator('#homeScreen').is_visible() and len(posts)==3
        tap('#guestPlayButton');nickname.fill('not_saved');tap('#guestCancel')
        admin();assert page.locator('#activePlayerUsername').inner_text()=='@Alex_42'
        assert not page.evaluate("Object.values(localStorage).some(value=>value.includes('Alex_42'))")
        tap('#adminHomeButton');tap('#endGuestSession')
        assert page.locator('#endlessButton').is_disabled()
        admin();assert page.locator('#activePlayerStatus').inner_text()=='No active player.'
        tap('#adminHomeButton');tap('#guestPlayButton');complete_guest_form(page)
        page.reload()
        assert page.locator('#endlessButton').is_disabled()
        admin();assert page.locator('#activePlayerStatus').inner_text()=='No active player.'
        tap('#adminHomeButton');tap('#guestPlayButton');complete_guest_form(page)
        admin();tap('#toggleAnonymousButton')
        assert page.locator('#activePlayerStatus').inner_text()=='No active player.'
        tap('#toggleAnonymousButton');tap('#adminHomeButton')
        assert page.locator('#endlessButton').is_disabled()
        assert not errors,errors
        print(label+': PASS — optional consent, request fields, duplicate taps, HTTP/offline failure, gameplay and admin link')
        ctx.close()
    # Guest details still work if persistence is unavailable.
    ctx=browser.new_context();page=ctx.new_page()
    page.add_init_script("Storage.prototype.setItem=function(){throw Error('blocked')};Storage.prototype.getItem=function(){throw Error('blocked')}")
    page.goto(URL);page.locator('#guestPlayButton').click();complete_guest_form(page)
    assert page.locator('#endlessButton').is_enabled()
    print('Storage blocked: PASS — guest entry does not require persistent storage')
    browser.close()
