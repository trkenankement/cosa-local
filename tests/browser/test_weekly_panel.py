"""Optional real Chromium UI test against an in-memory HA WebSocket fixture.
Run separately: python tests/browser/test_weekly_panel.py
No network and no actual Home Assistant installation are required.
"""

import os
from pathlib import Path
import re
import unittest
import pytest

pytest.importorskip('playwright', reason='needs playwright and Chromium (CI "browser" job)')
from playwright.sync_api import sync_playwright, expect  # noqa: E402

FRONTEND = Path(__file__).resolve().parents[2] / 'custom_components/cosa_local/frontend'
ORIGIN = 'http://panel.test/'  # answered by serve(), no network; the modules import each other by relative address
FIXTURE = """
window.requests=[]; window.rows=Array.from({length:7},(_,d)=>'3'.repeat(24)+'2'.repeat(12)+'4'.repeat(32)+'2'.repeat(20)+'3'.repeat(8));
window.rev='a'.repeat(64); window.editable=true; window.mode='manual'; window.returnMode='manual'; window.interrupt=false;window.option='home';window.profiles={home:22,sleep:19,away:17,custom:23};window.duration=15;window.detection=true;window.online=true;window.pending=false;window.controlFail=false;
window.oldBackend=false;
// Like the real backend: depends on the program only, not on mode, profile or temperatures.
window.programRevision=(week=rows)=>{let h=7;for(const c of week.join(''))h=(h*31+Number(c))>>>0;return h.toString(16).padStart(64,'0');};
window.targetProfile=()=>rows.some(row=>row.includes('5'))?option:null;
window.fakeHass={language:'tr',config:{time_zone:'Europe/Istanbul'},user:{id:'fixture-user',is_admin:true},callWS:async(msg)=>{
  requests.push(structuredClone(msg));
  if(msg.type==='cosa_local/entries')return structuredClone(window.listed??[{entry_id:'fixture-entry',simulation:true}]);
  if(msg.type==='cosa_local/program/get'){
    const status={initialized:true,connected:online,live_ready:online,pending_write:pending};
    if(!online)return {available:false,simulation:true,editable:false,status};
    const normal=!pending&&['manual','schedule'].includes(mode);
    return {available:true,simulation:true,editable:window.editable&&['manual','schedule'].includes(mode)&&!pending,reason:pending?'pending':window.editable&&['manual','schedule'].includes(mode)?null:'manual_required',lock_reason:pending?'pending':['manual','schedule'].includes(mode)?null:mode==='ventilation'?'ventilation':'mode',revision:rev,...(oldBackend?{}:{program_revision:programRevision()}),rows:[...rows],profiles:{...profiles},mode:window.mode,status,control:{target_profile:targetProfile(),temperature:23.8,humidity:54.4,rssi:-63,powerSource:'battery',target:profiles[option],option,heating:false,child_lock:false,detection,window_detected:false,duration,ventilation:mode==='ventilation',rollback_at:mode==='ventilation'?'2026-01-01T12:15:00Z':null,capabilities:{normal,manual_target:normal,ventilation_on:normal&&detection,ventilation_off:!pending&&mode==='ventilation'}}};}
  if(msg.type==='cosa_local/statistics')return window.stats?structuredClone(window.stats):{available:false,simulation:true};
  if(msg.type==='cosa_local/program/draft'){
    if(![rev,...(oldBackend?[]:[programRevision()])].includes(msg.revision))throw {code:'stale',message:'state changed'};
    const requested=[...msg.rows.join('')].filter((c,i)=>c!==rows.join('')[i]).length;
    // One command for the whole program: all of it or nothing.
    if(window.interrupt){pending=true;return {result:'interrupted',confirmed:0,requested,pending:true,conflict:false};}
    rows=[...msg.rows];
    rev=rev[0]==='a'?'b'.repeat(64):'a'.repeat(64);return {result:'confirmed',confirmed:requested,requested,pending:false,conflict:false};
  }
  if(msg.type==='cosa_local/control'){
    if(msg.revision!==rev||controlFail)throw {code:controlFail?'cosa_unavailable':'stale',message:'refused'};
    if(msg.operation==='schedule')mode='schedule';else if(msg.operation==='manual'){mode='manual';option=msg.profile;}
    else if(msg.operation==='temperature')profiles[msg.profile]=msg.value;
    else if(msg.operation==='manual_target'){if(!['manual','schedule'].includes(mode))throw Error('protected');if(targetProfile())profiles[targetProfile()]=msg.value;else{profiles.custom=msg.value;mode='manual';option='custom';}}
    else if(msg.operation==='window_duration')duration=msg.minutes;
    else if(msg.operation==='window_detection')detection=msg.enabled;
    else if(msg.operation==='ventilation_on'){returnMode=mode;mode='ventilation';}else if(msg.operation==='ventilation_off')mode=returnMode;else throw Error('bad operation');
    rev='b'.repeat(64);return {result:'confirmed'};
  }
  throw Error('unexpected request');
}};
"""


def serve(page, body):
    """Answer every request of the page: the panel's modules from the repository, anything else with ``body``."""

    def answer(route):
        name = route.request.url.removeprefix(ORIGIN)
        if name.endswith('.js'):
            route.fulfill(
                content_type='text/javascript; charset=utf-8', body=(FRONTEND / name).read_text(encoding='utf-8')
            )
        else:
            route.fulfill(content_type='text/html; charset=utf-8', body=body)

    page.route('**/*', answer)


