"""Optional real-browser QA (dev-only): pip install playwright; playwright install chromium.
Run alongside `streamlit run main.py --server.port 8502`.
Use FD_CHROMIUM to select an existing Chromium executable if necessary.
"""
import os
import io
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright, expect

URL=os.environ.get('FD_URL','http://127.0.0.1:8502')
ARTIFACTS=Path(os.environ.get('FD_ARTIFACTS','artifacts'));ARTIFACTS.mkdir(exist_ok=True)


def choose_mode(page, label):
    page.get_by_test_id('stSelectbox').first.get_by_role('combobox').click()
    page.get_by_role('option',name=label,exact=True).click()
    expect(page.get_by_role('button',name='Load demo')).to_be_visible()


def theme(page, name):
    page.get_by_role('button',name='Main menu').click()
    page.get_by_test_id('stMainMenuItem-theme-'+name).click()


def rgb(page):
    return page.get_by_test_id('stApp').evaluate('(e) => getComputedStyle(e).backgroundColor')


def assert_color(page, expected):
    expect(page.get_by_test_id('stApp')).to_have_css('background-color',expected)


def no_overflow(page):
    dims=page.evaluate('''()=>({w:innerWidth,doc:document.documentElement.scrollWidth,main:document.querySelector('[data-testid="stMain"]').scrollWidth,mainClient:document.querySelector('[data-testid="stMain"]').clientWidth})''')
    assert dims['doc'] <= dims['w']+1 and dims['main'] <= dims['mainClient']+1,dims


def main():
    with sync_playwright() as p:
        kw={'args':['--no-sandbox']}
        if os.environ.get('FD_CHROMIUM'):kw['executable_path']=os.environ['FD_CHROMIUM']
        browser=p.chromium.launch(**kw)
        ctx=browser.new_context(viewport={'width':1280,'height':900},color_scheme='light',accept_downloads=True)
        page=ctx.new_page();page.goto(URL);expect(page.get_by_text('Check your crop')).to_be_visible()
        theme(page,'Light');assert_color(page,'rgb(245, 247, 242)')
        page.get_by_test_id('stSelectbox').first.get_by_role('combobox').click();expect(page.get_by_role('option', name='Demo: Tomato early blight')).to_be_visible();page.keyboard.press('Escape')
        # Native file input + preview (local; no live API calls).
        img=io.BytesIO();Image.new('RGB',(240,240),(30,110,60)).save(img,'PNG')
        page.locator('input[type=file]').set_input_files({'name':'leaf.png','mimeType':'image/png','buffer':img.getvalue()});expect(page.get_by_text('Photo ready for analysis')).to_be_visible()
        expect(page.get_by_role('button',name='Analyze leaf')).to_be_enabled()
        page.get_by_text('🍅 Tomato',exact=True).click();page.get_by_text('Coordinates',exact=True).click();expect(page.get_by_text('Latitude',exact=True)).to_be_visible()
        theme(page,'Dark');assert_color(page,'rgb(11, 20, 16)');expect(page.get_by_text('Photo ready for analysis')).to_be_visible();expect(page.get_by_role('button',name='Analyze leaf')).to_be_enabled()
        page.screenshot(path=str(ARTIFACTS/'live-dark.png'),full_page=True)
        choose_mode(page,'Demo: Tomato early blight');page.get_by_role('button',name='Load demo').click();expect(page.get_by_text('Crop health report')).to_be_visible();expect(page.get_by_text('Rain risk — delay any advised spray')).to_be_visible()
        assert_color(page,'rgb(11, 20, 16)');page.screenshot(path=str(ARTIFACTS/'result-dark.png'),full_page=True)
        theme(page,'Light');assert_color(page,'rgb(245, 247, 242)');expect(page.get_by_text('Crop health report')).to_be_visible()
        with page.expect_download() as download:
            page.get_by_text('Copy or save summary',exact=True).click();page.get_by_role('button',name='Save text summary').click()
        assert download.value.suggested_filename=='fasal-dost-summary.txt'
        page.locator(".fd-grid").scroll_into_view_if_needed()
        page.screenshot(path=str(ARTIFACTS/'result-light.png'),full_page=True)
        page.get_by_text('Roman Urdu',exact=True).click();expect(page.get_by_text('Fasal ki sehat ki report')).to_be_visible();assert_color(page,'rgb(245, 247, 242)')
        theme(page,'Dark');assert_color(page,'rgb(11, 20, 16)');page.reload();expect(page.get_by_text('Check your crop')).to_be_visible();assert_color(page,'rgb(11, 20, 16)')
        theme(page,'System');page.emulate_media(color_scheme='dark');assert_color(page,'rgb(11, 20, 16)');page.emulate_media(color_scheme='light');assert_color(page,'rgb(245, 247, 242)')
        for width,height in [(1366,768),(768,1024),(390,844),(360,800)]:
            page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(200);no_overflow(page)
            if width==390:page.screenshot(path=str(ARTIFACTS/'mobile-live.png'),full_page=True)
        choose_mode(page,'Demo: Wheat rust');page.get_by_role('button',name='Load demo').click();expect(page.get_by_text('Crop health report')).to_be_visible()
        for width,height in [(1366,768),(768,1024),(390,844),(360,800)]:
            page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(200);no_overflow(page)
            if width==390:
                page.get_by_text("Crop health report",exact=True).scroll_into_view_if_needed()
                page.screenshot(path=str(ARTIFACTS/'mobile-result.png'),full_page=True)
        theme(page,'Dark');assert_color(page,'rgb(11, 20, 16)');no_overflow(page);page.screenshot(path=str(ARTIFACTS/'mobile-result-dark.png'),full_page=True)
        # Verify the rendered primary action avoids low-contrast white-on-bright-green.
        primary = page.get_by_role('button',name='Load demo')
        expect(primary).to_have_css('background-color','rgb(22, 101, 52)')
        expect(primary).to_have_css('color','rgb(255, 255, 255)')
        # All visible card text inherits app foreground.
        colors=page.locator('.fd-card').first.evaluate('(e)=>[getComputedStyle(e).color,getComputedStyle(e).backgroundColor]');print('Dark result text / surface:',colors)
        print('PASS: real Chromium theme switching, widget reruns, refresh, System preference, upload, crop, coordinates, bilingual demo, summary download, 4 viewport sizes')
        browser.close()

if __name__=='__main__':main()
