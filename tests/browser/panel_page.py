"""The panel in Chromium against the in-memory backend of test_weekly_panel, extended with the error codes and the
resync command of the real backend. The fixtures are in conftest.py."""
from playwright.sync_api import expect

BACKEND = '''
window.refuse=null;          // error code of the next command; nothing is applied
window.losesReply=false;     // the command is sent, its confirmation never arrives
window.slow=0;               // milliseconds until a command is answered
window.afterResync=()=>{};   // what the thermostat turns out to have done
window.offlineReads=1;       // reads without data while it reconnects
window.resyncKnown=true;
window.resyncAnswers=true;
window.entries=[{entry_id:'fixture-entry',simulation:false,title:'Salon'}];
const answer=fakeHass.callWS;let reconnecting=0;
const pause=ms=>new Promise(done=>setTimeout(done,ms));
const isCommand=type=>['cosa_local/control','cosa_local/program/draft'].includes(type);
fakeHass.callWS=async msg=>{
  if(msg.type==='cosa_local/entries'){requests.push(structuredClone(msg));return structuredClone(entries);}
  if(msg.type==='cosa_local/resync'){
    requests.push(structuredClone(msg));
    if(!resyncKnown)throw {code:'unknown_command',message:'Unknown command.'};
    if(!pending)throw {code:'not_needed',message:'Nothing is unconfirmed'};
    if(resyncAnswers)reconnecting=offlineReads+1;
    return {result:'reconnecting'};
  }
  if(msg.type==='cosa_local/program/get'&&reconnecting){
    reconnecting--;online=reconnecting===0;
    if(online){pending=false;afterResync();rev='e'.repeat(64);}
  }
  if(isCommand(msg.type)){
    if(slow)await pause(slow);
    if(refuse||losesReply)requests.push(structuredClone(msg));
    if(refuse){const code=refuse;refuse=null;throw {code,message:'refused'};}
    if(losesReply){
      losesReply=false;pending=true;
      if(msg.type.endsWith('/draft'))return {result:'interrupted',confirmed:0,requested:4,pending:true,conflict:false};
      throw {code:'unconfirmed',message:'no confirmation'};
    }
  }
  const result=await answer(msg);
  if(msg.type==='cosa_local/program/get')result.simulation=false;
  return result;
};
window.ui=()=>document.querySelector('cosa-local-panel');
window.sent=type=>requests.filter(r=>r.type==='cosa_local/'+type);
window.mount=()=>{const el=document.createElement('cosa-local-panel');el.hass=window.fakeHass;document.body.append(el);};
'''
PAGE = '''<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;font-family:Arial,sans-serif"><script>%s</script><script>%s</script>
<script type="module">import './panel.js';
mount();</script></body></html>'''
DESKTOP = {'viewport': {'width': 1280, 'height': 900}}
PHONE = {'viewport': {'width': 390, 'height': 700}, 'is_mobile': True, 'has_touch': True}
LANDSCAPE = {'viewport': {'width': 844, 'height': 390}, 'is_mobile': True, 'has_touch': True}
TABS = ('general', 'program', 'statistics', 'device')


def tab(page, name):
    page.locator('#tab-' + name).click()


def status(page):
    return page.locator('#panelStatus')


def poll(page):
    page.evaluate('ui().poll()')


def commands(page):
    return page.evaluate("requests.filter(r=>isCommand(r.type)).map(r=>r.operation||'draft')")


def paint(page, cell=200, profile='away'):
    """One changed slot in the program draft."""
    tab(page, 'program')
    page.locator(f'[data-cell="{cell}"]').dispatch_event('click')
    page.locator(f'[data-paint="{profile}"]').click()
    expect(page.locator('#draft-save')).to_be_enabled()


def save(page):
    page.once('dialog', lambda dialog: dialog.accept())
    page.locator('#draft-save').click()


def in_view(page, locator):
    box = locator.bounding_box()
    return box is not None and box['y'] >= 0 and box['y'] + box['height'] <= page.viewport_size['height']


def scrolled(page):
    return page.evaluate('document.scrollingElement.scrollTop')