class BrowserTests(unittest.TestCase):
    program_default = True

    @classmethod
    def setUpClass(cls):
        cls.p = sync_playwright().start()
        cls.addClassCleanup(cls.p.stop)
        # Playwright's own Chromium (`playwright install chromium`, as in CI) by
        # default: a system `chromium` on PATH (GitHub runners have one) may not
        # match this Playwright version. COSA_TEST_CHROMIUM picks another binary.
        executable = os.environ.get('COSA_TEST_CHROMIUM') or None
        cls.browser = cls.p.chromium.launch(executable_path=executable, headless=True, args=['--no-sandbox'])
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.page = self.browser.new_page(viewport={'width': 1280, 'height': 900})
        self.addCleanup(self.page.close)
        self.page.set_default_timeout(3000)
        self.errors = []
        self.network = []
        self.page.on('pageerror', lambda error: self.errors.append(str(error)))
        self.page.on(
            'request', lambda request: None if request.url.startswith(ORIGIN) else self.network.append(request.url)
        )
        serve(
            self.page,
            '<html><body style="margin:0;font-family:Arial,sans-serif"><cosa-local-panel></cosa-local-panel></body></html>',
        )
        self.page.goto(ORIGIN)
        self.page.evaluate(FIXTURE)
        self.page.add_script_tag(type='module', url=ORIGIN + 'panel.js')
        self.page.evaluate(
            """async()=>{await customElements.whenDefined('cosa-local-panel');document.querySelector('cosa-local-panel').hass=window.fakeHass;}"""
        )
        expect(
            self.page.get_by_text('Simülasyon — gerçek cihaz bağlı değil', exact=True)
        ).to_be_visible()  # version comes from the view
        if self.program_default:
            self.page.get_by_role('tab', name='Program', exact=True).click()

    def tearDown(self):
        self.assertEqual(self.errors, [])
        self.assertEqual(self.network, [])

    def open_templates(self):  # folded while the program is editable
        summary = self.page.locator('summary', has_text='Hazır programlar')
        if summary.count() and not summary.evaluate('(el)=>el.parentElement.open'):
            summary.click()

    def open_editor(self):
        details = self.page.locator('details').filter(has=self.page.get_by_text('+ Aralık ekle', exact=True))
        if not details.evaluate('(el)=>el.open'):
            details.locator('summary').click()
        return details

    def pick_range(self):
        editor = self.open_editor()
        for day, name in enumerate(
            ['Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma', 'Cumartesi', 'Pazar']
        ):  # today is chosen beforehand
            button = editor.get_by_role('button', name=name, exact=True)
            if (button.get_attribute('aria-pressed') == 'true') != (day in (0, 6)):
                button.click()
        self.page.get_by_label('Başlangıç', exact=True).select_option('92')
        self.page.get_by_label('Bitiş', exact=True).select_option('96')
        editor.get_by_role('button', name='Özel', exact=True).click()
        self.page.get_by_role('button', name='Programa ekle', exact=True).click()

    def answer(self, yes=True):  # the question before saving
        dialog = self.page.get_by_role('dialog')
        expect(dialog).to_be_visible()
        dialog.get_by_role('button', name='Kaydet' if yes else 'Vazgeç', exact=True).click()

    def test_mobile_partial_room_data_has_no_heat_controls(self):
        self.page.set_viewport_size({'width': 375, 'height': 812})
        self.page.evaluate("""() => {
            const original = fakeHass.callWS;
            fakeHass.callWS = msg => msg.type === 'cosa_local/program/get'
                ? Promise.resolve({available:false, simulation:true, room:{temperature:21.5},
                    status:{connected:true, live_ready:false}}) : original(msg);
        }""")
        self.page.get_by_role('tab', name='Genel', exact=True).click()
        self.page.get_by_role('button', name='Cihazdan oku', exact=True).click()
        expect(self.page.get_by_text('21,5 °C', exact=True)).to_be_visible()
        expect(self.page.get_by_text('Termostat bağlandı, bilgileri bekleniyor', exact=True)).to_be_visible()
        expect(self.page.get_by_role('radio')).to_have_count(0)
        expect(self.page.get_by_role('slider')).to_have_count(0)
        self.assertTrue(
            self.page.evaluate(
                """() => {const main=document.querySelector('cosa-local-panel').shadowRoot.querySelector('main');
            return main.scrollWidth<=main.clientWidth;}"""
            )
        )

    def test_flow_card_is_read_only(self):
        self.page.evaluate("""() => {
            const original=fakeHass.callWS;
            fakeHass.callWS=async msg=>{const result=await original(msg);
                if(msg.type==='cosa_local/program/get')result.flow={flow:46.5,curve:44,room_correction:2.5,trim:0,outdoor:3,condensing:true};
                return result;};
        }""")
        self.page.get_by_role('tab', name='Cihaz', exact=True).click()
        self.page.get_by_role('button', name='Cihazdan oku', exact=True).click()
        card = self.page.locator('.flowAdvice')
        expect(card.get_by_role('heading', name='Petek suyu sıcaklığı', exact=True)).to_be_visible()
        expect(card.get_by_text('46,5 °C', exact=True)).to_be_visible()
        expect(card.get_by_role('button')).to_have_count(0)

    def test_initial_weekly_grid(self):
        expect(self.page.get_by_role('heading', name='Haftalık program')).to_be_visible()
        expect(self.page.locator('cosa-local-panel .bar')).to_have_count(7)
        expect(
            self.page.get_by_text(
                'Saatleri seçmek için çizelgede sürükleyin. Tek bir günü listeden de düzenleyebilirsiniz.', exact=True
            )
        ).to_be_visible()
        self.assertEqual(
            self.page.locator('.bar').evaluate_all(
                '(bars)=>bars.map(b=>[...b.children].reduce((n,c)=>n+Number(c.dataset.slots),0))'
            ),
            [96] * 7,
        )
        self.assertEqual(
            self.page.locator('.axis span').all_text_contents(), ['00', '04', '08', '12', '16', '20', '24']
        )
        self.assertEqual(
            self.page.evaluate('requests.map(r=>r.type)'),
            ['cosa_local/entries', 'cosa_local/program/get', 'cosa_local/templates/list'],
        )

    def test_mouse_grid_selection_continues_with_keyboard(self):
        self.page.locator('[data-cell="200"]').click()
        expect(self.page.locator('[data-cell="200"]')).to_be_focused()
        self.page.keyboard.press('ArrowRight')
        expect(self.page.locator('[data-cell="201"]')).to_be_focused()
        self.page.keyboard.press('Space')
        expect(self.page.locator('[data-cell="201"]')).to_have_attribute('aria-pressed', 'true')
        self.assertFalse(self.page.evaluate('requests.some(r=>r.type.endsWith("/draft"))'))

    def test_apply_and_readback(self):
        self.pick_range()
        self.assertEqual(self.page.evaluate('rows[6].slice(92)'), '3333')
        self.page.get_by_role('button', name='Kaydet', exact=True).click()
        self.answer()
        expect(self.page.get_by_role('status')).to_have_text('Program kaydedildi.')
        expect(self.page.get_by_role('alert')).to_have_text('')
        self.assertEqual(self.page.evaluate('rows[6].slice(92)'), '5555')
        self.assertEqual(
            self.page.evaluate('requests.slice(-2).map(r=>r.type)'),
            ['cosa_local/program/draft', 'cosa_local/program/get'],
        )

    def test_cancel_sends_nothing(self):
        self.pick_range()
        self.page.get_by_role('button', name='Kaydet', exact=True).click()
        self.answer(False)
        expect(self.page.get_by_role('dialog')).to_have_count(0)
        self.assertFalse(self.page.evaluate('requests.some(r=>r.type.endsWith("/draft"))'))

    def test_invalid_and_noop_disabled(self):
        expect(self.page.locator('.saveBar')).to_have_count(0)  # nothing to save
        self.open_editor()
        self.page.get_by_label('Başlangıç', exact=True).select_option('92')
        self.page.get_by_label('Bitiş', exact=True).select_option('91')
        self.page.get_by_role('button', name='Programa ekle', exact=True).click()
        expect(self.page.get_by_role('alert')).to_contain_text('Bitiş')
        expect(self.page.get_by_role('status')).to_have_text('')
        expect(self.page.locator('.saveBar')).to_have_count(0)

    def test_non_admin_clears_program(self):
        self.page.evaluate(
            'document.querySelector("cosa-local-panel").hass={...fakeHass,user:{id:"other",is_admin:false}}'
        )
        expect(self.page.get_by_text('Bu panel yalnızca HA yöneticileri için kullanılabilir.')).to_be_visible()
        expect(self.page.locator('cosa-local-panel .bar')).to_have_count(0)
        self.assertEqual(self.page.evaluate('requests.length'), 3)

    def test_partial_result_and_refresh(self):
        self.page.evaluate('window.interrupt=true')
        self.pick_range()
        self.page.get_by_role('button', name='Kaydet', exact=True).click()
        self.answer()
        expect(self.page.get_by_role('alert')).to_contain_text(
            'Program değişikliği gönderildi ama termostat onaylamadı.'
        )
        self.assertEqual(self.page.evaluate('requests.filter(r=>r.type.endsWith("/draft")).length'), 1)
        expect(self.page.get_by_role('button', name='Kaydet', exact=True)).to_be_disabled()
        expect(self.page.locator('#draft-discard')).to_be_enabled()  # the draft is kept until the program is confirmed

    def test_schedule_edit_does_not_switch_mode(self):
        self.page.evaluate('window.mode="schedule"')
        self.page.get_by_role('button', name='Cihazdan oku').click()
        self.pick_range()
        expect(self.page.get_by_role('button', name='Kaydet', exact=True)).to_be_enabled()
        self.page.get_by_role('button', name='Kaydet', exact=True).click()
        self.answer()
        expect(self.page.get_by_role('status')).to_have_text('Program kaydedildi.')
        self.assertEqual(self.page.evaluate('mode'), 'schedule')
        self.assertFalse(self.page.evaluate('requests.some(r=>r.type==="cosa_local/control")'))

    def test_ventilation_program_read_only(self):
        self.page.evaluate('window.mode="ventilation"')
        self.page.get_by_role('button', name='Cihazdan oku').click()
        expect(self.page.get_by_text('Havalandırma sürerken program düzenlenemez.')).to_be_visible()
        expect(self.page.locator('.saveBar')).to_have_count(0)
        expect(self.page.locator('.cell:enabled,.blockRow:enabled')).to_have_count(0)

    def test_template_cards_and_preview_only(self):
        self.open_templates()
        cards = self.page.locator('[data-template]')
        expect(cards).to_have_count(4)
        expect(self.page.locator('.miniBar')).to_have_count(8)
        expect(self.page.get_by_text('08.00–17.30 dışarıda · Akşam evde', exact=True)).to_be_visible()
        self.page.get_by_role('button', name='Uygula: Mesai düzeni', exact=True).click()
        expect(self.page.get_by_role('button', name='Kaydet', exact=True)).to_be_enabled()
        self.assertFalse(self.page.evaluate('requests.some(r=>r.type.endsWith("/draft"))'))
        self.page.evaluate('online=false')
        self.page.get_by_role('button', name='Cihazdan oku').click()
        expect(cards).to_have_count(4)
        expect(self.page.get_by_role('button', name='Uygula: Mesai düzeni', exact=True)).to_be_disabled()
        expect(self.page.get_by_text('Hazır programlar', exact=True)).to_be_visible()
        self.assertFalse(self.page.evaluate('requests.some(r=>r.type.endsWith("/draft"))'))

    def test_templates_visible_in_read_only_mode(self):
        self.page.evaluate('window.mode="ventilation"')
        self.page.get_by_role('button', name='Cihazdan oku').click()
        expect(self.page.get_by_role('button', name='Uygula: Evden çalışma', exact=True)).to_be_disabled()
        expect(self.page.locator('.miniBar')).to_have_count(8)

    def test_grid_day_buttons_have_full_names(self):
        for short, full in [('Pzt', 'Pazartesi'), ('Çar', 'Çarşamba'), ('Paz', 'Pazar')]:
            button = self.page.locator('.draftGrid').get_by_role('button', name=full, exact=True)
            expect(button).to_have_text(short)
            expect(button).to_have_attribute('title', full)

    def test_mobile_width(self):
        self.page.set_viewport_size({'width': 390, 'height': 844})
        self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth<=innerWidth'))
        self.open_editor()
        expect(self.page.get_by_label('Başlangıç', exact=True)).to_be_visible()
        expect(self.page.locator('.touchHint')).to_be_visible()


