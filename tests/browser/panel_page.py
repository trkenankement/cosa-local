"""The panel in Chromium against the in-memory backend of test_weekly_panel, extended with the error codes and the
resync command of the real backend. The fixtures are in conftest.py."""

from playwright.sync_api import expect

BACKEND = """
window.refuse=null;          // error code of the next command; nothing is applied
window.losesReply=false;     // the command is sent, its confirmation never arrives
window.slow=0;               // milliseconds until a command is answered
window.afterResync=()=>{};   // what the thermostat turns out to have done
window.offlineReads=1;       // reads without data while it reconnects
window.resyncKnown=true;
window.resyncAnswers=true;
window.entries=[{entry_id:'fixture-entry',simulation:false,title:'Salon'}];
window.templates=[];         // the user's own; null: a backend without them
window.refuseTemplates=null; // error code of the next request about them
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
  if(msg.type.startsWith('cosa_local/templates/')){
    requests.push(structuredClone(msg));
    return changeTemplates(msg);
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
// Like templates.py: a template is named by template_id, because id is the number of the WebSocket message.
let templateNumber=0;
const changeTemplates=({type,name,rows,template_id:id})=>{
  const fail=code=>{throw {code,message:'refused'};};
  if(templates===null)fail('unknown_command');
  if(refuseTemplates){const code=refuseTemplates;refuseTemplates=null;fail(code);}
  if(id!==undefined&&!templates.some(item=>item.id===id))fail('not_found');
  if(type.endsWith('/delete'))templates=templates.filter(item=>item.id!==id);
  if(type.endsWith('/save')){
    if(typeof name!=='string'||!name.trim()||name.trim().length>40)fail('invalid');
    if(!id&&templates.length>=20)fail('limit');
    const saved={id:id||'own'+(++templateNumber),name:name.trim(),rows};
    templates=id?templates.map(item=>item.id===id?saved:item):[...templates,saved];
  }
  return {templates:structuredClone(templates)};
};
window.ui=()=>document.querySelector('cosa-local-panel');
window.sent=type=>requests.filter(r=>r.type==='cosa_local/'+type);
window.mount=()=>{const el=document.createElement('cosa-local-panel');el.hass=window.fakeHass;document.body.append(el);};
"""
PAGE = """<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;font-family:Arial,sans-serif"><script>%s</script><script>%s</script>
<script type="module">import './panel.js';
mount();</script></body></html>"""
DESKTOP = {'viewport': {'width': 1280, 'height': 900}}
PHONE = {'viewport': {'width': 390, 'height': 700}, 'is_mobile': True, 'has_touch': True}
LANDSCAPE = {'viewport': {'width': 844, 'height': 390}, 'is_mobile': True, 'has_touch': True}
TABS = ('general', 'program', 'statistics', 'device')


# A complete answer in every tab, as from a thermostat that has been running for a while.
FULL = """
const complete=fakeHass.callWS;
window.flowStatus='ready';
window.flow={flow:47.6,manual:48,curve:46,room_correction:1.6,trim:0,outdoor:3,cold_outdoor:-1,condensing:true,boiler_set:52,
  boiler_mode:'follow',advice:'lower',adequacy:'ok',stale:false};
window.health={connected_at:1766480000,uptime:273600,disconnects:0,last_confirmed_at:1766560000,latency_ms:640,problem:null,
  problem_at:null,receiver_firmware:'1.4.2',thermostat_firmware:'2.0.8'};
fakeHass.callWS=async msg=>{
  const answer=await complete(msg);
  if(msg.type==='cosa_local/program/get'){
    answer.version='1.3.0';answer.health=health;answer.flow_status=flowStatus;
    if(answer.available){
      Object.assign(answer,{pid:{pidWindowLow:0.3,pidWindowHigh:0.5},boiler_entity:'number.boiler',mode_entity:'select.mode',
        last_action:{at:1766550000,previous:'custom',profile:'home',scheduled:true}});
      answer.control.temperature=21.6;
      if(flow)answer.flow=structuredClone(flow);
    }
  }
  return answer;
};
fakeHass.callService=async(...call)=>{requests.push({type:'service',call});};
const DAYS=Array.from({length:30},(_,i)=>new Date(Date.UTC(2026,10,25+i)).toISOString().slice(0,10));
window.stats={available:true,simulation:false,recording:true,valid:2500000,expected:2592000,heat:666000,ratio:0.266,coverage:0.96,
  comfort:0.91,eligible:900000,mae:0.42,cold:31.4,hot:4.2,starts:212,cycle:3140,room:21.3,target:21.8,size_bytes:48200,hours_stored:900,
  series:DAYS.map((label,i)=>({label,seconds:(5+3*Math.sin(i/4)+(i%3)/2)*3600,valid:86400,room:21+(i%7)/10,target:21.8})),
  comparison:null,efficiency:{available:true,preliminary:false,hours:620,per_kelvin:7.6,schedule:5.1,cycling_loss:1.2,outdoor:3.1,
    gains:3,gains_source:'assumed',degree_hours:9800,flow:{saving:2.1,efficiency_now:88.2,efficiency_recommended:90.1}}};
window.templates=[{id:'own0',name:'Kış, evden çalışma',rows:[...rows]}];
"""
# Home Assistant runs the weekly program; the thermostat itself reports "manual".
BY_HA = """window.byHa=true;window.hold=false;const plain=fakeHass.callWS;
fakeHass.callWS=async m=>{
  if(byHa&&m.operation==='schedule'){const a=await plain(m);mode='manual';option='away';hold=false;return a;}
  const a=await plain(m);
  if(byHa&&m.operation?.startsWith('manual'))hold=true;
  if(byHa&&a.control)Object.assign(a.control,{program_by_ha:true,program_hold:hold});
  return a;
};
"""
THEME = {
    'light': '',  # the colours of Home Assistant's default theme are the defaults of the panel
    'dark': """fakeHass.themes={darkMode:true};
const theme={'primary-background-color':'#111','card-background-color':'#1c1c1c','primary-text-color':'#e1e1e1',
  'secondary-text-color':'#9b9b9b','divider-color':'rgba(225,225,225,.12)','primary-color':'#009ac7'};
for(const [name,value] of Object.entries(theme))document.documentElement.style.setProperty('--'+name,value);
""",
}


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
    page.locator('#draft-save').click()
    page.locator('#dialog-ok').click()


def in_view(page, locator):
    box = locator.bounding_box()
    return box is not None and box['y'] >= 0 and box['y'] + box['height'] <= page.viewport_size['height']


def scrolled(page):
    return page.evaluate('document.scrollingElement.scrollTop')


def swipe(page, dx, dy, cell='[data-cell="230"]'):
    """One finger, from the middle of ``cell``."""
    box = page.locator(cell).bounding_box()
    x, y = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
    touch = page.context.new_cdp_session(page)
    touch.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x, 'y': y}]})
    for step in range(1, 11):
        point = {'x': x + dx * step / 10, 'y': y + dy * step / 10}
        touch.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [point]})
        page.wait_for_timeout(16)
    touch.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
    page.wait_for_timeout(300)