class DashboardTests(unittest.TestCase):
    program_default = False
    setUpClass = classmethod(BrowserTests.setUpClass.__func__)
    setUp = BrowserTests.setUp
    tearDown = BrowserTests.tearDown

    def tab(self, label):
        self.page.get_by_role('tab', name=label, exact=True).click()

    def press(self, label):
        self.page.get_by_role('button', name=label, exact=True).click()

    def mode(self, label):
        return self.page.get_by_role('radio', name=re.compile('^' + label + ' '))

    def test_draft_survives_connection_change(self):
        self.tab('Program')
        self.page.locator('[data-cell="192"]').click()
        self.page.locator('[data-paint="custom"]').click()
        self.page.evaluate("""()=>{const ui=document.querySelector('cosa-local-panel');
            ui.hass={...fakeHass,connection:{}};}""")
        expect(self.page.locator('#draft-save')).to_be_enabled()
        self.assertTrue(self.page.evaluate("document.querySelector('cosa-local-panel').draft.isDirty()"))

    def test_new_connection_does_not_wait_for_old_poll(self):
        result = self.page.evaluate("""async()=>{
          const ui=document.querySelector('cosa-local-panel'),original=fakeHass.callWS;
          let release;
          fakeHass.callWS=()=>new Promise(r=>release=r);
          const old=ui.poll();
          ui.hass={...fakeHass,connection:{},callWS:original};
          while(ui.busy)await new Promise(r=>setTimeout(r,10));
          const start=requests.length;
          await ui.poll();
          release(null);await old;
          return [requests.length-start,ui.view.available];
        }""")
        self.assertEqual(result, [1, True])

    def test_late_boiler_response_ignored(self):
        result = self.page.evaluate("""async()=>{
          const ui=document.querySelector('cosa-local-panel'),original=fakeHass.callWS;
          let release;
          fakeHass.callService=()=>new Promise(r=>release=r);
          Object.assign(ui.view,{mode_entity:'select.first',flow:{flow:45,boiler_mode:'follow'}});
          ui.go('device');ui.shadowRoot.querySelector('#boiler-fixed').click();
          ui.hass={...fakeHass,connection:{},callWS:async msg=>msg.type==='cosa_local/entries'?
            [{entry_id:'second',simulation:true}]:{...await original(msg),mode_entity:'select.second',flow:{flow:45,boiler_mode:'follow'}}};
          while(ui.busy)await new Promise(r=>setTimeout(r,10));
          ui.hass.callWS=()=>new Promise(()=>{});
          release();await new Promise(r=>setTimeout(r,50));
          return [ui.entry,ui.view.flow.boiler_mode];
        }""")
        self.assertEqual(result, ['second', 'follow'])

    def test_offline_device_action(self):
        self.tab('Cihaz')
        self.page.evaluate("""async()=>{
          const ui=document.querySelector('cosa-local-panel'),orig=fakeHass.callWS;
          fakeHass.callWS=async msg=>({...await orig(msg),last_action:{
              at:1796601600,profile:'sleep',previous:'home',scheduled:true}});
          online=false;await ui.poll();
        }""")
        expect(self.page.get_by_text('Son otomatik müdahale')).to_be_visible()

    def test_device_action(self):
        self.page.evaluate("""()=>{const ui=document.querySelector('cosa-local-panel');
            ui.view.last_action={previous:'away',profile:'sleep',scheduled:true,at:1796601600};}""")
        self.tab('Cihaz')
        expect(self.page.get_by_text('Son otomatik müdahale')).to_be_visible()
        expect(self.page.get_by_text('Cihaz doğruladı')).to_be_visible()

    def test_main_order_and_room(self):
        expect(self.page.get_by_role('heading', level=1)).to_have_text(
            'Simülasyon'
        )  # the device; the tabs are named Cosa Local
        expect(self.page.get_by_role('region', name='Oda ve hedef', exact=True)).to_be_visible()
        expect(self.page.locator('.roomNow b')).to_have_text('23,8 °C')
        expect(self.page.locator('.target')).to_have_text('22,0°')
        expect(self.page.get_by_role('slider', name='Hedef sıcaklık', exact=True)).to_have_attribute(
            'aria-valuenow', '22'
        )
        expect(self.page.locator('.profileButtons button')).to_have_count(4)
        self.assertEqual(self.page.get_by_role('tab').all_text_contents(), ['Genel', 'Program', 'İstatistik', 'Cihaz'])
        self.assertEqual(
            self.page.locator('.modeCard [role=radio] b').all_text_contents(),
            ['Haftalık program', 'Evde', 'Uyku', 'Dışarıda', 'Özel'],
        )

    def test_schedule_then_manual(self):
        self.mode('Haftalık program').click()
        expect(self.mode('Haftalık program')).to_have_attribute('aria-checked', 'true')
        self.page.get_by_role('radio', name='Uyku 19,0 °C', exact=True).click()
        expect(self.mode('Uyku')).to_have_attribute('aria-checked', 'true')
        expect(self.mode('Haftalık program')).to_have_attribute('aria-checked', 'false')
        self.assertEqual(self.page.evaluate('option'), 'sleep')

    def test_ventilation_cycle(self):
        self.press('Havalandırma: 15 dk aç')
        expect(self.page.get_by_role('button', name='Havalandırma: Kapat')).to_be_visible()
        expect(self.mode('Haftalık program')).to_be_disabled()
        self.press('Havalandırma: Kapat')
        expect(self.page.get_by_role('button', name='Havalandırma: 15 dk aç')).to_be_visible()
        self.assertEqual(self.page.evaluate('duration'), 15)

    def test_weekly_schedule_ventilation_cycle(self):
        self.mode('Haftalık program').click()
        original = self.page.evaluate('({ rows: [...rows], profiles: {...profiles} })')
        self.press('Havalandırma: 15 dk aç')
        expect(self.page.get_by_role('button', name='Havalandırma: Kapat')).to_be_enabled()
        self.press('Havalandırma: Kapat')
        expect(self.mode('Haftalık program')).to_have_attribute('aria-checked', 'true')
        self.assertEqual(self.page.evaluate('({ rows: [...rows], profiles: {...profiles} })'), original)
        self.assertEqual(
            self.page.evaluate("requests.filter(x=>x.type==='cosa_local/control').map(x=>x.operation)"),
            ['schedule', 'ventilation_on', 'ventilation_off'],
        )

    def test_temperature_and_duration(self):
        self.mode('Haftalık program').click()
        expect(
            self.page.get_by_text('Sıcaklığı değiştirirseniz haftalık program durur ve Özel profil kullanılır.')
        ).to_be_visible()
        self.page.get_by_role('button', name=re.compile(r'^Hedefi artır, şu an 22,0 °C$')).click()
        expect(self.page.locator('.target')).to_have_text('22,1°')
        expect(self.page.locator('.dialSteps .sending')).to_have_text('Gönderiliyor…')
        self.page.wait_for_function('requests.some(r=>r.operation==="manual_target")')
        expect(self.page.locator('.dialSteps .sending')).to_have_text('')
        self.assertEqual(self.page.evaluate('profiles.home'), 22)
        self.assertEqual(self.page.evaluate('option'), 'custom')
        self.assertEqual(self.page.evaluate('mode'), 'manual')
        self.tab('Cihaz')
        self.page.get_by_label('Havalandırma süresi', exact=True).select_option('45')
        expect(self.page.get_by_label('Havalandırma süresi', exact=True)).to_have_value('45')

    def test_stepper_presses_send_one_write(self):
        # Local value at once, one debounced write; tabs stay usable meanwhile.
        inc = self.page.locator('#target-inc')
        inc.click()
        inc.click()
        inc.click()
        expect(self.page.locator('.target')).to_have_text('22,3°')
        self.assertEqual(self.page.evaluate('requests.filter(r=>r.operation==="manual_target").length'), 0)
        expect(self.page.get_by_role('tab', name='Program', exact=True)).to_be_enabled()
        self.page.wait_for_function('requests.some(r=>r.operation==="manual_target")')
        self.page.wait_for_timeout(1200)
        writes = self.page.evaluate('requests.filter(r=>r.operation==="manual_target").map(r=>r.value)')
        self.assertEqual(writes, [22.3])

    def test_arrow_keys_on_stepper_never_write(self):
        self.page.locator('#target-inc').focus()
        for key in ('ArrowUp', 'ArrowRight', 'ArrowDown', 'ArrowLeft'):
            self.page.keyboard.press(key)
        self.page.wait_for_timeout(1200)
        self.assertFalse(self.page.evaluate('requests.some(r=>r.type==="cosa_local/control")'))

    def test_custom_used_in_week_changes_the_running_profile(self):
        self.page.evaluate('rows[0]="5"+rows[0].slice(1);option="custom"')
        self.press('Cihazdan oku')
        expect(self.page.get_by_text('Özel sıcaklığını kalıcı olarak değiştirir.', exact=False)).to_be_visible()
        self.page.locator('#target-inc').click()
        self.page.wait_for_function('profiles.custom===23.1')
        self.assertEqual(self.page.evaluate('requests.filter(r=>r.operation==="manual_target").length'), 1)

    def test_read_only_child_and_battery(self):
        self.tab('Cihaz')
        status = self.page.locator('.deviceInformation')
        expect(status.get_by_role('heading', name='Durum', exact=True)).to_be_visible()
        value = status.locator('.deviceRow', has_text='Çocuk kilidi').locator('.deviceValue')
        expect(value).to_have_text('Kilitli değil')
        expect(status.get_by_text('Termostatta P04 menüsünden değişir', exact=True)).to_be_visible()
        expect(value.locator('button,select,[role=switch]')).to_have_count(0)
        self.assertEqual(self.page.get_by_role('button', name='Çocuk kilidi').count(), 0)
        expect(status.locator('.deviceRow', has_text='Güç kaynağı').locator('.deviceValue')).to_have_text(
            'Pille çalışıyor'
        )
        expect(status.locator('.deviceRow', has_text='Bağlantı').locator('.deviceValue')).to_have_text('Bağlı')

    def test_copy_day(self):
        self.page.evaluate('rows[0]="5"+rows[0].slice(1)')
        self.tab('Program')
        self.press('Cihazdan oku')
        self.page.locator('#grid-day-0').click()  # the shown day is the one that is copied
        self.page.get_by_text('Başka günlere kopyala', exact=True).click()
        self.page.locator('#copy-day-1').click()  # no day is chosen beforehand
        self.press('Kopyala')
        self.assertFalse(self.page.evaluate('rows[0]===rows[1]'))
        self.press('Kaydet')
        BrowserTests.answer(self)
        expect(self.page.get_by_role('status')).to_have_text('Program kaydedildi.')
        self.assertTrue(self.page.evaluate('rows[0]===rows[1]'))

    def test_pending_disables(self):
        self.page.evaluate('pending=true')
        self.press('Cihazdan oku')
        expect(self.mode('Haftalık program')).to_be_disabled()
        expect(self.page.get_by_role('button', name='Havalandırma: 15 dk aç')).to_be_disabled()
        self.tab('Cihaz')
        self.page.get_by_text('Teknik ayrıntılar', exact=True).click()
        expect(self.page.get_by_text('Onay bekliyor', exact=True)).to_be_visible()

    def test_offline_has_no_stale_temperature(self):
        self.page.evaluate('online=false')
        self.press('Cihazdan oku')
        expect(self.page.locator('main').get_by_text('Termostata ulaşılamıyor', exact=True)).to_be_visible()
        expect(self.page.locator('.roomNow')).to_have_count(0)
        self.tab('Cihaz')
        expect(self.page.locator('.localStatus')).to_have_text('Simülasyon')
        expect(self.page.locator('#no-device')).to_be_visible()
        expect(self.page.locator('.deviceInformation')).to_have_count(0)

    def test_control_error_no_retry(self):
        self.page.evaluate('controlFail=true')
        self.mode('Haftalık program').click()
        expect(self.page.get_by_role('alert')).to_have_text(
            'Haftalık programa dönüş gönderilemedi. Termostatın bağlı olduğunu kontrol edip tekrar deneyin.'
        )
        expect(self.page.get_by_role('status')).to_have_text('')
        self.assertEqual(self.page.evaluate('requests.filter(x=>x.type==="cosa_local/control").length'), 1)
        expect(self.page.locator('.roomNow b')).to_have_text('23,8 °C')

    def test_mobile_and_dark_theme(self):
        self.page.set_viewport_size({'width': 390, 'height': 844})
        self.page.evaluate(
            'document.documentElement.style.cssText="--primary-background-color:#121212;--secondary-background-color:#292929;--card-background-color:#1c1c1e;--primary-text-color:#f2f2f7;--secondary-text-color:#b0b0b0;--divider-color:#404044;--primary-color:#6ab7ed"'
        )
        self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth<=innerWidth'))
        self.assertEqual(
            self.page.locator('.hero').evaluate('(el)=>getComputedStyle(el).backgroundColor'), 'rgb(28, 28, 30)'
        )
        self.tab('Cihaz')
        self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth<=innerWidth'))
        self.tab('Program')
        self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth<=innerWidth'))

    def test_live_poll_and_recovery(self):
        self.page.evaluate('online=false')
        self.page.evaluate('document.querySelector("cosa-local-panel").poll()')
        expect(self.page.locator('.roomNow')).to_have_count(0)
        self.page.evaluate('online=true')
        self.page.evaluate('document.querySelector("cosa-local-panel").poll()')
        expect(self.page.locator('.roomNow b')).to_have_text('23,8 °C')
        expect(self.page.get_by_role('status')).to_have_text('')

    def test_one_failed_poll_keeps_the_screen_and_three_clear_it(self):
        self.page.evaluate("""()=>{const hass=document.querySelector("cosa-local-panel").hass,orig=hass.callWS.bind(hass);
          window.failing=0;hass.callWS=async m=>{if(window.failing&&m.type==="cosa_local/program/get")throw Error("link");return orig(m);};}""")
        self.page.evaluate('failing=1')
        self.page.evaluate('document.querySelector("cosa-local-panel").poll()')
        expect(self.page.locator('.roomNow b')).to_have_text('23,8 °C')
        self.page.evaluate('failing=1')
        self.page.evaluate('document.querySelector("cosa-local-panel").poll()')
        self.page.evaluate('document.querySelector("cosa-local-panel").poll()')
        self.page.evaluate('document.querySelector("cosa-local-panel").poll()')
        expect(self.page.locator('.roomNow')).to_have_count(0)

    def test_statistics_failure_offers_retry_and_loading_is_announced(self):
        self.page.evaluate('stats={available:false}')
        self.tab('İstatistik')
        retry = self.page.get_by_role('button', name='Yeniden dene', exact=True)
        expect(retry).to_be_visible()
        before = self.page.evaluate('requests.filter(r=>r.type.endsWith("/statistics")).length')
        retry.click()
        expect(retry).to_be_visible()
        self.assertGreater(self.page.evaluate('requests.filter(r=>r.type.endsWith("/statistics")).length'), before)

    def test_program_poll_preserves_draft(self):
        self.tab('Program')
        BrowserTests.open_templates(self)
        self.press('Uygula: Mesai düzeni')
        before = self.page.evaluate('requests.length')
        self.page.evaluate('document.querySelector("cosa-local-panel").poll()')
        self.assertGreater(self.page.evaluate('requests.length'), before)
        expect(self.page.get_by_role('button', name='Kaydet', exact=True)).to_be_enabled()
        self.assertFalse(self.page.evaluate('requests.some(r=>r.type.endsWith("/draft"))'))

    def test_keyboard_tabs(self):
        self.page.get_by_role('tab', name='Genel', exact=True).focus()
        self.page.keyboard.press('ArrowRight')
        expect(self.page.get_by_role('tab', name='Program', exact=True)).to_have_attribute('aria-selected', 'true')
        self.page.keyboard.press('End')
        expect(self.page.get_by_role('tab', name='Cihaz', exact=True)).to_have_attribute('aria-selected', 'true')

    def test_click_schedule_cell_selects_without_write(self):
        self.tab('Program')
        self.page.locator('[data-cell="192"]').click()
        expect(self.page.locator('[data-cell="192"]')).to_have_attribute('aria-pressed', 'true')
        self.page.locator('[data-paint="custom"]').click()
        expect(self.page.locator('[data-cell="192"]')).to_have_attribute('aria-pressed', 'false')
        expect(self.page.get_by_role('button', name='Kaydet', exact=True)).to_be_enabled()
        self.assertFalse(self.page.evaluate('requests.some(r=>r.type.endsWith("/draft"))'))

    def test_pending_target_protects_entry_switch(self):
        self.page.evaluate("""() => {
            const panel=document.querySelector('cosa-local-panel');
            panel.entries.push({entry_id:'second',title:'Second',simulation:true});
            window.listed=panel.entries;
            panel.render();
        }""")
        self.page.locator('#target-inc').click()
        select = self.page.locator('.entrySelector select')
        expect(select).to_be_disabled()
        expect(select).to_be_enabled()
        select.select_option('second')
        self.page.locator('#target-inc').click()
        expect(select).to_be_enabled()
        self.assertEqual(
            self.page.evaluate("requests.filter(r=>r.operation==='manual_target').map(r=>r.entry_id)"),
            ['fixture-entry', 'second'],
        )

    def test_old_statistics_error_cannot_replace_new_period(self):
        self.page.evaluate("""() => {
          const original=fakeHass.callWS;
          fakeHass.callWS=async msg=>{
            if(msg.type!=='cosa_local/statistics')return original(msg);
            if(msg.days===1)return {available:true,heat:3600,series:[]};
            return new Promise((resolve,reject)=>{window.failOld=()=>reject(Error('offline'));});
          };
        }""")
        self.tab('İstatistik')
        self.page.locator('#stats-1').click()
        value = self.page.locator('.statHero .statVal')
        expect(value).to_have_text('1 sa 0 dk', timeout=2000)
        self.page.evaluate('failOld()')
        expect(value).to_have_text('1 sa 0 dk')

    def test_switch_while_stats_request_pending_and_selector_focused(self):
        self.page.evaluate("""() => {
          const panel=document.querySelector('cosa-local-panel');
          clearInterval(panel.pollTimer);
          panel.entries.push({entry_id:'B',simulation:true,title:'Second'});
          window.listed=panel.entries;
          const original=fakeHass.callWS;
          fakeHass.callWS=async msg=>{
            if(msg.type!=='cosa_local/statistics')return original(msg);
            if(msg.entry_id==='B')return {available:true,heat:7200,series:[]};
            return new Promise(resolve=>{window.finishOld=()=>resolve({available:true,heat:60,series:[]});});
          };
          panel.render();
        }""")
        self.tab('İstatistik')
        selector = self.page.locator('.entrySelector select')
        selector.focus()
        selector.select_option('B')
        value = self.page.locator('.statHero .statVal')
        expect(value).to_have_text('2 sa 0 dk', timeout=2000)
        self.page.evaluate('finishOld()')
        expect(value).to_have_text('2 sa 0 dk')

    def test_month_range_csv_and_cancel_clear(self):
        self.page.evaluate("""window.stats={available:true,heat:60,ratio:1,coverage:1,starts:1,
            comparison:{heat:120,coverage:1,same_part:null},series:[{label:'2026-11-01',seconds:60,valid:60,room:20.3712345,target:21}]}""")
        self.tab('İstatistik')
        self.page.locator('#stats-month').click()
        expect(self.page.locator('#stats-month')).to_have_attribute('aria-pressed', 'true')
        self.page.wait_for_function("document.querySelector('cosa-local-panel').stats.current")
        expect(self.page.locator('#stats-comparison')).to_have_count(
            0
        )  # a running month beside a whole one would mislead
        self.page.get_by_text('Tarih seç', exact=True).click()
        self.page.locator('#stats-start').fill('2025-11-01')
        self.page.locator('#stats-end').fill('2025-11-03')
        self.page.locator('#stats-custom').click()
        expect(self.page.get_by_text('1 Kasım 2025 – 3 Kasım 2025')).to_be_visible()
        self.page.get_by_text('Kayıtları indir ya da sil', exact=True).click()
        with self.page.expect_download() as download:
            self.page.locator('#stats-csv').click()
        self.assertEqual(download.value.suggested_filename, 'cosa-2026-11-01.csv')
        self.assertIn('2026-11-01;60;60;20,37;21', download.value.path().read_text(encoding='utf-8-sig'))
        self.page.locator('#stats-clear').click()
        expect(self.page.locator('#dialog')).to_contain_text('Bu işlem geri alınamaz.')
        self.page.locator('#dialog-cancel').click()
        self.assertFalse(self.page.evaluate('requests.some(r=>r.type.endsWith("/clear"))'))

    def test_csv_waits_for_the_selected_period_and_handles_failure(self):
        self.page.evaluate("""() => {
            window.stats={available:true,heat:60,series:[{label:'2026-05-01',seconds:60,valid:60,room:20,target:21}]};
            const original=fakeHass.callWS;
            fakeHass.callWS=msg=>{
                if(msg.type!=='cosa_local/statistics'||msg.days!==30)return original(msg);
                return new Promise((resolve,reject)=>{
                    window.finishRange=()=>resolve({available:true,heat:120,
                        series:[{label:'2026-05-02',seconds:120,valid:120,room:21,target:22}]});
                    window.failRange=()=>reject(Error('offline'));
                });
            };
        }""")
        self.tab('İstatistik')
        self.page.get_by_text('Kayıtları indir ya da sil', exact=True).click()
        expect(self.page.locator('#stats-csv')).to_be_enabled()
        self.page.locator('#stats-30').click()
        expect(self.page.locator('#stats-csv')).to_have_count(0)
        self.page.evaluate('finishRange()')
        expect(self.page.locator('#stats-csv')).to_be_enabled()
        with self.page.expect_download() as download:
            self.page.locator('#stats-csv').click()
        self.assertEqual(download.value.suggested_filename, 'cosa-2026-05-02.csv')
        content = download.value.path().read_text(encoding='utf-8-sig')
        self.assertIn('2026-05-02;120;120;21;22', content)
        self.assertNotIn('2026-05-01', content)
        self.page.locator('#stats-refresh').click()
        expect(self.page.locator('#stats-csv')).to_be_disabled()
        self.page.evaluate('failRange()')
        expect(self.page.locator('#stats-csv')).to_have_count(0)
        expect(self.page.locator('#stats-retry')).to_be_visible()

    def test_statistics_no_fake_history(self):
        self.tab('İstatistik')
        expect(self.page.get_by_text('Simülasyon geçmişi gerçek istatistik değildir.')).to_be_visible()
        self.assertEqual(self.page.locator('.statVal').count(), 0)

    def test_statistics_efficiency_estimate(self):
        self.page.evaluate("""window.stats={available:true,valid:86400,expected:86400,heat:30000,ratio:.35,coverage:1,comfort:.9,eligible:80000,mae:.2,cold:.1,hot:.1,starts:40,cycle:300,room:21,target:21,series:[],
          efficiency:{available:true,hours:48,gains:2.8,gains_source:'assumed',signature:null,degree_hours:633,outdoor:5,per_kelvin:7.6,schedule:4.2,cycling_loss:.9,flow:{saving:5.3,efficiency_now:87.6,efficiency_recommended:92.5}}}""")
        self.tab('İstatistik')
        box = self.page.locator('#stats-efficiency')
        expect(box.get_by_role('heading', name='Verim ve tasarruf (tahmini)')).to_be_visible()
        expect(box.locator('.statVal')).to_have_text('%5,3')
        expect(box.get_by_text('Odayı 1 °C düşürmek')).to_be_visible()
        expect(box.get_by_text('%7,6 daha az ısı')).to_be_visible()
        expect(box.get_by_text('22 yerine 21 °C', exact=False)).to_be_visible()
        expect(box.get_by_text('0,9 yüzde puan')).to_be_visible()
        expect(box.get_by_text('varsayılan (ASHRAE)', exact=False)).to_be_attached()

    def test_statistics_efficiency_needs_outdoor_history(self):
        self.page.evaluate(
            """window.stats={available:true,valid:3600,expected:3600,heat:600,ratio:.2,coverage:1,series:[],efficiency:{available:false,reason:'outdoor_history'}}"""
        )
        self.tab('İstatistik')
        expect(self.page.locator('#stats-efficiency').get_by_text('en az 12 saatlik', exact=False)).to_be_visible()

    def test_protection_switch(self):
        self.tab('Cihaz')
        switch = self.page.get_by_role('switch', name='Açık pencere algılama')
        expect(switch).to_have_attribute('aria-checked', 'true')
        switch.click()
        expect(switch).to_have_attribute('aria-checked', 'false')
        self.assertFalse(self.page.evaluate('detection'))
        switch.click()
        expect(switch).to_have_attribute('aria-checked', 'true')

    def test_manual_mode_row_and_reference_colors(self):
        self.mode('Haftalık program').click()
        expect(self.mode('Haftalık program')).to_have_attribute('aria-checked', 'true')
        self.mode('Evde').click()
        expect(self.mode('Evde')).to_have_attribute('aria-checked', 'true')
        self.assertEqual(self.page.evaluate('mode'), 'manual')
        self.assertEqual(
            self.page.locator('.sleep').first.evaluate('(el)=>getComputedStyle(el).getPropertyValue("--fill").trim()'),
            '#2f6fd0',
        )

    def test_mode_radiogroup_keyboard(self):
        group = self.page.get_by_role('radiogroup', name='Nasıl ısıtsın?', exact=True)
        expect(group.get_by_role('radio')).to_have_count(5)
        weekly = self.mode('Haftalık program')
        manual = self.mode('Evde')
        expect(manual).to_have_attribute('aria-checked', 'true')
        expect(weekly).to_have_attribute('aria-checked', 'false')
        self.assertEqual(group.locator('[aria-label]').count(), 0)  # the visible text is the accessible name
        weekly.focus()
        for key in ['ArrowDown', 'ArrowUp', 'ArrowRight', 'ArrowLeft']:
            self.page.keyboard.press(key)
        self.assertFalse(self.page.evaluate('requests.some(r=>r.type==="cosa_local/control")'))
        self.page.locator('#mode-schedule').focus()
        self.page.keyboard.press('Enter')
        expect(weekly).to_have_attribute('aria-checked', 'true')
        self.assertEqual(self.page.evaluate('mode'), 'schedule')
        expect(self.page.locator('#mode-schedule')).to_be_focused()  # focus survives the redraw
        self.page.keyboard.press('Space')  # already selected: nothing more is written
        self.assertEqual(self.page.evaluate('requests.filter(r=>r.type==="cosa_local/control").length'), 1)
        card = self.page.locator('.modeCard')
        expect(card.locator('.modeNote', has_text='ya da elle seçin; haftalık program durur')).to_have_count(1)
        expect(self.page.get_by_role('status')).to_have_text('Cihaz değişikliği doğruladı.')
        expect(self.page.get_by_role('alert')).to_have_text('')

    def with_boiler(self):
        self.page.evaluate("""() => {window.services=[];window.boilerMode='follow';const original=fakeHass.callWS;
            fakeHass.callService=async(domain,service,data)=>{services.push([domain,service,structuredClone(data)]);if(domain==='select')boilerMode=data.option;};
            fakeHass.callWS=async msg=>{const result=await original(msg);
                if(msg.type==='cosa_local/program/get'&&result.available){result.mode_entity='select.boiler_mode';result.flow={flow:46.5,curve:44,room_correction:2.5,trim:0,outdoor:3,condensing:true,boiler_mode:boilerMode};}
                return result;};
        }""")
        self.press('Cihazdan oku')
        self.tab('Cihaz')

    def test_boiler_mode_needs_explicit_activation(self):
        self.with_boiler()
        card = self.page.locator('.flowAdvice')
        group = card.get_by_role('group', name='Petek suyu sıcaklığı ayarı', exact=True)
        follow = group.get_by_role('button', name='Öneriyi izle', exact=True)
        fixed = group.get_by_role('button', name='Sabit tut', exact=True)
        expect(follow).to_have_attribute('aria-pressed', 'true')
        expect(fixed).to_have_attribute('aria-pressed', 'false')
        follow.focus()
        for key in ['ArrowRight', 'ArrowLeft', 'ArrowDown', 'ArrowUp']:
            self.page.keyboard.press(key)
        self.assertEqual(self.page.evaluate('services'), [])
        fixed.focus()
        self.page.keyboard.press('Enter')
        expect(fixed).to_have_attribute('aria-pressed', 'true')
        expect(follow).to_have_attribute('aria-pressed', 'false')
        self.assertEqual(
            self.page.evaluate('services'),
            [['select', 'select_option', {'entity_id': 'select.boiler_mode', 'option': 'fixed'}]],
        )

    def test_reconfirm_fixed_after_unreadable_store(self):
        self.with_boiler()
        self.page.evaluate("""async()=>{const ui=document.querySelector('cosa-local-panel');
          const get=fakeHass.callWS;boilerMode='fixed';
          fakeHass.callWS=async m=>{const result=await get(m);
            if(result.flow)result.flow.mode_uncertain=!services.length;
            return result;};await ui.poll();}""")
        notice = self.page.get_by_text('Kayıtlı mod doğrulanamadı.', exact=False)
        expect(notice).to_be_visible()
        self.page.locator('#boiler-fixed').click()
        expect(notice).to_have_count(0)
        self.assertEqual(self.page.evaluate('services[0][2].option'), 'fixed')

    def test_boiler_mode_failure_is_alert(self):
        self.with_boiler()
        self.page.evaluate("()=>{fakeHass.callService=async()=>{throw Error('refused');};}")
        self.page.get_by_role('button', name='Sabit tut', exact=True).click()
        expect(self.page.get_by_role('alert')).to_have_text('Ayar kaydedilemedi.')
        expect(self.page.get_by_role('status')).to_have_text('')

    def with_pid(self):
        self.page.evaluate("""() => {window.pid={pidWindowLow:0.3,pidWindowHigh:0.5};const original=fakeHass.callWS;
            fakeHass.callWS=async msg=>{
                if(msg.type==='cosa_local/control'&&msg.operation==='pid_window'){requests.push(structuredClone(msg));window.pid={pidWindowLow:msg.low,pidWindowHigh:msg.high};rev='b'.repeat(64);return {result:'confirmed'};}
                const result=await original(msg);if(msg.type==='cosa_local/program/get'&&result.available)result.pid={...window.pid};return result;};
        }""")
        self.press('Cihazdan oku')

    def test_device_banner_when_pending_write(self):
        self.page.evaluate('pending=true')
        self.press('Cihazdan oku')
        self.tab('Cihaz')
        banner = self.page.locator('#pendingNotice')
        expect(banner).to_have_count(1)
        expect(self.page.locator('.deviceBanner')).to_have_count(0)
        expect(banner.locator('.bannerTitle')).to_have_text('Son ayar doğrulanmadı')
        expect(self.page.locator('#lockReason')).to_have_text(
            'Termostatın onayı bekleniyor. Bu sürede ayarlar kilitli.'
        )
        switch = self.page.get_by_role('switch', name='Açık pencere algılama')
        expect(switch).to_be_disabled()
        expect(switch).to_have_attribute('aria-describedby', 'lockReason')
        expect(self.page.get_by_label('Havalandırma süresi', exact=True)).to_have_attribute(
            'aria-describedby', 'lockReason'
        )

    def test_device_no_banner_when_normal(self):
        self.tab('Cihaz')
        expect(self.page.get_by_role('heading', name='Ayarlar', exact=True)).to_be_visible()
        expect(self.page.locator('.deviceBanner')).to_have_count(0)
        expect(self.page.locator('#lockReason')).to_have_count(0)
        expect(self.page.get_by_role('switch', name='Açık pencere algılama')).to_be_enabled()
        expect(self.page.get_by_role('switch', name='Açık pencere algılama')).not_to_have_attribute(
            'aria-describedby', 'lockReason'
        )

    def test_device_offline_banner_hides_settings(self):
        self.page.evaluate('online=false')
        self.press('Cihazdan oku')
        self.tab('Cihaz')
        expect(self.page.locator('#no-device h2')).to_have_text('Termostata ulaşılamıyor')
        expect(self.page.locator('#window-detection,#window-duration,#pid-edit')).to_have_count(0)
        expect(self.page.locator('.flowAdvice')).to_have_count(0)
        self.page.evaluate('online=true')
        self.press('Yeniden dene')
        expect(self.page.locator('#no-device')).to_have_count(0)
        expect(self.page.locator('#window-detection')).to_have_count(1)

    def test_connection_switch_during_temperature_flush(self):
        result = self.page.evaluate("""async()=>{
            const ui=document.querySelector('cosa-local-panel'),orig=fakeHass.callWS;
            let calls=[],release;
            fakeHass.callWS=async m=>{
                if(m.type!=='cosa_local/control')return orig(m);
                calls.push([m.entry_id,m.operation]);
                return new Promise(r=>release=r);
            };
            ui.temperatures.change({key:'profile:home',operation:'temperature',parameters:{profile:'home'}},22.5);
            const old=ui.commands.control('manual',{profile:'away'});
            ui.hass={...fakeHass,connection:{},callWS:async m=>{
                if(m.type==='cosa_local/entries')return [{entry_id:'second',simulation:true}];
                if(m.type!=='cosa_local/control')return orig(m);
                calls.push([m.entry_id,m.operation,m.profile]);
                return {result:'confirmed'};
            }};
            while(ui.busy)await new Promise(r=>setTimeout(r,10));
            release({result:'confirmed'});
            await old;
            return calls;
        }""")
        self.assertEqual(result, [['fixture-entry', 'temperature']])

    def test_pid_overlapping_edits(self):
        self.with_pid()
        self.tab('Cihaz')
        self.press('Değiştir')
        self.page.locator('#pid-low').select_option('0.2')
        self.page.evaluate("""async()=>{window.pid.pidWindowHigh=0.8;rev='c'.repeat(64);
            await document.querySelector('cosa-local-panel').poll()}""")
        expect(self.page.locator('#pid-save')).to_be_disabled()
        self.assertEqual(self.page.evaluate("requests.filter(m=>m.operation==='pid_window')"), [])

    def test_stale_or_invalid_hand_values(self):
        self.tab('Cihaz')
        result = self.page.evaluate("""async()=>{
            const ui=document.querySelector('cosa-local-panel'),orig=fakeHass.callWS;
            const flow={flow:65,curve:70,trim:0,room_correction:2,outdoor:-15,manual:65,
                boiler_set:null,boiler_mode:'follow',stale:true,advice:null};
            fakeHass.callWS=async msg=>({...await orig(msg),flow:{...flow},boiler_entity:'number.hand'});
            const labels=[];
            for(const value of [65,25,44.5]){
                flow.manual=value;flow.stale=value===65;await ui.poll();
                const card=ui.shadowRoot.querySelector('.flowAdvice');
                labels.push([...card.querySelectorAll('button')].find(b=>b.textContent.includes('Öneriyi kombiye'))?.textContent||'');
            }
            return labels;
        }""")
        self.assertEqual(result[:2], ['', ''])
        self.assertIn('44,5', result[2])

    def test_pid_editor_opens_with_labelled_selects(self):
        self.with_pid()
        self.tab('Cihaz')
        row = self.page.locator('.deviceRow', has_text='Isıtma aralığı')
        expect(row).to_contain_text('Oda hedefin 0,3° altına inince başlar, 0,5° üstüne çıkınca durur')
        expect(self.page.locator('#pidEditor')).to_have_count(0)
        self.press('Değiştir')
        editor = self.page.locator('#pidEditor')
        expect(editor).to_be_visible()
        expect(row.locator('select')).to_have_count(0)
        low = editor.get_by_label('Başlasın: hedefin altında', exact=True)
        high = editor.get_by_label('Dursun: hedefin üstünde', exact=True)
        expect(low).to_have_value('0.3')
        expect(high).to_have_value('0.5')
        expect(editor.get_by_role('button', name='Kaydet', exact=True)).to_be_disabled()
        low.select_option('0.2')
        self.press('Kaydet')
        expect(self.page.get_by_role('status')).to_have_text(
            'Isıtma aralığı kaydedildi. Oda hedefin 0,2° altına inince başlar, 0,5° üstüne çıkınca durur.'
        )
        self.assertEqual(
            self.page.evaluate("requests.filter(r=>r.operation==='pid_window').map(r=>[r.low,r.high])"), [[0.2, 0.5]]
        )
        expect(self.page.locator('#pidEditor')).to_have_count(0)

    def test_pid_editor_cancel_sends_nothing(self):
        self.with_pid()
        self.tab('Cihaz')
        self.press('Değiştir')
        self.page.get_by_label('Dursun: hedefin üstünde', exact=True).select_option('0.8')
        self.press('Vazgeç')
        expect(self.page.locator('#pidEditor')).to_have_count(0)
        self.assertFalse(self.page.evaluate("requests.some(r=>r.operation==='pid_window')"))

    def test_tabs_have_tabpanel(self):
        panel = self.page.get_by_role('tabpanel')
        expect(panel).to_have_attribute('aria-labelledby', 'tab-general')
        expect(self.page.get_by_role('tab', name='Genel', exact=True)).to_have_attribute('aria-controls', 'tabpanel')
        expect(self.page.get_by_label('+ ve − adımı', exact=True)).to_have_count(
            0
        )  # panel setting lives on the device tab
        self.tab('Cihaz')
        expect(self.page.get_by_label('+ ve − adımı', exact=True)).to_be_visible()

    def test_non_admin_clears_device(self):
        self.page.evaluate(
            'document.querySelector("cosa-local-panel").hass={...fakeHass,user:{id:"other",is_admin:false}}'
        )
        expect(self.page.get_by_text('Bu panel yalnızca HA yöneticileri için kullanılabilir.')).to_be_visible()
        expect(self.page.locator('.dial,.surface')).to_have_count(0)
        expect(self.page.get_by_role('tab')).to_have_count(0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
