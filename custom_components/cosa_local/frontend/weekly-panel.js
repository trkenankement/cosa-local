/* Cosa Local HA panel. Local module: no external requests or analytics.
   An unsaved program draft and the last place are kept in sessionStorage (this browser tab only). */
const CODES = Object.freeze({home:'2',sleep:'3',away:'4',custom:'5'});
const KEYS = Object.keys(CODES);
const PROFILES = Object.freeze({'2':'home','3':'sleep','4':'away','5':'custom'});
const TEXT = {
  tr: {title:'Cosa Local', heading:'Haftalık program', sub:'15 dakikalık zaman dilimleri · Pazartesi–Pazar',
    home:'Evde',sleep:'Uyku',away:'Dışarıda',custom:'Özel',unknown:'Bilinmeyen',
    days:['Pazartesi','Salı','Çarşamba','Perşembe','Cuma','Cumartesi','Pazar'],
    simulation:'Simülasyon — gerçek cihaz bağlı değil', device:'Yerel cihaz', refresh:'Cihazdan oku',
    loading:'Program okunuyor…', saving:'Değişiklikler doğrulanıyor…', empty:'Cosa Local entegrasyonu eklenmemiş. Ayarlar → Cihazlar ve hizmetler → Entegrasyon ekle → Cosa Local ile ekleyin.',
    denied:'Bu panel yalnızca HA yöneticileri için kullanılabilir.', unavailable:'Güncel cihaz durumu alınamadı.',
    manual_required:'Program şu anda düzenlenemez.',
    lock_ventilation:'Havalandırma sürerken program düzenlenemez.',
    lock_window:'Açık pencere algılandı; program pencere kapanınca düzenlenebilir.',
    lock_mode:'Program yalnız Manuel ve Haftalık program modlarında düzenlenebilir.',
    pending:'Son ayar doğrulanana kadar program düzenlenemez.',
    unknown_code:'Bilinmeyen program kodu var. Orijinal program korunuyor; yazma kapalı.',
    edit:'Zaman aralığı düzenle', day:'Gün', start:'Başlangıç', end:'Bitiş', profile:'Profil', save:'Aralığı uygula',
    last:'Son okuma', invalid:'Bitiş, başlangıçtan sonra olmalı.', confirm:'Bu zaman aralığı cihaza uygulansın mı?',
    ok:'Onaylanan dilim', partial:'İşlem kesildi. Onaylanan dilim', unchanged:'Seçilen aralık zaten aynı.',
    error:'İşlem doğrulanamadı. Güncel programı okuyup kontrol edin; otomatik tekrar yapılmadı.',
    choose:'Cihaz', note:'Panel programı HA geçmişine eklemez. Değişiklikler tek tek doğrulanır.', mode:'Mod', manual:'Manuel', schedule:'Haftalık', ventilation:'Havalandırma', station:'İstasyon', auto:'Otomatik',
    noAuto:'Cihazdan okunan program', pendingChanges:'Değişecek dilim'},
  en: {title:'Cosa Local',heading:'Weekly program',sub:'15-minute slots · Monday–Sunday',
    home:'Home',sleep:'Sleep',away:'Away',custom:'Custom',unknown:'Unknown',
    days:['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'],
    simulation:'Simulation — no physical device connected',device:'Local device',refresh:'Read device',
    loading:'Reading program…',saving:'Confirming changes…',empty:'No Cosa Local integration is loaded. Add it under Settings → Devices & services → Add integration → Cosa Local.',
    denied:'This panel is available to HA administrators only.',unavailable:'Fresh device state is unavailable.',
    manual_required:'The program cannot be edited right now.',
    lock_ventilation:'The program cannot be edited while ventilation is active.',
    lock_window:'Open window detected; the program can be edited once the window is closed.',
    lock_mode:'The program can only be edited in Manual and Weekly program modes.',
    pending:'The program cannot be edited until the last setting is confirmed.',
    unknown_code:'Unknown schedule code. Original schedule retained; editing disabled.',
    edit:'Edit time range',day:'Day',start:'Start',end:'End',profile:'Profile',save:'Apply range',
    last:'Last read',invalid:'End must follow start.',confirm:'Apply this time range to the device?',
    ok:'Confirmed slots',partial:'Interrupted. Confirmed slots',unchanged:'Selected range is already set.',
    error:'Write not confirmed. Read and review the device program; no automatic retry.',
    choose:'Device',note:'Schedule is not written to HA history by this panel. Changes are confirmed individually.',mode:'Mode',manual:'Manual',schedule:'Schedule',ventilation:'Ventilation',station:'Station',auto:'Auto',
    noAuto:'Program read from the device',pendingChanges:'Slots to change'}
};
const DASH = {
 tr:{shortDays:['Pzt','Sal','Çar','Per','Cum','Cmt','Paz'],house:'Ev · Isıtma',local:'Yerel',general:'Genel',program:'Program',deviceTab:'Cihaz',room:'Oda sıcaklığı',target:'Hedef sıcaklık',heating:'Isıtıyor',idle:'Isıtma beklemede',humidity:'Nem',signal:'Sinyal',power:'Güç kaynağı',battery:'Pil',voltage:'Pil voltajı',noBattery:'Bu cihazda doğrulanmadı',manualSection:'Manuel kontrol',activate:'Programı etkinleştir',openProgram:'Programı düzenle',selected:'Etkin',weeklyActive:'Haftalık program etkin',weeklyInactive:'Haftalık program etkin değil',ventilation:'Havalandırma',startVent:'Havalandırmayı aç',stopVent:'Havalandırmayı kapat',duration:'Havalandırma süresi',minutes:'dk',detection:'Açık pencere algılama',window:'Açık pencere algılandı',child:'Çocuk kilidi',on:'Açık',off:'Kapalı',readOnly:'Salt okunur',connected:'Yerel bağlantı',ready:'Cihaz verisi',pendingWrite:'Yazma incelemesi',clear:'Bekleyen işlem yok',review:'İnceleme gerekli',notReady:'Hazır değil',available:'Hazır',disconnected:'Bağlı değil',localOnly:'Yerel çalışma',localNote:'Bu panel verileri Home Assistant’tan okur ve dış hizmetlere doğrudan bağlanmaz.',manualNote:'Profil seçmek manuel moda geçer. Sıcaklık adımı 0,1 °C.',limits:'Yalnız doğrulanmış mod ve komutlar etkin. Diğer modlarda kontrol kapalıdır.',confirmed:'Cihaz değişikliği doğruladı.',already:'Değer zaten ayarlı.',timer:'Cihazın bildirdiği bitiş',increase:'Artır',decrease:'Azalt',copy:'Günü kopyala',source:'Kaynak gün',destination:'Hedef gün',copyApply:'Günü kopyala ve uygula',copyConfirm:'Kaynak günün programı hedef güne kopyalansın mı?',settings:'Cihaz ayarları',profileTemps:'Profil sıcaklıkları',powerValues:{battery:'Pille çalışıyor',adapter:'Adaptöre bağlı',plugged:'Adaptöre bağlı',unplugged:'Adaptöre bağlı değil',mains:'Adaptöre bağlı',charging:'Adaptöre bağlı',discharging:'Pille çalışıyor'},profileTemp:{home:'Evde profili sıcaklığı',sleep:'Uyku profili sıcaklığı',away:'Dışarıda profili sıcaklığı',custom:'Özel profil sıcaklığı'},unknown:'Bilinmiyor',programFirst:'Haftalık program öncelikli. Manuel kullanım için bir profil seçin.',simPill:'Simülasyon',sending:'Gönderiliyor…',simNotice:'Simülasyon: gerçek cihaz yok; yapılan değişiklikler kombiye gitmez.',physicalWarning:'Cihaz yalnızca Home Assistant üzerinden, yerel ağda çalışır.'},
 en:{shortDays:['Mon','Tue','Wed','Thu','Fri','Sat','Sun'],house:'Home · Heating',local:'Local',general:'Overview',program:'Program',deviceTab:'Device',room:'Room temperature',target:'Target temperature',heating:'Heating',idle:'Heating idle',humidity:'Humidity',signal:'Signal',power:'Power source',battery:'Battery',voltage:'Battery voltage',noBattery:'Not verified on this device',manualSection:'Manual control',activate:'Activate schedule',openProgram:'Edit schedule',selected:'Active',weeklyActive:'Weekly program active',weeklyInactive:'Weekly program inactive',ventilation:'Ventilation',startVent:'Start ventilation',stopVent:'Stop ventilation',duration:'Ventilation duration',minutes:'min',detection:'Open window detection',window:'Open window detected',child:'Child lock',on:'On',off:'Off',readOnly:'Read only',connected:'Local connection',ready:'Device data',pendingWrite:'Write review',clear:'No pending write',review:'Review required',notReady:'Not ready',available:'Ready',disconnected:'Disconnected',localOnly:'Local operation',localNote:'This panel reads data from Home Assistant and does not connect directly to external services.',manualNote:'Choosing a profile switches to manual mode. Temperature step is 0.1 °C.',limits:'Only verified modes and commands are enabled. Controls are disabled in other modes.',confirmed:'Device confirmed the change.',already:'Value already set.',timer:'Device-reported end',increase:'Increase',decrease:'Decrease',copy:'Copy a day',source:'Source day',destination:'Destination day',copyApply:'Copy and apply day',copyConfirm:'Copy the source day schedule to the destination day?',settings:'Device settings',profileTemps:'Profile temperatures',powerValues:{battery:'Running on battery',adapter:'Adapter connected',plugged:'Adapter connected',unplugged:'Adapter not connected',mains:'Adapter connected',charging:'Adapter connected',discharging:'Running on battery'},profileTemp:{home:'Home preset temperature',sleep:'Sleep preset temperature',away:'Away preset temperature',custom:'Custom preset temperature'},unknown:'Unknown',programFirst:'Weekly program first. Choose a profile for manual control.',simPill:'Simulation',sending:'Sending…',simNotice:'Simulation: no real device; changes do not reach the boiler.',physicalWarning:'The device works only through Home Assistant on the local network.'}
};
// Results of commands. The subject of a sentence depends on the operation, the rest on what happened to it.
const MESSAGES = {
  tr: {
    subject: {
      manual_target: 'Hedef sıcaklık değişikliği', manual: 'Profil değişikliği', schedule: 'Haftalık programa dönüş',
      ventilation_on: 'Havalandırmayı açma isteği', ventilation_off: 'Havalandırmayı kapatma isteği',
      temperature: 'Profil sıcaklığı değişikliği', window_detection: 'Açık pencere algılama ayarı',
      window_duration: 'Havalandırma süresi değişikliği', pid_window: 'Isıtma aralığı değişikliği',
      program: 'Program değişikliği',
    },
    stale: () => 'Durum bu sırada değişti, komut gönderilmedi. Yeni durumu görüp tekrar deneyin.',
    failed: what => `${what} gönderilemedi. Termostatın bağlı olduğunu kontrol edip tekrar deneyin.`,
    unconfirmed: what => `${what} gönderildi ama termostat onaylamadı. Uygulanıp uygulanmadığı henüz belli değil.`,
    not_applied: what => `${what} uygulanmadı. Ekranda termostatın şimdiki durumu var; isterseniz tekrar deneyin.`,
    lost: what => `Home Assistant bağlantısı koptu. ${what} uygulandı mı belli değil; bağlantı gelince ekrandan kontrol edin.`,
    conflict: () => 'Siz kaydederken program termostatta da değiştirildi. Çizelgeyi kontrol edin.',
    draftKept: 'Taslağınız duruyor.', restored: 'Kaydedilmemiş taslağınız geri yüklendi.',
    saveQuestion: count => `Program termostata yazılsın mı? Değişecek dilim: ${count}`,
    saving: 'Kaydediliyor…', saved: 'Program kaydedildi.', sameProgram: 'Program zaten aynı.',
    programChanged: 'Termostattaki program bu sırada değişti. Kaydetmeden önce taslağınızla karşılaştırın.',
    close: 'Mesajı kapat', reading: 'Okunuyor…', noData: 'Veri yok',
    waiting: 'Onay bekleniyor', pendingTitle: 'Son ayar doğrulanmadı',
    pendingBody: 'Termostatın onayı bekleniyor. Bu sürede ayarlar kilitli.',
    pendingOffline: 'Termostat bağlı değil. Bağlanınca durumunu bildirir ve ayarlar açılır.',
    resync: 'Termostattan doğrula', resyncing: 'Doğrulanıyor…',
    reconnecting: 'Termostat yeniden bağlanıyor ve durumunu bildiriyor. Bu birkaç saniye sürebilir.',
    noAnswer: 'Termostat yanıt vermedi. Kontrol ünitesinin elektriğini ve Wi-Fi bağlantısını kontrol edin; yeniden bağlanınca ayarlar kendiliğinden açılır.',
    profileTarget: name => `${name} sıcaklığını kalıcı olarak değiştirir. Bu profili kullanan bütün saatler etkilenir.`,
  },
  en: {
    subject: {
      manual_target: 'The target temperature change', manual: 'The preset change', schedule: 'The return to the weekly program',
      ventilation_on: 'The request to start ventilation', ventilation_off: 'The request to stop ventilation',
      temperature: 'The preset temperature change', window_detection: 'The open window detection setting',
      window_duration: 'The ventilation duration change', pid_window: 'The heating band change',
      program: 'The program change',
    },
    stale: () => 'The state changed in the meantime, the command was not sent. Check the new state and try again.',
    failed: what => `${what} could not be sent. Check that the thermostat is connected and try again.`,
    unconfirmed: what => `${what} was sent, but the thermostat did not confirm it. It is not known yet whether it was applied.`,
    not_applied: what => `${what} was not applied. You see the current state of the thermostat; try again if you wish.`,
    lost: what => `The connection to Home Assistant was lost. ${what} may or may not have been applied; check the screen once the connection is back.`,
    conflict: () => 'The program was also changed on the thermostat while you were saving. Check the timetable.',
    draftKept: 'Your draft is kept.', restored: 'Your unsaved draft was restored.',
    saveQuestion: count => `Write the program to the thermostat? Slots to change: ${count}`,
    saving: 'Saving…', saved: 'Program saved.', sameProgram: 'The program is already the same.',
    programChanged: 'The program on the thermostat has changed. Compare it with your draft before saving.',
    close: 'Close message', reading: 'Reading…', noData: 'No data',
    waiting: 'Waiting for confirmation', pendingTitle: 'Last setting not confirmed',
    pendingBody: 'Waiting for the thermostat to confirm. Settings are locked meanwhile.',
    pendingOffline: 'The thermostat is not connected. Once it is back it reports its state and the settings unlock.',
    resync: 'Check with thermostat', resyncing: 'Checking…',
    reconnecting: 'The thermostat is reconnecting and reports its state. This can take a few seconds.',
    noAnswer: 'The thermostat did not answer. Check the power and Wi-Fi of the control unit; the settings unlock by themselves once it is connected again.',
    profileTarget: name => `Permanently changes the ${name} temperature, for every hour that uses this preset.`,
  },
};
const TABS = ['general', 'program', 'statistics', 'device'];

// Kept for this browser tab: Home Assistant replaces the panel element when the
// user leaves the page or HA restarts, and all state in it would be gone.
const STORE = 'cosa-local:';
const memory = new Map();  // when the browser blocks sessionStorage
function remember(name, value) {
  const text = JSON.stringify(value);
  memory.set(name, text);
  try { window.sessionStorage.setItem(STORE + name, text); } catch (_) { /* memory has it */ }
}
function recall(name) {
  let text = null;
  try { text = window.sessionStorage.getItem(STORE + name); } catch (_) { /* memory may have it */ }
  try { return JSON.parse(text ?? memory.get(name) ?? 'null'); } catch (_) { return null; }
}
function forget(name) {
  memory.delete(name);
  try { window.sessionStorage.removeItem(STORE + name); } catch (_) { /* nothing stored */ }
}
function rememberedNames() {
  const names = [...memory.keys()];
  try { names.push(...Object.keys(window.sessionStorage).filter(key => key.startsWith(STORE)).map(key => key.slice(STORE.length))); }
  catch (_) { /* memory only */ }
  return names;
}

function knownEntries(list) {
  return Array.isArray(list) ? list.filter(x => typeof x.entry_id === 'string' && x.entry_id.length <= 128 && typeof x.simulation === 'boolean') : [];
}

// Error of a WebSocket command. Only the two codes named by the backend say something about the write.
function failureCode(error) {
  if (['stale', 'unconfirmed'].includes(error?.code)) return error.code;
  return error?.code === 3 ? 'lost' : 'failed';  // 3: ERR_CONNECTION_LOST of home-assistant-js-websocket
}

function pathTo(top, node) {
  const path = [];
  for (let n = node; n && n !== top; n = n.parentNode) path.unshift(n);
  return path;
}
function copyAttributes(from, to) {
  for (const { name } of [...to.attributes]) if (!from.hasAttribute(name)) to.removeAttribute(name);
  for (const { name, value } of from.attributes) if (to.getAttribute(name) !== value) to.setAttribute(name, value);
}
function updateField(field, twin) {
  const options = list => [...list.options || []].map(o => o.value + '\n' + o.textContent).join('\n');
  if (options(field) !== options(twin)) field.replaceChildren(...twin.childNodes);
  if (field.value !== twin.value) field.value = twin.value;
  field.disabled = twin.disabled;
}
// Redraws everything around the field that is in use. The field and its parents stay the same elements:
// replacing them would close an open list and drop the focus and half-typed input.
function redrawAround(top, next, field, twin, keep) {
  const path = pathTo(top, field), models = pathTo(next, twin);
  if (path.length !== models.length || path.some((n, i) => n.tagName !== models[i].tagName)) return false;
  let parent = top, source = next;
  path.forEach((stay, i) => {
    for (const n of [...parent.childNodes]) if (n !== stay && !keep.includes(n)) n.remove();
    let after = false;
    for (const n of [...source.childNodes]) {
      if (n === models[i]) after = true;
      else if (after) parent.append(n);
      else stay.before(n);
    }
    copyAttributes(models[i], stay);
    parent = stay; source = models[i];
  });
  updateField(field, twin);
  return true;
}

export function timeLabel(slot) {
  if (!Number.isInteger(slot)||slot<0||slot>96) throw new Error('invalid slot');
  return `${String(Math.floor(slot/4)).padStart(2,'0')}:${String(slot%4*15).padStart(2,'0')}`;
}
export function runs(row) {
  if (typeof row !== 'string'||!/^\d{96}$/.test(row)) throw new Error('invalid row');
  const result=[];
  for(let start=0;start<96;){let end=start+1;while(end<96&&row[end]===row[start])end++;
    result.push({start,end,profile:PROFILES[row[start]]||'unknown'});start=end;}
  return result;
}
export function diffCount(row,start,end,profile) {
  if(typeof row!=='string'||!/^\d{96}$/.test(row)||!Number.isInteger(start)||!Number.isInteger(end)||start<0||end>96||end<=start||!Object.hasOwn(CODES,profile))throw new Error('invalid range');
  return [...row.slice(start,end)].filter(c=>c!==CODES[profile]).length;
}
const FOCUSABLE='button,select,input,textarea,summary,a[href],[tabindex]';
const CSS=`
:host{display:block;min-height:100%;font-family:var(--primary-font-family,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif);--cl-bg:var(--primary-background-color,#101112);--cl-shell:var(--card-background-color,#16181a);--cl-text:var(--primary-text-color,#f2f3f4);--cl-muted:var(--secondary-text-color,#aeb2b8);--cl-line:var(--divider-color,#393d42);--cl-card:color-mix(in srgb,var(--cl-shell) 95%,var(--cl-text) 5%);--cl-accent:var(--state-climate-heat-color,#e2a14f);--cl-green:var(--success-color,#83bda1);--cl-error:var(--error-color,#db4437);--cl-success:var(--success-color,#43a047);--c-home:#dfa04e;--c-sleep:#91a4d3;--c-away:#a0b6ad;--c-custom:#b69bca;--c-unknown:#868b93;color:var(--cl-text);background:var(--cl-bg);font-size:14px;font-variant-numeric:tabular-nums}
*{box-sizing:border-box}button,select{font:inherit;color:inherit}button{cursor:pointer}button:disabled,select:disabled{cursor:not-allowed;opacity:.7}.skeletonBox{display:grid;gap:10px;margin:12px 0}.skeleton{height:58px;border-radius:12px;background:linear-gradient(90deg,var(--cl-card) 25%,var(--cl-line) 50%,var(--cl-card) 75%);background-size:200% 100%;animation:clShimmer 1.4s linear infinite}@keyframes clShimmer{to{background-position:-200% 0}}@media (prefers-reduced-motion:reduce){.skeleton{animation:none}}button:focus-visible,select:focus-visible,summary:focus-visible{outline:2px solid var(--primary-color,var(--cl-accent));outline-offset:3px}button{border:0;background:none}select{max-width:100%;min-height:38px;padding:7px 10px;background:var(--cl-shell);border:1px solid var(--cl-line);border-radius:9px}option{background:var(--cl-shell);color:var(--cl-text)}
main{max-width:640px;margin:16px auto 24px;padding:14px;background:var(--cl-shell);border:1px solid var(--cl-line);border-radius:14px}h1,h2,p{margin:0}h1{font-size:20px;line-height:1.22;font-weight:650;letter-spacing:-.025em}h2{font-size:15px;font-weight:650;line-height:1.35;margin-bottom:10px}p,.small,.label{font-size:12px;line-height:1.5;color:var(--cl-muted)}.top{display:flex;justify-content:space-between;align-items:center;gap:12px}.masthead{align-items:flex-start;margin:1px 0 10px}.eyebrow{font-size:12px;color:var(--cl-muted);margin-bottom:4px}.mastRight{display:flex;align-items:center;gap:4px}.localStatus{display:inline-flex;align-items:center;gap:5px;color:var(--cl-green);font-size:12px;white-space:nowrap}.localStatus.offline{color:var(--cl-muted)}.refresh{min-height:36px;width:36px;padding:7px;border-radius:50%;color:var(--cl-muted)}.refresh:hover,.tabs button:hover{background:var(--cl-card)}.glyph{display:inline-block;flex:0 0 auto;width:16px;height:16px;vertical-align:middle}.tabs{display:flex;align-items:center;gap:4px;margin:0 0 12px}.tabs button{font-size:13px;border-radius:999px;padding:8px 14px;color:var(--cl-muted);min-height:36px}.tabs button[aria-selected="true"]{background:var(--cl-card);color:var(--cl-text);font-weight:550}.surface{background:var(--cl-card);border-radius:14px;padding:14px;margin:0 0 9px}.status{font-size:12px;line-height:1.45;color:var(--cl-muted);overflow-wrap:anywhere;margin:0 0 8px}.status:empty{margin:0;min-height:0}.footer{font-size:11px;text-align:center;color:var(--cl-muted);padding:5px 4px 0;line-height:1.5}.entrySelector{display:flex;align-items:center;gap:8px;margin-bottom:9px}.entrySelector select{flex:1;min-width:0}.header{display:flex;align-items:center;gap:8px}.header ha-menu-button{flex:0 0 auto}.hero{padding:14px 14px 12px;overflow:hidden}.sensorTop{display:flex;justify-content:space-between;align-items:flex-start;gap:12px}.sensorTop .right{text-align:right}.sensorTop .label{font-size:12px}.room,.humidityValue{font-size:21px;font-weight:650;margin-top:3px;line-height:1.2;letter-spacing:-.02em}.humidityValue{font-size:17px}.dial{max-width:380px;width:100%;margin:0 auto;position:relative}.dial svg{display:block;width:100%;height:auto;overflow:visible}.dial .tick{stroke:color-mix(in srgb,var(--cl-muted) 44%,var(--cl-card));stroke-linecap:round}.dial .tick.lit{stroke:var(--cl-accent)}.dial .dialLabel{fill:var(--cl-muted);font-size:18px}.dial .target{fill:var(--cl-text);font-size:61px;font-weight:550;letter-spacing:-2.5px}.dial .dialProfile{fill:var(--cl-accent);font-size:17px;font-weight:500}.dialSteps{display:flex;align-items:center;justify-content:center;gap:15px;margin:-2px 0 4px}.dialSteps button,.stepper button{border:1px solid var(--cl-line);border-radius:50%;width:39px;height:39px;font-size:21px;display:inline-grid;place-items:center;padding:0;line-height:1;background:transparent;color:var(--cl-text)}.dialSteps button:hover:not(:disabled),.stepper button:hover:not(:disabled){background:var(--cl-shell)}.dialSteps .small{min-width:54px;text-align:center;font-size:12px}.heatingLine{display:flex;align-items:center;justify-content:center;gap:5px;font-size:11px;color:var(--cl-muted);margin:7px 0 0}.heatingLine.active{color:var(--cl-accent)}
.home{--fill:var(--c-home)}.sleep{--fill:var(--c-sleep)}.away{--fill:var(--c-away)}.custom{--fill:var(--c-custom)}.unknown{--fill:var(--c-unknown)}.dot{width:8px;height:8px;display:inline-block;border-radius:50%;background:var(--fill);margin-right:4px;flex-shrink:0}.profileButtons{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:7px;margin:0 0 9px}.profileButtons button{background:var(--cl-card);border-radius:12px;text-align:left;min-height:83px;padding:11px;position:relative;min-width:0}.profileButtons button[aria-pressed="true"]{background:color-mix(in srgb,var(--cl-card) 87%,var(--cl-accent));opacity:1}.profileButtons button .glyph{color:var(--fill);width:17px;height:17px}.profileButtons .presetTitle{display:block;color:var(--cl-muted);font-size:12px;margin:5px 0 3px}.profileButtons b{display:block;font-size:20px;font-weight:650;letter-spacing:-.025em}.selectedMark{position:absolute;right:10px;top:11px;color:var(--cl-muted)}.profileButtons button:hover:not(:disabled){outline:1px solid color-mix(in srgb,var(--cl-accent) 60%,var(--cl-line))}.modeCard{padding:10px 14px}.modeCard h2{font-size:12px;font-weight:500;color:var(--cl-muted);margin:0 0 2px}.modeRow{display:flex;align-items:center;gap:9px;min-height:44px;width:100%;text-align:left;padding:7px 0;font-size:14px}.modeRow .glyph{color:var(--cl-muted)}.modeRow+.modeRow{border-top:1px solid var(--cl-line)}.modeRow .radio{margin-left:auto;width:15px;height:15px;border-radius:50%;border:1.5px solid var(--cl-muted);display:inline-block;flex-shrink:0}.modeRow[aria-checked="true"]{opacity:1}.modeRow[aria-checked="true"] .radio{border-color:var(--cl-accent);box-shadow:inset 0 0 0 3px var(--cl-card);background:var(--cl-accent)}.modeNote{margin:5px 0 2px}.ventCard{display:flex;align-items:center;justify-content:space-between;gap:10px}.ventTitle{display:flex;align-items:center;gap:9px;font-weight:600}.ventTitle .glyph{color:var(--cl-muted);width:19px;height:19px}.ventCard p{margin-top:4px}.pillAction,button.primary,.actions button{border:1px solid var(--cl-line);border-radius:999px;padding:9px 13px;min-height:38px;font-size:12px;font-weight:550;background:var(--cl-shell)}button.primary,.pillAction.active{background:color-mix(in srgb,var(--cl-accent) 22%,var(--cl-card));border-color:color-mix(in srgb,var(--cl-accent) 55%,var(--cl-line));color:var(--cl-text)}.pillAction{white-space:normal;max-width:48%}.notice{font-size:12px;line-height:1.45;color:var(--cl-muted);border-left:2px solid var(--cl-accent);padding:7px 9px;margin-top:9px;background:color-mix(in srgb,var(--cl-card) 94%,var(--cl-accent));border-radius:4px}.privateState{font-weight:550;overflow-wrap:anywhere}.stepper{display:flex;align-items:center;gap:7px}.stepper button{width:34px;height:34px;font-size:18px}.stepper .privateState{font-size:15px;white-space:nowrap}.profileTemps{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:10px}.tile{background:var(--cl-shell);border-radius:10px;padding:10px;min-width:0}.tile .label{margin-bottom:7px}.tile .stepper{justify-content:space-between}.deviceRows{margin-top:0}.deviceRow{display:flex;align-items:center;justify-content:space-between;min-height:52px;gap:12px;font-size:13px;padding:9px 0}.deviceRow+.deviceRow{border-top:1px solid var(--cl-line)}.deviceRow .deviceLabel{display:flex;align-items:center;gap:8px;min-width:0;color:var(--cl-muted)}.deviceRow .deviceValue{text-align:right;flex-shrink:0;max-width:54%;font-weight:500}.deviceRow .glyph{color:var(--cl-muted)}.deviceRow select{font-size:12px;min-height:34px;width:auto;padding:5px 7px}.toggle{position:relative;display:inline-flex;align-items:center;width:39px;height:23px;border-radius:999px;padding:3px;background:color-mix(in srgb,var(--cl-muted) 35%,var(--cl-card));flex-shrink:0}.toggle::after{content:"";display:block;border-radius:50%;background:var(--switch-unchecked-button-color,#f4f4f4);width:17px;height:17px}.toggle[aria-checked="true"]{background:var(--switch-checked-color,var(--primary-color,#478866));justify-content:flex-end}.toggle[aria-checked="true"]::after{background:var(--switch-checked-button-color,#fff)}.toggle[aria-checked="false"]{justify-content:flex-start}.settingValue{display:flex;align-items:center;gap:7px;font-size:12px}.lockValue{display:flex;flex-direction:column;align-items:flex-end;gap:2px}.lockHint{font-size:11px;font-weight:400;color:var(--cl-muted)}.pidBand{display:flex;flex-wrap:wrap;justify-content:flex-end;gap:6px 10px}.statsRefresh{margin-left:auto}.statRowVal{display:flex;flex-direction:column;align-items:flex-end;line-height:1.25}.statRowVal small{color:var(--cl-muted);font-size:10px}.statHero .statVal{font-size:30px}.profileLegend{display:flex;flex-wrap:wrap;gap:6px;margin:4px 0 10px}.legendChip{display:inline-flex;align-items:center;gap:6px;min-height:34px;padding:4px 10px;border-radius:999px;font-size:13px}.legendChip b{font-weight:650}.legendChip[aria-expanded=true]{outline:2px solid var(--cl-accent,currentColor);outline-offset:1px}.legendEditor{display:flex;flex-wrap:wrap;align-items:center;gap:8px 14px;padding:8px 10px;margin:-4px 0 10px;border-radius:12px;background:var(--cl-card)}.legendEditor p{flex-basis:100%;margin:0}.profileCaption{font-size:12px;color:var(--cl-muted);margin:2px 2px 6px}.inlineHelp{background:transparent;padding:6px 0 0;margin:0}.inlineHelp summary{font-size:12px;font-weight:500;color:var(--cl-muted)}.compactDetails{background:var(--cl-card);padding:12px 14px;border-radius:14px;margin-bottom:9px}.compactDetails summary{cursor:pointer;font-size:13px;font-weight:600;line-height:1.5;color:var(--cl-text)}.compactDetails[open] summary{margin-bottom:12px}.compactDetails .surface{padding:0;margin:0}.compactDetails .notice{margin-top:0}.compactDetails h2{font-size:14px}.form{display:grid;grid-template-columns:1fr 1fr;gap:10px}.form label{display:flex;flex-direction:column;gap:5px;color:var(--cl-muted);font-size:12px}.form select{width:100%;min-width:0}.actions{display:flex;justify-content:flex-end;align-items:center;gap:10px;flex-wrap:wrap;margin-top:12px}.actions .small{margin-right:auto}.programCard{padding:15px 12px 12px}.programCard h2{margin-bottom:9px}.timeline{display:grid;grid-template-columns:48px minmax(0,1fr);gap:11px 7px;align-items:center;margin:15px 3px 14px 0}.axis{display:flex;justify-content:space-between;font-size:11px;color:var(--cl-muted);white-space:nowrap}.day{color:var(--cl-muted);font-size:13px;text-align:center}.dayselected{font-weight:650;color:var(--cl-text)}.bar{height:27px;display:flex;overflow:hidden;min-width:0;background:var(--cl-line);border-radius:2px}.segment{display:block;min-width:0;padding:0;min-height:0;background-color:var(--fill);background-image:linear-gradient(to right,transparent calc(100% - .7px),rgba(0,0,0,.22) calc(100% - .7px));background-size:calc(100% / var(--slots,1)) 100%;border:0;border-radius:0;flex-basis:0}.segment:focus-visible{outline:2px solid var(--cl-text);outline-offset:-2px}.segment:hover:not(span){filter:brightness(1.13)}.legend{display:flex;flex-wrap:wrap;gap:6px 12px;margin:10px 0 14px}.legend span{font-size:11px;color:var(--cl-muted);display:inline-flex;align-items:center}.programFoot{border-top:1px solid var(--cl-line);padding-top:12px;display:flex;align-items:center;gap:6px;font-size:12px;color:var(--cl-muted)}.programMeta{font-size:11px;color:var(--cl-muted);padding:0 2px 8px}.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
@media(max-width:650px){main{margin:10px 8px 16px;padding:11px}.header{padding:4px 9px 0}.dial{max-width:342px}.surface{padding:12px}.hero{padding:12px 12px 10px}.timeline{grid-template-columns:34px minmax(0,1fr);gap:10px 5px;margin-right:0}.day{font-size:12px}.axis{font-size:10px}.bar{height:24px}.profileButtons button{min-height:77px}.deviceRow{min-height:50px}.stepper{gap:3px}.stepper button{width:32px;height:32px}.tile{padding:8px}.tile .privateState{font-size:13px}.compactDetails{padding:11px}.ventCard{gap:6px}.pillAction{font-size:11px;padding:8px 10px}}
@media(max-width:360px){main{margin:6px 4px;padding:9px}.timeline{grid-template-columns:28px minmax(0,1fr)}.axis{font-size:9px}.profileTemps{grid-template-columns:1fr}.deviceRow{font-size:12px}.mastRight{gap:0}.tabs button{padding:8px 12px}}

/* Live program editor and statistics */
.tabs{flex-wrap:wrap}.tabs button{flex:1;padding-inline:9px}
.draftGrid{user-select:none}.draftGrid .bar{touch-action:pan-y;height:28px}.draftGrid .day{border:0;background:transparent;min-height:28px}
.draftGrid .cell{flex:1 1 0;min-width:0;min-height:0;padding:0;border:0;border-radius:0;background:var(--fill);box-shadow:inset -1px 0 rgb(0 0 0/.10)}
.draftGrid .cell.selected{background:color-mix(in srgb,var(--fill) 65%,white);box-shadow:inset 0 2px #fff,inset 0 -2px #fff}
.draftGrid .cell:focus-visible{outline:2px solid var(--cl-text);outline-offset:-2px;z-index:1}.draftGrid .cell.changed{border-bottom:3px solid var(--cl-text)}
.draftActions,.draftChips{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px;align-items:center}
.draftActions button,.draftChips button{border:1px solid var(--cl-line);border-radius:9px;padding:8px 10px;min-height:34px}
.draftChips button[aria-pressed=true]{background:color-mix(in srgb,var(--cl-accent) 26%,var(--cl-card));border-color:var(--cl-accent)}
.draftActions .primary{margin-left:auto}.draftPaint button{display:flex;align-items:center;gap:3px;flex:1;justify-content:center}
.draftMeta{padding:7px 0;font-size:12px;color:var(--cl-muted)}
.statCards{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:10px}.statCards .surface{margin:0}
.statVal{font-size:22px;font-weight:650;margin:5px 0}.statBar{height:9px;border-radius:8px;background:var(--cl-line);overflow:hidden}.statBar i{display:block;height:100%;background:var(--cl-accent)}
.statRows{max-height:420px;overflow:auto}.statRow{display:grid;grid-template-columns:84px minmax(0,1fr) 92px;gap:6px;align-items:center;padding:6px 0;font-size:11px}.statRow+.statRow{border-top:1px solid var(--cl-line)}
@media(max-width:400px){.draftGrid .bar{height:30px}.draftGrid{grid-template-columns:30px minmax(0,1fr);gap:7px 4px}.draftActions button,.draftChips button{padding:6px 7px}.statVal{font-size:18px}}

/* Restore the approved template cards; previews remain legible in read-only mode. */
.templateGrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.template{display:block;border:1px solid var(--cl-line);border-radius:11px;padding:12px;background:var(--cl-shell);text-align:left;min-width:0;overflow:hidden}
.template:not(:disabled):hover{border-color:var(--cl-accent)}
.template:disabled{opacity:1;cursor:default}
.template .glyph{color:var(--cl-accent);width:18px;height:18px}
.template b{display:block;margin:5px 0;font-size:14px}
.template p{font-size:11px;min-height:34px}
.template .miniLabel{display:block;font-size:10px;color:var(--cl-muted);margin-top:9px}
.miniBar{display:flex;overflow:hidden;height:8px;border-radius:4px;margin-top:3px}
.miniBar span{background:var(--fill);flex-basis:0;min-width:0}
.miniAxis{display:flex;justify-content:space-between;color:var(--cl-muted);font-size:9px;margin-top:3px}
.templateLegend{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px;font-size:11px}
.templateHelp{margin-top:8px}
@media(max-width:520px){.templateGrid{grid-template-columns:1fr}.template p{min-height:0}}

/* Keep a stable, compact overview even when controls are unavailable. */
main{max-width:740px;padding:18px;border-radius:24px}
.masthead{align-items:center;margin:0 0 14px}h1{font-size:26px;letter-spacing:-.035em}
.localStatus{background:color-mix(in srgb,var(--cl-green) 14%,var(--cl-shell));border-radius:999px;padding:6px 9px}
.localStatus.offline{background:var(--cl-card)}
.localStatus.waiting{color:var(--cl-text);background:color-mix(in srgb,var(--cl-accent) 20%,var(--cl-shell))}
.localStatus.sim{color:var(--cl-text);background:color-mix(in srgb,var(--warning-color,#ffa600) 24%,var(--cl-shell));box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--warning-color,#ffa600) 60%,transparent)}
.sending{font-size:12px;color:var(--cl-muted);white-space:nowrap}.dialSteps .sending{min-width:54px;text-align:center}
.status.error,.status.ok{color:var(--cl-text);border-left:4px solid var(--cl-error);background:color-mix(in srgb,var(--cl-error) 13%,var(--cl-card));padding:8px 11px;border-radius:6px;margin:8px 0}
.status.ok{border-left-color:var(--cl-success);background:color-mix(in srgb,var(--cl-success) 13%,var(--cl-card))}
.touchHint{display:none}
@media(max-width:650px){.touchHint{display:block;margin:2px 0 8px}}
.simNotice{margin:0 0 12px;border-left-color:var(--warning-color,#ffa600);background:color-mix(in srgb,var(--cl-card) 88%,var(--warning-color,#ffa600));color:var(--cl-text)}
.tabs{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));padding:4px;background:var(--cl-card);border-radius:14px}
.tabs button{padding:6px 3px;min-height:40px;border-radius:10px}
.tabs button[aria-selected="true"]{background:var(--cl-shell);box-shadow:0 1px 3px #0002}
.surface{border-radius:18px}.dial{max-width:320px}
.roomGrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin-bottom:10px}
.roomGrid .tile{margin:0;padding:14px;background:var(--cl-card);border-radius:16px}
.roomGrid .value{font-size:24px;line-height:1.2;margin-top:4px;font-weight:650}
.controlEmpty h2{margin-bottom:4px}
@media(max-width:420px){main{padding:11px;border-radius:18px}h1{font-size:21px}.localStatus{font-size:11px;padding:6px}.tabs button{font-size:12px}.roomGrid .value{font-size:21px}}
/* 0.13.3 review: theme-aware accent text, touch targets, readable sizes, wider desktop. */
:host{--cl-accent-text:color-mix(in srgb,var(--cl-accent) 62%,var(--cl-text))}
.dialProfile{fill:var(--cl-accent-text)}.heatingLine.active{color:var(--cl-accent-text)}
.flowAdvice .modeSwitch{display:grid;grid-template-columns:1fr 1fr;gap:0;border:1px solid var(--cl-line);border-radius:999px;padding:3px;margin:4px 0 8px}.flowAdvice .modeSwitch button{border:0;border-radius:999px;min-height:44px;font-size:13px;font-weight:550;background:transparent;color:var(--cl-muted);padding:6px 8px}.flowAdvice .modeSwitch button[aria-pressed="true"]{background:color-mix(in srgb,var(--cl-accent) 24%,var(--cl-card));color:var(--cl-text);opacity:1}.flowAdvice .stepper{display:inline-flex;align-items:center;gap:10px}.flowAdvice .stepValue{min-width:48px;text-align:center;font-weight:650}
.flowAdvice > button{margin-top:10px;width:100%;min-height:44px;border:1px solid var(--cl-line);border-radius:10px;background:var(--cl-card)}
.toggle[aria-checked="true"]{background:var(--switch-checked-color,var(--primary-color,#478866))}
.axis,.footer,.miniAxis,.template .miniLabel,.template p,.templateLegend,.statRow{font-size:12px}
.tabs button[aria-selected="true"],.tabs button.active{box-shadow:inset 0 -2px 0 var(--primary-color,var(--cl-accent))}
@media(pointer:coarse){.dialSteps button,.stepper button{width:44px;height:44px}
 .draftChips button,.draftActions button,.tabs button,.deviceRow select,.draftGrid .day,.legendChip{min-height:44px}
 .draftChips button,.draftGrid .day{min-width:44px}.toggle{width:48px;height:28px}}
@media(max-width:650px){main{margin:0;border:0;border-radius:0;background:transparent;padding:8px}
 .draftGrid .cell{pointer-events:none}}
@media(min-width:1100px){main{max-width:1080px}
 .split{display:grid;grid-template-columns:1fr 1fr;gap:0 12px;align-items:start}}
/* Device tab: state banner, compact rows, heating band editor. */
.deviceBanner{display:flex;align-items:center;justify-content:space-between;gap:10px;border-left-width:3px;margin:0 0 9px;padding:10px 12px}
.bannerTitle{font-size:13px;font-weight:700;line-height:1.4;color:var(--cl-text)}.deviceBanner p{margin-top:2px}.deviceBanner .pillAction{flex-shrink:0;max-width:none}
.settingValue{white-space:nowrap}.compactAction{min-height:32px;padding:5px 11px}
.pidEditor{padding:4px 0 12px}.pidGrid{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.pidGrid label{display:flex;flex-direction:column;gap:5px;font-size:12px;color:var(--cl-muted);min-width:0}.pidGrid select{width:100%}
.pidEditor .small{margin-top:8px}.pidEditor .actions{margin-top:10px}
.flowAdvice .compactDetails{padding:0;margin:10px 0 0;background:transparent}.flowAdvice .compactDetails > .small{margin-bottom:4px}
.panelPrefs{margin-top:8px;border-top:1px solid var(--cl-line)}.panelPrefs .deviceRow{min-height:44px;padding:4px 0}
@media(max-width:650px){.deviceRow{min-height:44px;padding:6px 0}.deviceRow .deviceValue{max-width:62%}}
@media(min-width:1100px){.deviceGrid>.deviceSettings{grid-column:1;grid-row:1}.deviceGrid>.deviceInformation{grid-column:2;grid-row:1}
 .deviceGrid>.deviceInformation:first-child{grid-column:1}.deviceGrid>.flowAdvice{grid-column:1/-1}}
@media(pointer:coarse){.pillAction,.refresh{min-height:44px;min-width:44px}.refresh{width:44px}}
/* Narrow program footer: the change count gets its own line, buttons sit right. */
.status{scroll-margin:12px}.status.error{display:flex;flex-wrap:wrap;align-items:center;gap:6px 8px}.statusText{flex:1 1 200px;min-width:0}
.status.busy{border-left:4px solid var(--cl-line);background:var(--cl-card);padding:8px 11px;border-radius:6px;margin:8px 0}
.statusClose{order:1;display:inline-grid;place-items:center;flex:0 0 auto;width:32px;height:32px;padding:0;border-radius:50%;color:var(--cl-text)}
.status .pillAction{order:2;max-width:none}.statusClose:hover{background:color-mix(in srgb,var(--cl-text) 10%,transparent)}
@media(pointer:coarse){.statusClose{width:44px;height:44px}}
.pendingNotice{flex-wrap:wrap;color:var(--cl-text)}.pendingNotice .bannerText{flex:1 1 220px}
[aria-busy=true]:not(.skeletonBox){animation:clBusy .8s ease-in-out infinite alternate}@keyframes clBusy{from{opacity:.95}to{opacity:.55}}
@media(prefers-reduced-motion:reduce){[aria-busy=true]{animation:none}}
@media(max-width:650px){.saveBar{justify-content:flex-end}.saveBar .small{flex-basis:100%}.saveBar .primary{margin-left:0}}
`;
const SVG_NS='http://www.w3.org/2000/svg';
const GLYPHS=Object.freeze({
  wifi:'M2 8a16 16 0 0 1 20 0M5 12a11 11 0 0 1 14 0M9 16a5 5 0 0 1 6 0M12 20h.01',
  refresh:'M20 11a8 8 0 1 0-2 6M20 4v7h-7',home:'M3 11l9-8 9 8M5 10v10h5v-6h4v6h5V10',
  sleep:'M20 15A9 9 0 0 1 9 4a9 9 0 1 0 11 11Z',away:'M10 4H4v16h6M10 12h11m-4-4 4 4-4 4',custom:'M20 21v-2a6 6 0 0 0-6-6h-4a6 6 0 0 0-6 6v2M12 10a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z',
  check:'m5 12 4 4L19 6',calendar:'M7 2v4m10-4v4M3 9h18M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Z',
  hand:'M7 12V6a2 2 0 0 1 4 0v5-7a2 2 0 0 1 4 0v8-5a2 2 0 0 1 4 0v7a6 6 0 0 1-6 7h-2a6 6 0 0 1-5-3l-3-5a2 2 0 0 1 4-1Z',
  wind:'M3 8h12a3 3 0 1 0-3-3M3 12h17a2 2 0 1 0-2-2M3 16h10a3 3 0 1 1-3 3',
  flame:'M12 22c-4 0-7-3-7-7 0-3 2-5 5-9 0 4 2 4 3 1 1-2 1-4 1-5 3 5 5 8 5 13 0 4-3 7-7 7Z',
  battery:'M3 7h16v10H3zM21 10v4M6 10v4',lock:'M5 11h14v10H5zM8 11V7a4 4 0 0 1 8 0v4M12 15v2',
  shield:'M12 3l8 3v6c0 5-5 8-8 10-3-2-8-5-8-10V6zM8 12l3 3 5-6',timer:'M10 2h4M12 7v6l3 2M12 22a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z',
  signal:'M3 20v-3m6 3v-7m6 7V9m6 11V4',power:'M12 2v10M7 5a9 9 0 1 0 10 0',close:'M6 6l12 12M18 6 6 18',window:'M3 3h18v18H3zM12 3v18M3 12h18',info:'M12 11v6m0-10h.01M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20Z',
  gear:'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8ZM12 2v3m0 14v3M2 12h3m14 0h3M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2'
});
function glyph(name){const svg=document.createElementNS(SVG_NS,'svg');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('class','glyph');svg.setAttribute('aria-hidden','true');svg.setAttribute('fill','none');svg.setAttribute('stroke','currentColor');svg.setAttribute('stroke-width','1.65');svg.setAttribute('stroke-linecap','round');svg.setAttribute('stroke-linejoin','round');const path=document.createElementNS(SVG_NS,'path');path.setAttribute('d',GLYPHS[name]||GLYPHS.info);svg.append(path);return svg;}
// Calculate only the next planned profile transition in HA's configured time zone.
// This does not predict a physical transition or an active device mode.
export function nextTransition(rows,zone,now=new Date()){
  if(!Array.isArray(rows)||rows.length!==7||!rows.every(row=>typeof row==='string'&&/^[2345]{96}$/.test(row))||typeof zone!=='string'||!zone)return null;
  try{const parts=Object.fromEntries(new Intl.DateTimeFormat('en-US',{timeZone:zone,weekday:'short',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).formatToParts(now).map(p=>[p.type,p.value]));const day=['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].indexOf(parts.weekday),slot=Number(parts.hour)*4+Math.floor(Number(parts.minute)/15);if(day<0||slot<0||slot>=96)return null;const week=rows.join(''),index=day*96+slot;for(let i=1;i<672;i++){const n=(index+i)%672;if(week[n]!==week[index])return{day:Math.floor(n/96),slot:n%96,profile:PROFILES[week[n]],daysAhead:Math.floor((index+i)/96)-day};}return null;}catch(_){return null;}
}

// Selector labels: the entry's HA name; equal names get a running number.
export function entryLabels(entries,t){
  const base=entries.map(e=>typeof e?.title==='string'&&e.title.trim()?e.title.trim().slice(0,80):(e?.simulation?t.simulation:t.device));
  // Reserve real titles before numbering duplicates, including names like "Salon (1)".
  const reserved=new Set(base), next=new Map();
  for(const label of base)next.set(label,next.has(label)?1:0);
  return base.map(label=>{
    let n=next.get(label);
    if(!n)return label;
    while(reserved.has(`${label} (${n})`))n++;
    next.set(label,n+1);
    return `${label} (${n})`;
  });
}
export function draftRowsValid(rows){return Array.isArray(rows)&&rows.length===7&&rows.every(row=>typeof row==='string'&&/^[2345]{96}$/.test(row));}
export function rebaseRows(base,draft,current){
  if(![base,draft,current].every(draftRowsValid))return null;
  const b=base.join(''),d=draft.join(''),c=current.join(''),out=[];
  for(let i=0;i<672;i++){if(d[i]!==b[i]&&c[i]!==b[i]&&c[i]!==d[i])return null;out.push(d[i]===b[i]?c[i]:d[i]);}
  return Array.from({length:7},(_,i)=>out.slice(i*96,(i+1)*96).join(''));
}
export function templateRows(kind){
  return Array.from({length:7},(_,day)=>Array.from({length:96},(_,slot)=>{
    const h=slot/4,week=day<5;
    if(kind==='early')return h<(week?5.5:8)||h>=22?'3':week&&h>=6.5&&h<15.5?'4':'2';
    if(kind==='evening')return h<(week?8:9)?'3':week&&h>=13&&h<22?'4':'2';
    return h<(week?6.5:8)||h>=23?'3':kind==='office'&&week&&h>=8&&h<17.5?'4':'2';
  }).join(''));
}

class CosaLocalPanel extends HTMLElement {
  constructor(){super();this.attachShadow({mode:'open'});this._entries=[];this._entry=null;this._view=null;this._message='';this._busy=false;this._epoch=0;this._selection={day:0,start:24,end:28,profile:'home'};this._tab='general';this._copy={source:0,destination:1};this._editorOpen=false;this._copyOpen=false;this._tempsOpen=false;this._diagnosticsOpen=false;this._poll=null;this._polling=false;this._step=.1;this._tempEdit=null;this._tolerance=.5;this._statsDays=7;this._dates={};this._range={};this._stats=null;this._statsAt=0;this._statsRequest=null;this._leaving=()=>this.leavePage();this._hiding=()=>{if(document.hidden)this.leavePage();};this.forgetSession();this.resetDraft();}
  get t(){return this._hass?.language?.toLowerCase().startsWith('tr')?TEXT.tr:TEXT.en;}
  get d(){return this._hass?.language?.toLowerCase().startsWith('tr')?DASH.tr:DASH.en;}
  get m(){return this.tr?MESSAGES.tr:MESSAGES.en;}
  get admin(){return this._hass?.user?.is_admin===true;}
  set hass(value){const previous=this._hass;const before=previous?.user?.id;const admin=this.admin;const connection=this._hass?.connection;this._hass=value;
    if(before!==value?.user?.id||admin!==this.admin||connection!==value?.connection){
      if(value?.user)this.forgetOtherUsers();
      this.forgetSession();
      clearTimeout(this._tempPending?.timer);this._tempPending=null;this._tempSent=null;this._statsRequest=null;this._polling=null;this._epoch++;this._entries=[];this._entry=null;this._view=null;this._busy=false;this._message='';this._started=false;this._tab='general';this._selection={day:0,start:24,end:28,profile:'home'};this._copy={source:0,destination:1};this._editorOpen=false;this._copyOpen=false;this._tempsOpen=false;this._diagnosticsOpen=false;this.resetDraft();this._stats=null;this._statsAt=0;this._dates={};this._range={};this._statsDays=7;this.render();}
    const menu=this.shadowRoot.querySelector('ha-menu-button');if(menu){menu.hass=value;menu.narrow=this._narrow;}
    if(this.isConnected&&!this._started&&this.admin){this._started=true;void this.loadEntries();}}
  set narrow(value){if(this._narrow===value)return;this._narrow=value;this.render();}
  set panel(value){this._panel=value;}
  connectedCallback(){this.render();if(this.admin&&!this._started){this._started=true;void this.loadEntries();}if(this._poll===null)this._poll=setInterval(()=>void this.poll(),5000);window.addEventListener('pagehide',this._leaving);document.addEventListener('visibilitychange',this._hiding);}
  disconnectedCallback(){window.removeEventListener('pagehide',this._leaving);document.removeEventListener('visibilitychange',this._hiding);this.sendWaitingTemp();this.forgetSession();if(this._poll!==null){clearInterval(this._poll);this._poll=null;}clearTimeout(this._tempPending?.timer);this._tempPending=null;this._tempSent=null;this._statsRequest=null;this._polling=null;this._epoch++;this._view=null;this._entries=[];this._entry=null;this._message='';this._busy=false;this._started=false;this._tab='general';this._selection={day:0,start:24,end:28,profile:'home'};this._copy={source:0,destination:1};this._editorOpen=false;this._copyOpen=false;this._tempsOpen=false;this._diagnosticsOpen=false;this.resetDraft();this._stats=null;this._statsAt=0;this.shadowRoot.replaceChildren();}
  // State that belongs to one visit, one user and one connection.
  forgetSession(){
    clearTimeout(this._feedbackTimer);clearTimeout(this._soon);
    this._feedback=null;this._resync=null;this._resyncFailed=false;this._wanted=null;this._soon=null;
  }
  forgetOtherUsers(){
    const user=this._hass.user.id;
    for(const name of rememberedNames())if(!this.admin||recall(name)?.user!==user)forget(name);
  }
  rememberPlace(){
    const entry=this._wanted?.entry??this._entry??recall('place')?.entry??null;
    remember('place',{user:this._hass.user.id,entry,tab:this._tab});
  }
  // A temperature waits 0.8 s for further presses. When the page goes away it is sent at once.
  leavePage(){
    const waiting=this._tempPending;if(!waiting)return;
    clearTimeout(waiting.timer);void this.flushTemp(waiting);
  }
  sendWaitingTemp(){  // the element is already gone: nobody can show the answer
    const p=this._tempPending;if(!p||!this.admin)return;
    clearTimeout(p.timer);this._tempPending=null;
    void this._hass.callWS({type:'cosa_local/control',entry_id:p.entry,revision:p.revision,operation:p.operation,...p.params,value:p.value}).catch(()=>{});
  }
  valid(epoch){return this.isConnected&&this.admin&&epoch===this._epoch;}
  async readWS(message){
    let timer;
    try{return await Promise.race([this._hass.callWS(message),new Promise((_,reject)=>{
      timer=setTimeout(()=>reject(new Error('Read timed out')),15000);
    })]);}finally{clearTimeout(timer);}
  }
  async loadEntries(){if(this._busy||!this.admin)return;const epoch=++this._epoch;this._busy=true;this._message='';
    const place=recall('place');if(TABS.includes(place?.tab))this._tab=place.tab;this.render();
    try{const result=await this.readWS({type:'cosa_local/entries'});if(!this.valid(epoch))return;
      this._entries=knownEntries(result);this.selectEntry(place?.entry);
      if(this._entry)await this.readView(epoch);else this._message=this.t.empty;
    }catch(_){if(this.valid(epoch)){this._view=null;this._message=this.t.unavailable;}}
    finally{if(this.valid(epoch)){this._busy=false;this.render();}}}
  // The remembered device; if it is not loaded yet, the first one until it is.
  selectEntry(remembered){
    const found=this._entries.some(e=>e.entry_id===remembered),entry=found?remembered:this._entries[0]?.entry_id||null;
    if(entry!==this._entry){this._view=null;this.dropFeedback();}
    this._entry=entry;
    this._wanted=remembered&&!found?{entry:remembered,until:Date.now()+120000}:null;
    this.restoreDraft();
  }
  // After a restart of Home Assistant the remembered device can be loaded later than the others.
  async findWanted(){
    const wanted=this._wanted,epoch=this._epoch;
    if(Date.now()>wanted.until){this._wanted=null;return;}
    if(this.draftDirty()||this._tempPending||Date.now()-(this._lastEntryRetry||0)<5000)return;
    this._lastEntryRetry=Date.now();
    let entries;try{entries=knownEntries(await this.readWS({type:'cosa_local/entries'}));}catch(_){return;}
    if(this.valid(epoch)&&this._wanted===wanted&&entries.some(e=>e.entry_id===wanted.entry))void this.loadEntries();
  }
  chooseDevice(select){
    if(this.draftDirty()&&!window.confirm(this.tr?'Kaydedilmemiş taslak silinsin mi?':'Discard unsaved draft?')){select.value=this._entry;return;}
    this.resetDraft();this.rememberDraft();
    this.forgetSession();this._entry=select.value;this.rememberPlace();this.restoreDraft();
    this._view=null;this._stats=null;this._statsAt=0;void this.reload();
  }
  async readView(epoch){const data=await this.readWS({type:'cosa_local/program/get',entry_id:this._entry});if(!this.valid(epoch))return;
    if(data?.available!==true&&this.holdView(data))return;
    if(!data||data.available!==true){this._view=data&&typeof data==='object'?{available:false,simulation:data.simulation===true,status:data.status||{},room:data.room||{},cooling:data.cooling,health:data.health,last_action:data.last_action}:null;this._message=this.t.unavailable;return;}
    if(!Array.isArray(data.rows)||data.rows.length!==7||!data.rows.every(r=>typeof r==='string'&&/^\d{96}$/.test(r))||
      typeof data.revision!=='string'||!/^[a-f0-9]{64}$/.test(data.revision)||!KEYS.every(k=>typeof data.profiles?.[k]==='number'&&Number.isFinite(data.profiles[k])))throw new Error('invalid program');
    const c=data.control;if(c!==undefined&&(!c||!KEYS.includes(c.option)||!Number.isFinite(c.target)||![15,30,45,60,75,90].includes(c.duration)||!['detection','window_detected','ventilation','heating'].every(k=>typeof c[k]==='boolean')||!c.capabilities||!['normal','ventilation_on','ventilation_off'].every(k=>typeof c.capabilities[k]==='boolean')))throw new Error('invalid control state');
    this._view=data;this.syncDraft();this._readAt=new Date();if(this._message===this.t.unavailable)this._message='';}
  // While the thermostat reconnects on request, the last cards stay (locked) and the notice explains it.
  holdView(data){
    if(!this._resync||!this._view?.available)return false;
    this._view={...this._view,status:{...this._view.status,...data?.status,pending_write:true}};
    return true;
  }
  // After a command. If this read fails, the last known cards stay and the next poll tries again.
  async readAgain(epoch){try{await this.readView(epoch);}catch(_){/* see above */}}
  async reload(){if(this._busy||!this.admin)return;if(!this._entry){await this.loadEntries();return;}const epoch=++this._epoch;this._busy=true;this._message='';if(this._feedback?.tone==='ok')this.dropFeedback();this.render();
    if(this._tab==='statistics')void this.readStats();
    try{await this.readView(epoch);if(this.valid(epoch))this.settle();}catch(_){if(this.valid(epoch))this._message=this.t.unavailable;}finally{if(this.valid(epoch)){this._busy=false;this.render();}}}
  async apply(){if(this._busy||!this.admin||this._view?.editable!==true)return;const {day,start,end,profile}=this._selection;
    let count;try{count=diffCount(this._view.rows[day],start,end,profile);}catch(_){this._message=this.t.invalid;this.render();return;}
    if(!count){this._message=this.t.unchanged;this.render();return;}if(!window.confirm(`${this.t.confirm}\n${this.t.days[day]} ${timeLabel(start)}–${timeLabel(end)} · ${this.t[profile]}\n${this.t.pendingChanges}: ${count}`))return;
    const revision=this._view.revision,epoch=++this._epoch;this._busy=true;this._message=this.t.saving;this.render();
    try{const res=await this._hass.callWS({type:'cosa_local/program/apply',entry_id:this._entry,revision,day,start,end,profile});if(!this.valid(epoch))return;
      this._message=res?.result==='confirmed'?`${this.t.ok}: ${res.confirmed}/${res.requested}`:res?.result==='already_set'?this.t.unchanged:res?.result==='interrupted'?`${this.t.partial}: ${res.confirmed}/${res.requested}`:this.t.error;
      this._view=null;await this.readView(epoch);
    }catch(_){if(this.valid(epoch)){this._view=null;this._message=this.t.error;}}
    finally{if(this.valid(epoch)){this._busy=false;this.render();}}}
  // What the screen shows, not what the poll returns: connection time is shown in whole minutes and the
  // service counters are not shown at all, so they must not trigger a full redraw every poll.
  signature(view){
    if(!view||!view.health)return JSON.stringify(view);
    const h={...view.health};
    if(typeof h.uptime==='number')h.uptime=Math.floor(h.uptime/60);
    for(const k of ['dns_queries','dns_unknown_queries','clock_requests','clock_host_requests'])delete h[k];
    return JSON.stringify({...view,health:h});
  }
  async poll(){
    const active=this.shadowRoot.activeElement;
    if(!this.isConnected||!this.admin||this._busy||this._polling||this._resync||this._drag||document.hidden)return;
    if(!this._entry){if(Date.now()-(this._lastEntryRetry||0)>15000){this._lastEntryRetry=Date.now();void this.loadEntries();}return;}
    if(this._wanted)void this.findWanted();
    const epoch=this._epoch,old=this.signature(this._view),cell=active?.dataset?.cell;const request={};this._polling=request;
    // One missed poll (a slow or restarting HA link) keeps the last screen; only repeated failures clear it.
    try{await this.readView(epoch);this._pollFails=0;}catch(_){if(this.valid(epoch)){this._pollFails=(this._pollFails||0)+1;if(this._pollFails>=3||!this._view){this._view=null;this._message=this.t.unavailable;}}}
    finally{if(this._polling===request)this._polling=null;if(this.valid(epoch)&&!this._busy){
      this.pollSoon();const settled=this.settle();
      if(settled||this.signature(this._view)!==old){this.render();if(cell!==undefined)this.shadowRoot.querySelector('[data-cell="'+cell+'"]')?.focus();}
      else {const meta=this.shadowRoot.querySelector('.programMeta');if(meta&&this._view?.available)meta.textContent=this.t.last+': '+this.formatReadTime()+' · '+this.t.mode+': '+this.mode(this._view);}
    }}
    if(this._tab==='statistics'&&Date.now()-this._statsAt>=60000)void this.readStats();
  }
  // A lock normally lasts a moment (another command is running), so look again soon.
  pollSoon(){
    clearTimeout(this._soon);
    if(this.isPending(this._view))this._soon=setTimeout(()=>void this.poll(),1500);
  }
  // Where a result appears: next to the control that caused it, when that control is on screen.
  static SLOTS={manual_target:'dial',manual:'profiles',schedule:'mode',ventilation_on:'vent',ventilation_off:'vent',
    temperature:'legend',window_detection:'device',window_duration:'device',pid_window:'device'};
  async control(operation,parameters={},{okText=null,revision=null,slot=CosaLocalPanel.SLOTS[operation],button=''}={}){
    const ready=()=>!this._busy&&this.admin&&this._view?.available&&this._view?.control;
    if(!ready())return false;
    // A temperature still waiting for its debounce goes first, so it is not lost.
    const queued=this._tempPending;
    if(queued&&!this._tempSent){
      const entry=this._entry,connection=this._hass.connection,user=this._hass.user.id,expected=this._epoch+1;
      clearTimeout(queued.timer);const sent=await this.flushTemp(queued);
      if(!sent||!this.valid(expected)||this._entry!==entry||this._hass.connection!==connection||
         this._hass.user.id!==user||!ready())return false;
      revision=null;
    }
    return this.run({type:'cosa_local/control',revision:revision??this._view.revision,operation,...parameters},
      {operation,slot,button,okText:okText||this.d.confirmed,sameText:this.d.already,wanted:this.wantedState(operation,parameters),
        quiet:['manual_target','temperature'].includes(operation)});  // these say "sending" themselves
  }
  // Sends ONE command, reads the state at once and says what became of it. A write is never repeated.
  async run(message,command){
    const epoch=++this._epoch;this._busy=true;this._message='';
    command={...command,tab:this._tab};
    this.say('busy',this.d.sending,command);this.render();
    let result=null,error=null;
    try{result=await this._hass.callWS({...message,entry_id:this._entry});}catch(e){error=e||{};}
    if(this.valid(epoch))await this.readAgain(epoch);
    if(!this.valid(epoch))return false;
    this._busy=false;
    const code=this.outcome(result,error),done=code==='confirmed'||code==='already_set';
    if(done)this.succeed(code==='confirmed'?command.okText:command.sameText,command);
    else this.fail(code,command);
    this.render();return done;
  }
  outcome(result,error){
    const pending=this.isPending(this._view);
    if(error){
      const code=failureCode(error);
      // Older backends use one code for everything; their views have no program_revision.
      const vague=code==='lost'||(code==='failed'&&this._view?.program_revision===undefined);
      return vague&&pending?'unconfirmed':code;
    }
    if(result?.conflict===true)return 'conflict';
    if(['confirmed','already_set'].includes(result?.result))return result.result;
    return result?.pending===true||pending?'unconfirmed':result?.result==='interrupted'?'not_applied':'failed';
  }
  // Tells later whether the device has the requested state after all.
  wantedState(operation,p){
    const near=(a,b)=>Math.abs(a-b)<.05,permanent=this._view.control.target_profile;
    return {
      manual_target:v=>near(permanent?v.profiles[permanent]:v.control.target,p.value),
      manual:v=>v.mode==='manual'&&v.control.option===p.profile,
      schedule:v=>v.mode==='schedule',
      ventilation_on:v=>v.control.ventilation,
      ventilation_off:v=>!v.control.ventilation,
      temperature:v=>near(v.profiles[p.profile],p.value),
      window_detection:v=>v.control.detection===p.enabled,
      window_duration:v=>v.control.duration===p.minutes,
      pid_window:v=>near(v.pid?.pidWindowLow,p.low)&&near(v.pid?.pidWindowHigh,p.high),
    }[operation];
  }

  // ---- Feedback: tone 'busy', 'ok' or 'error', at the control (slot) and tab where it was used.
  say(tone,text,where={}){
    clearTimeout(this._feedbackTimer);
    this._feedback={tab:this._tab,...where,tone,text,reveal:tone==='error'};
  }
  dropFeedback(){clearTimeout(this._feedbackTimer);this._feedback=null;}
  succeed(text,command){
    if(command.tab!==this._tab){this.dropFeedback();return;}
    this.say('ok',text,{...command,state:this.settings(this._view)});
    this._feedbackTimer=setTimeout(()=>{this.dropFeedback();this.render();},3000);
  }
  fail(code,command){
    const text=this.m[code](this.m.subject[command.operation]);
    this.say('error',command.operation==='program'&&code!=='conflict'?text+' '+this.m.draftKept:text,{...command,code});
  }
  // The settings a user can change, without readings such as the room temperature.
  settings(v){
    const c=v?.available&&v.control;
    return c?JSON.stringify([v.mode,v.rows,v.profiles,v.pid,c.option,c.target,c.duration,c.detection,c.ventilation]):'';
  }
  // After each read: success goes when the state moves on. An error goes when the wanted state is there
  // after all, and an open question gets its answer. Returns whether something changed.
  settle(){
    const f=this._feedback,v=this._view;
    if(f?.tone==='ok'&&f.state!==this.settings(v)){this.dropFeedback();return true;}
    if(f?.tone!=='error'||!f.wanted||!v?.available||!v.control||this.isPending(v))return false;
    const open=['unconfirmed','lost'].includes(f.code);
    if(f.wanted(v)){if(open)this.succeed(f.okText,f);else this.dropFeedback();return true;}
    if(open)this.fail('not_applied',f);
    return open;
  }
  closeFeedback(event){
    this.dropFeedback();this.render();
    // A keyboard user keeps a place on the page.
    if(event.detail===0)this.shadowRoot.querySelector('[role=tab][aria-selected=true]')?.focus({preventScroll:true});
  }
  feedbackBox(make,atControl){
    const f=this._feedback,box=make('div',null,'status '+f.tone);box.id='panelStatus';
    box.append(make('span',f.text,'statusText'));
    if(f.tone!=='error'){box.setAttribute('aria-hidden','true');return box;}  // read out by the live region
    if(atControl&&f.code==='unconfirmed'&&this.isPending(this._view))box.append(this.resyncButton(make,'resync-here'));
    const close=make('button',null,'statusClose');close.id='status-close';close.setAttribute('aria-label',this.m.close);
    close.title=this.m.close;close.append(glyph('close'));close.addEventListener('click',event=>this.closeFeedback(event));
    box.append(close);return box;
  }
  placeFeedback(make,panel){
    const f=this._feedback;if(!f||(f.tone==='busy'&&f.quiet))return;
    const here=f.tab===this._tab;
    // On other tabs only errors, and not what the notice about the unconfirmed setting says anyway.
    if(!here&&(f.tone!=='error'||(f.code==='unconfirmed'&&this.isPending(this._view))))return;
    const control=here&&f.slot?panel.querySelector(`[data-msg-slot="${f.slot}"]`):null,box=this.feedbackBox(make,!!control);
    if(control)control.after(box);else panel.before(box);
    if(f.tone==='busy'&&f.button)panel.querySelector('#'+f.button)?.setAttribute('aria-busy','true');
  }
  revealError(){
    const f=this._feedback;if(!f?.reveal)return;
    f.reveal=false;this.shadowRoot.getElementById('panelStatus')?.scrollIntoView({block:'nearest'});
  }

  // ---- A write without confirmation locks the settings until the thermostat has told its state.
  static RESYNC={limit:60000,pause:1500};
  isPending(v){return Boolean(this._resync)||v?.status?.pending_write===true;}
  async resync(){
    if(this._resync||this._busy||!this.admin||!this._entry)return;
    const epoch=this._epoch,run={until:Date.now()+CosaLocalPanel.RESYNC.limit};
    this._resync=run;this._resyncFailed=false;this.render();
    const asked=await this.askResync();
    const active=()=>this._resync===run&&this.valid(epoch);
    while(active()){
      await this.readAgain(epoch);if(!active())break;
      if(this._view?.status?.pending_write!==true&&this._view?.available)break;
      if(!asked||Date.now()>run.until){this._resyncFailed=true;break;}
      await new Promise(done=>setTimeout(done,CosaLocalPanel.RESYNC.pause));
    }
    if(this._resync!==run)return;
    this._resync=null;
    if(this.valid(epoch)){this.settle();this.render();}
  }
  // false: this backend cannot ask the thermostat, reading again is all there is.
  async askResync(){
    try{await this.readWS({type:'cosa_local/resync',entry_id:this._entry});return true;}
    catch(error){return error?.code==='not_needed';}
  }
  resyncButton(make,id){
    const b=make('button',this._resync?this.m.resyncing:this.m.resync,'pillAction');b.id=id;
    b.disabled=this._busy||Boolean(this._resync);if(this._resync)b.setAttribute('aria-busy','true');
    b.addEventListener('click',()=>void this.resync());return b;
  }
  pendingNotice(make,v){
    if(!this.isPending(v))return null;
    const m=this.m,offline=!this._resync&&v?.status?.connected!==true;
    const box=make('div',null,'notice deviceBanner pendingNotice'),text=make('div',null,'bannerText');box.id='pendingNotice';
    const body=make('p',this._resync?m.reconnecting:offline?m.pendingOffline:this._resyncFailed?m.noAnswer:m.pendingBody);
    if(v?.available)body.id='lockReason';
    text.append(make('div',m.pendingTitle,'bannerTitle'),body);box.append(text);
    if(!offline)box.append(this.resyncButton(make,'resync'));
    return box;
  }
  async copyDay(){
    if(this._busy||!this.admin||this._view?.editable!==true)return;
    const {source,destination}=this._copy;if(source===destination)return;
    const count=[...this._view.rows[source]].filter((c,i)=>c!==this._view.rows[destination][i]).length;if(!count)return;
    if(!window.confirm(`${this.d.copyConfirm}\n${this.t.days[source]} → ${this.t.days[destination]}\n${this.t.pendingChanges}: ${count}`))return;
    const revision=this._view.revision,epoch=++this._epoch;this._busy=true;this._message=this.t.saving;this.render();
    try{const result=await this._hass.callWS({type:'cosa_local/program/copy_day',entry_id:this._entry,revision,source,destination});if(!this.valid(epoch))return;
      this._message=result?.result==='confirmed'?`${this.t.ok}: ${result.confirmed}/${result.requested}`:result?.result==='interrupted'?`${this.t.partial}: ${result.confirmed}/${result.requested}`:result?.result==='already_set'?this.t.unchanged:this.t.error;
      this._view=null;await this.readView(epoch);
    }catch(_){if(this.valid(epoch)){this._view=null;this._message=this.t.error;}}
    finally{if(this.valid(epoch)){this._busy=false;this.render();}}
  }
  go(tab,focus=false){if(tab!==this._tab&&this._feedback?.tone==='ok')this.dropFeedback();this._tab=tab;this.rememberPlace();this.render();if(focus)this.shadowRoot.querySelector('[role=tab][aria-selected=true]')?.focus();if(tab==='statistics')void this.readStats();}
  action(make,label,operation,parameters,allowed,cls=''){
    const b=make('button',label,cls);b.disabled=this._busy||!allowed;b.addEventListener('click',()=>void this.control(operation,parameters,{button:b.id}));return b;
  }
  // Negative numbers use the typographic minus (U+2212), like the K differences.
  format(value,unit='',digits=1){return typeof value==='number'&&Number.isFinite(value)?`${value.toLocaleString(this._hass?.language||'en',{minimumFractionDigits:digits,maximumFractionDigits:digits}).replace(/^-/,'\u2212')}${unit?' '+unit:''}`:'—';}
  mode(v){return Object.hasOwn(this.t,v.mode)?this.t[v.mode]:this.t.unknown;}
  // Read-only program: the specific cause when the server names one, else the legacy reason.
  lockText(v){const t=this.t,lock=v?.lock_reason;
    if(lock==='pending')return t.pending;
    if(['ventilation','window','mode'].includes(lock))return t['lock_'+lock];
    return Object.hasOwn(t,v?.reason)?t[v.reason]:t.unavailable;}
  // Child lock is read-only: the receiver ignores remote writes, so point to the thermostat menu.
  lockValue(make,locked){const tr=this.tr,box=make('div',null,'lockValue');box.append(make('span',locked===true?(tr?'Kilitli':'Locked'):locked===false?(tr?'Kilitli değil':'Not locked'):(tr?'Henüz bildirim gelmedi':'Not reported yet')),make('span',tr?'Termostatta P04 menüsünden':'On the thermostat, menu P04','lockHint'));return box;}
  statusValue(value){return value===true?this.d.on:value===false?this.d.off:'—';}
  tile(make,label,value){const el=make('div',null,'tile');el.append(make('div',label,'label'),make('div',value,'value'));return el;}
  stepper(make,v,key){
    const d=this.d, c=v.control, value=this.shownTemp('profile:'+key,v.profiles[key]), wrap=make('div',null,'stepper');
    for(const delta of [-this._step,this._step]){const next=Math.round((value+delta)*10)/10;const b=this.nudgeButton(make,delta<0?'−':'+','profile:'+key,'temperature',{profile:key},next,c.capabilities.normal);b.id=`temp-${key}-${delta<0?'dec':'inc'}`;b.setAttribute('aria-label',`${delta<0?d.decrease:d.increase}: ${d.profileTemp[key]}, ${this.tr?'şu an':'now'} ${this.format(value,'°C')}`);wrap.append(b);if(delta<0)wrap.append(make('span',this.format(value,'°C'),'privateState'));}
    if(this.tempSending('profile:'+key))wrap.append(make('span',d.sending,'sending'));
    return wrap;
  }
  // Temperature steppers: the shown value changes at once, ONE write goes ~800 ms
  // after the last press. The revision is taken at the first press, so a device
  // change in between still makes the write stale (same safety as before).
  shownTemp(key,value){const p=[this._tempPending,this._tempSent].find(x=>x&&x.entry===this._entry&&x.key===key);return p?p.value:value;}
  tempSending(key){return [this._tempPending,this._tempSent].some(x=>x&&x.entry===this._entry&&x.key===key);}
  nudgeButton(make,label,key,operation,params,next,allowed){
    const b=make('button',label);b.disabled=this._busy||!allowed||!(next>=5&&next<=32);
    b.addEventListener('click',()=>this.nudge(key,operation,params,next));return b;}
  nudge(key,operation,params,value){
    if(this._busy||!this.admin||!this._view?.available||!this._view?.control)return;
    if(this._tempPending&&this._tempPending.entry!==this._entry){
      clearTimeout(this._tempPending.timer);this._tempPending=null;
    }
    const old=this._tempPending;
    if(old&&old.key!==key){clearTimeout(old.timer);this._tempPending=null;void this.flushTemp(old);}
    const p=this._tempPending||{key,operation,params,revision:this._busy?null:this._view.revision,entry:this._entry};
    p.value=value;clearTimeout(p.timer);p.timer=setTimeout(()=>void this.flushTemp(p),800);this._tempPending=p;this.render();}
  async flushTemp(p){
    if(this._busy){p.timer=setTimeout(()=>void this.flushTemp(p),300);return false;}
    if(this._tempPending===p)this._tempPending=null;
    // Another entry or no panel any more: drop. A device change in between makes
    // the revision stale, so the server refuses the write and the panel says so.
    if(p.entry!==this._entry||!this.isConnected||!this.admin){if(this.isConnected)this.render();return false;}
    this._tempSent=p;
    try{return await this.control(p.operation,{...p.params,value:p.value},{revision:p.revision});}
    finally{if(this._tempSent===p)this._tempSent=null;if(this.isConnected)this.render();}}
  get tr(){return this._hass?.language?.toLowerCase().startsWith('tr')===true;}
  temp(value,digits=1){return typeof value==='number'&&Number.isFinite(value)?`${value.toLocaleString(this._hass?.language||'en',{minimumFractionDigits:digits,maximumFractionDigits:digits})}°`:'—';}
  compact(make,label,key){const details=make('details',null,'compactDetails');details.open=this[key]===true;details.append(make('summary',label));details.addEventListener('toggle',()=>{this[key]=details.open;});return details;}
  row(make,icon,label,value){const row=make('div',null,'deviceRow');const left=make('div',null,'deviceLabel');left.append(glyph(icon),document.createTextNode(label));const right=make('div',null,'deviceValue');if(typeof value==='string')right.textContent=value;else if(value)right.append(value);row.append(left,right);return row;}
  connectionText(v){const tr=this.tr,s=v?.status||{};if(!v)return '—';return s.connected===true?(s.live_ready===true?(tr?'Bağlı':'Connected'):(tr?'Bağlı · veri bekleniyor':'Connected · awaiting data')):(tr?'Bağlı değil':'Disconnected');}
  // Rows of the folded "Advanced" section on the device tab.
  diagnosticRows(make,v){const d=this.d,tr=this.tr,s=v?.status||{};return [this.row(make,'gear',this.t.mode,v?.available?this.mode(v):'—'),this.row(make,'info',d.ready,s.live_ready===true?d.available:d.notReady),this.row(make,'shield',tr?'Son ayar':'Last setting',s.pending_write===true?(tr?'Onay bekliyor':'Awaiting confirmation'):s.initialized===true?(tr?'Onaylandı':'Confirmed'):'—')];}
  drawDial(make,v,target=v.control.target){const d=this.d,c=v.control,wrap=make('div',null,'dial');const svg=document.createElementNS(SVG_NS,'svg');svg.setAttribute('viewBox','0 0 320 272');svg.setAttribute('role','img');svg.setAttribute('aria-label',`${d.target}: ${this.temp(target)} · ${this.t[c.option]}`);const pos=(r,angle)=>[160+r*Math.cos(angle),151+r*Math.sin(angle)];const progress=Math.max(0,Math.min(1,(target-5)/27));for(let i=0;i<=48;i++){const a=(135+270*i/48)*Math.PI/180,major=i%4===0,inner=major?121:129;const [x1,y1]=pos(inner,a),[x2,y2]=pos(138,a);const l=document.createElementNS(SVG_NS,'line');for(const [k,val] of Object.entries({x1,y1,x2,y2,'stroke-width':major?3.8:2.2}))l.setAttribute(k,String(val));l.setAttribute('class','tick'+(i/48<=progress?' lit':''));svg.append(l);}
    for(const [text,y,cls] of [[d.target,142,'dialLabel'],[this.temp(target),197,'target'],[this.t[c.option],227,'dialProfile']]){const el=document.createElementNS(SVG_NS,'text');el.setAttribute('x','160');el.setAttribute('y',String(y));el.setAttribute('text-anchor','middle');el.setAttribute('class',cls);el.textContent=text;svg.append(el);}wrap.append(svg);return wrap;}
  // What else happens when the user changes the target temperature.
  targetEffect(v){
    const permanent=v.control.target_profile;
    if(KEYS.includes(permanent))return this.m.profileTarget(this.t[permanent]);
    if(v.mode==='manual'&&v.control.option==='custom')return '';
    return this.tr?'Sıcaklığı değiştirirseniz termostat Manuel moda geçer ve Özel profili kullanır.':'If you change the temperature, the thermostat switches to Manual mode and uses the Custom preset.';
  }
  renderGeneral(main,make,v){
    const d=this.d,t=this.t,c=v?.available&&v.control,r=v?.room??v?.control??{};
    const room=make('section',null,'roomGrid');
    room.setAttribute('aria-label',this.tr?'Oda ölçümleri':'Room readings');
    room.append(this.tile(make,d.room,this.format(r.temperature,'°C')),
      this.tile(make,d.humidity,Number.isFinite(r.humidity)?(this.tr?'%'+Math.round(r.humidity):Math.round(r.humidity)+'%'):'—'));
    main.append(room);
    if(!c){
      const card=make('section',null,'surface controlEmpty');
      card.append(make('h2',this.tr?'Isıtma kontrolü':'Heating controls'),
        make('p',v?.status?.connected===true?(this.tr?'Güncel kontrol verisi yok.':'No fresh control data.'):!v?(this._busy?(this.tr?'Bağlantı kontrol ediliyor.':'Checking connection.'):this.t.unavailable):(this.tr?'Cihaza ulaşılamıyor.':'Device not reachable.')));
      main.append(card);return;
    }
    const hero=make('section',null,'surface hero');hero.append(this.drawDial(make,v,this.shownTemp('target',c.target)));
    const locked=this.isPending(v)&&['manual','schedule'].includes(v.mode);
    if(c.capabilities.manual_target===true||locked){
      const shown=this.shownTemp('target',c.target),steps=(()=>{const x=make('div',null,'dialSteps');x.dataset.msgSlot='dial';return x;})();for(const delta of [-this._step,this._step]){const next=Math.round((shown+delta)*10)/10;const b=this.nudgeButton(make,delta<0?'−':'+','target','manual_target',{},next,c.capabilities.manual_target===true);b.id=delta<0?'target-dec':'target-inc';b.setAttribute('aria-label',(delta<0?(this.tr?'Hedefi azalt':'Decrease target'):(this.tr?'Hedefi artır':'Increase target'))+`, ${this.tr?'şu an':'now'} ${this.format(shown,'°C')}`);steps.append(b);if(delta<0)steps.append(this.tempSending('target')?make('span',d.sending,'small sending'):make('span',(this.tr?'Adım ':'Step ')+this.format(this._step,'°C'),'small'));}hero.append(steps);
      const effect=this.targetEffect(v);if(effect)hero.append(make('p',effect,'small targetEffect'));
    }else if(c.capabilities.normal){
      hero.append(make('p',this.tr?'Hedef bu durumda değiştirilemez.':'The target cannot be changed in this state.','small'));
    }const heat=make('div',null,'heatingLine'+(c.heating?' active':''));heat.append(glyph('flame'),document.createTextNode(c.heating?d.heating:d.idle));hero.append(heat);main.append(hero);
    const profiles=make('div',null,'profileButtons');profiles.dataset.msgSlot='profiles';for(const k of KEYS){const b=this.action(make,t[k],'manual',{profile:k},(c.capabilities.mode_change??c.capabilities.normal)&&!(v.mode==='manual'&&c.option===k));b.className=k;b.id='profile-'+k;b.setAttribute('aria-pressed',String(c.option===k));b.setAttribute('aria-label',`${t[k]} ${this.format(v.profiles[k],'°C')}`);b.replaceChildren(glyph(k),make('span',t[k],'presetTitle'),make('b',this.format(v.profiles[k],'°C')));if(c.option===k){const mark=glyph('check');mark.classList.add('selectedMark');b.append(mark);}profiles.append(b);}
    const modes=make('section',null,'surface modeCard'),heading=make('h2',this.tr?'Çalışma modu':'Operating mode');heading.id='modeHeading';modes.dataset.msgSlot='mode';modes.append(heading);
    // Radio semantics, but only Tab + Enter/Space activate: arrow keys never write to the device.
    const group=make('div',null,'modeGroup');group.setAttribute('role','radiogroup');group.setAttribute('aria-labelledby','modeHeading');
    const options=[['schedule',this.tr?'Haftalık program':'Weekly program','calendar',{}],['manual',t.manual,'hand',{profile:c.option}]];for(const [key,label,icon,params] of options){const on=v.mode===key,b=make('button',null,'modeRow');b.id='mode-'+key;b.setAttribute('role','radio');b.setAttribute('aria-checked',String(on));b.disabled=this._busy||!(c.capabilities.mode_change??c.capabilities.normal);b.addEventListener('click',()=>{if(!on)void this.control(key,params,{slot:'mode',button:b.id});});b.append(glyph(icon),make('span',label),make('i',null,'radio'));group.append(b);}modes.append(group);if(v.mode!=='schedule'&&v.mode!=='manual')modes.append(make('p',`${t.mode}: ${this.mode(v)}`,'modeNote'));if(!c.capabilities.normal&&!c.ventilation&&!locked)modes.append(make('p',d.limits));
    modes.append(make('p',this.tr?'Manuel profil · seçerseniz haftalık program durur':'Manual profile · choosing one pauses the weekly program','modeNote profileNote'));main.append(modes,profiles);
    const vent=make('section',null,'surface ventCard');vent.dataset.msgSlot='vent';const body=make('div',null);const title=make('div',null,'ventTitle');title.append(glyph('wind'),document.createTextNode(d.ventilation));body.append(title,make('p',this.statusValue(c.ventilation)));if(c.ventilation&&typeof c.rollback_at==='string'){const date=new Date(c.rollback_at);if(!Number.isNaN(date.valueOf())){const zone=this._hass?.config?.time_zone;try{body.append(make('p',`${d.timer}: ${date.toLocaleTimeString(this._hass.language||'en',{hour:'2-digit',minute:'2-digit',...(zone?{timeZone:zone}:{})})}`));}catch(_){body.append(make('p',`${d.timer}: —`));}}}const ventButton=this.action(make,c.ventilation?d.stopVent:d.startVent,c.ventilation?'ventilation_off':'ventilation_on',{},c.ventilation?c.capabilities.ventilation_off:c.capabilities.ventilation_on,'pillAction'+(c.ventilation?' active':''));ventButton.id='ventilation';vent.append(body,ventButton);main.append(vent);
  }
  async setBoiler(value){
    // Hand-set boiler value lives in an HA number entity; nothing is sent to a device.
    const entity=this._view?.boiler_entity;if(!entity||!this._hass||this._busy)return;
    const entry=this._entry,epoch=++this._epoch,tab=this._tab;
    const current=()=>this.valid(epoch)&&this._entry===entry;
    this._busy=true;this.render();
    let ok=false;
    try{await this._hass.callService('number','set_value',{entity_id:entity,value});ok=true;}
    catch(_e){if(!current())return;this.say('error',this.tr?'Kombi değeri kaydedilemedi.':'Boiler value not saved.',{slot:'boiler',tab});}
    finally{if(current()){this._busy=false;this.render();}}
    if(ok&&current()){this.dropFeedback();if(this._view?.flow)this._view.flow.boiler_set=value;this.render();void this.poll();}
  }
  async setBoilerMode(mode){
    // 'follow' the recommendation or keep the boiler 'fixed'; stored in an HA select entity.
    const entity=this._view?.mode_entity;if(!entity||!this._hass||this._busy)return;
    const entry=this._entry,epoch=++this._epoch,tab=this._tab;
    const current=()=>this.valid(epoch)&&this._entry===entry;
    this._busy=true;this.render();
    let ok=false;
    try{await this._hass.callService('select','select_option',{entity_id:entity,option:mode});ok=true;}
    catch(_e){if(!current())return;this.say('error',this.tr?'Ayar kaydedilemedi.':'Setting not saved.',{slot:'boiler',tab});}
    finally{if(current()){this._busy=false;this.render();}}
    if(ok&&current()){this.dropFeedback();if(this._view?.flow)this._view.flow.boiler_mode=mode;this.render();void this.poll();}
  }
  heatingAdviceCard(){
    // The integration's own flow temperature result, plus the hand-set boiler value.
    const f=this._view?.flow;if(!f||!Number.isFinite(f.flow))return null;
    const tr=this.tr, make=(tag,text,cls)=>{const el=document.createElement(tag);if(text!==null)el.textContent=text;if(cls)el.className=cls;return el;};
    const section=make('section',null,'surface flowAdvice');const rows=make('div',null,'deviceRows');rows.dataset.msgSlot='boiler';
    const temp=n=>this.format(n,'°C',1),whole=n=>this.format(n,'°C',Number.isInteger(n)?0:1);
    // Temperature differences are shown in K with a sign (+1,5 K / −2,0 K).
    const diff=n=>Number.isFinite(n)?(n>0?'+':n<0?'−':'')+this.format(Math.abs(n),'K',1):'—';
    const detail=[
      this.row(make,'flame',tr?'Anlık öneri (oda düzeltmeli)':'Live recommendation',temp(f.flow)),
      this.row(make,'signal',tr?'Eğri değeri':'Curve value',temp(f.curve)),
      this.row(make,'home',tr?'Oda düzeltmesi':'Room correction',diff(f.room_correction)),
      this.row(make,'refresh',tr?'Öğrenilen kaydırma':'Learned shift',diff(f.trim)),
      this.row(make,'wind',tr?'Ortalama dış sıcaklık':'Averaged outdoor',temp(f.outdoor))];
    if(Number.isFinite(f.cold_outdoor))detail.push(this.row(make,'calendar',tr?'Son 7 günün en soğuk saati':'Coldest hour of last 7 days',temp(f.cold_outdoor)));
    detail.push(this.row(make,'info',tr?'Yoğuşma':'Condensing',f.condensing?(tr?'Beklenir':'Expected'):(tr?'Beklenmez':'Unlikely')));
    // Folded by default; the one-line explanation opens it.
    const more=()=>{const box=this.compact(make,tr?'Hesap ayrıntıları':'How it was calculated','_flowDetailsOpen');box.append(make('p',tr?'Petek suyu sıcaklığı, kombideki kalorifer suyu ayarıdır (kombiden peteklere giden su). Cosa Local kombiye yazmaz.':'The flow temperature is the heating water setting on the boiler (water sent to the radiators). Cosa Local never writes to the boiler.','small'));const inner=make('div',null,'deviceRows');inner.append(...detail);box.append(inner);return box;};
    section.append(make('h2',tr?'Petek suyu sıcaklığı':'Boiler flow temperature'));
    if(f.hand_blocked)section.append(make('p',tr?'Manuel öneri için 30–80 °C arasında geçerli bir tam sayı aralığı seçin.':'Choose a whole-degree manual range within 30–80 °C.','notice'));
    if(f.mode_uncertain)section.append(make('p',tr?'Kayıtlı mod doğrulanamadı. Otomatik yazma durduruldu. Depolamayı kontrol edip modu yeniden seçin.':'Stored mode unavailable. Automatic writes paused. Check storage and select the mode again.','notice'));
    if(f.output_blocked)section.append(make('p',tr?'Otomatik yazma durduruldu. Kombi çıkışını, birimini ve sıcaklık sınırlarını kontrol edin.':'Automatic writes paused. Check the boiler output, units and temperature limits.','notice'));
    if(f.stale)section.append(make('p',tr?'Dış hava verisi şu an yok; son hesap gösteriliyor.':'Outdoor data is missing right now; showing the last result.','small'));
    const fixed=f.boiler_mode==='fixed';
    if(this._view?.mode_entity){
      // Two toggle buttons: follow the recommendation, or keep my own value.
      // A write needs an explicit click, Enter or Space; arrow keys do nothing here.
      const seg=make('div',null,'modeSwitch');seg.setAttribute('role','group');seg.setAttribute('aria-label',tr?'Petek suyu sıcaklığı ayarı':'Boiler flow temperature setting');
      for(const [mode,label] of [['follow',tr?'Öneriyi izle':'Follow advice'],['fixed',tr?'Sabit tut':'Keep fixed']]){const on=(mode==='fixed')===fixed;const b=make('button',label);b.id='boiler-'+mode;b.setAttribute('aria-pressed',String(on));b.disabled=this._busy;
        b.addEventListener('click',()=>{if(!on||f.mode_uncertain)void this.setBoilerMode(mode);});
        seg.append(b);}
      section.append(seg);}
    if(!Number.isFinite(f.manual)){  // written automatically to a boiler entity
      if(fixed){const n=make('p',tr?'Sabit tutuluyor: kombi varlığına yazılmıyor.':'Kept fixed: nothing is written to the boiler entity.','small');section.append(n);
        if(f.adequacy==='short'){const w=make('div',tr?'Son 3 saattir kombi neredeyse hep çalıştı ama oda hedefin altında kaldı; kombi değeri bu havada yetmiyor.':'For 3 hours the boiler ran nearly all the time yet the room stayed below target; the boiler value is not enough in this weather.','notice');w.setAttribute('role','status');section.append(w);}}
      rows.append(...detail);section.append(rows);return section;}
    const set=Number.isFinite(f.boiler_set)?f.boiler_set:null,can=!!this._view?.boiler_entity&&!this._busy;
    const stepper=make('div',null,'stepper');
    for(const [label,delta] of [['−',-1],['+',1]]){const b=make('button',label);b.id=delta<0?'boiler-dec':'boiler-inc';b.setAttribute('aria-label',(delta<0?(tr?'Kombi değerini azalt':'Decrease boiler value'):(tr?'Kombi değerini artır':'Increase boiler value'))+`, ${tr?'şu an':'now'} ${set===null?'—':whole(set)}`);
      const next=(set??f.manual)+delta;b.disabled=!can||(set===null&&f.stale)||next<30||next>80;b.addEventListener('click',()=>void this.setBoiler(next));stepper.append(b);if(delta<0)stepper.append(make('span',set===null?'—':whole(set),'stepValue'));}
    if(fixed){
      const adequacy={short:tr?'Yetmiyor':'Not enough',ok:tr?'Yetiyor':'Enough',ample:tr?'Bol geliyor':'More than enough'}[f.adequacy]??(tr?'Henüz veri yok (3 saat gerekir)':'Not enough data yet (needs 3 h)');
      rows.append(this.row(make,'gear',tr?'Sabit değer':'Fixed value',stepper),
        this.row(make,'timer',tr?'Son 3 saatte bu değer':'Last 3 h this value was',adequacy));
      section.append(rows);
      if(f.adequacy==='short'){
        const n=make('div',tr?`Son 3 saattir kombi neredeyse hep çalıştı ama oda hedefin altında kaldı. ${set===null?'Bu değer':whole(set)} bu havada yetmiyor; ${Number.isFinite(f.raise_to)?whole(f.raise_to)+' değerini deneyebilirsiniz.':'üst sınırdasınız, petek vanalarını ve kombi ayarını kontrol edin.'}`:`For 3 hours the boiler ran nearly all the time yet the room stayed below target. ${set===null?'This value':whole(set)} is not enough in this weather; ${Number.isFinite(f.raise_to)?'try '+whole(f.raise_to)+'.':'you are at the upper limit, check the radiator valves and boiler setting.'}`,'notice');n.setAttribute('role','status');section.append(n);
        if(Number.isFinite(f.raise_to)){const b=make('button',tr?`Kombiyi ${whole(f.raise_to)} yaptım`:`I set the boiler to ${whole(f.raise_to)}`);b.disabled=!can;b.addEventListener('click',()=>void this.setBoiler(f.raise_to));section.append(b);}}
      detail.unshift(this.row(make,'check',tr?'Bu hava için öneri (bilgi)':'Recommendation for this weather (info)',whole(f.manual)));
      section.append(more());
      return section;}
    rows.append(this.row(make,'flame',tr?'Öneri':'Recommended',whole(f.manual)),
      this.row(make,'gear',tr?'Kombide':'On the boiler',stepper));
    section.append(rows);
    if(f.advice==='raise'||f.advice==='lower')section.append(make('div',tr?(f.advice==='raise'?`Kombiyi ${whole(f.manual)}’ye çıkarın.`:`Kombiyi ${whole(f.manual)}’ye düşürebilirsiniz.`):(f.advice==='raise'?`Raise the boiler to ${whole(f.manual)}.`:`You can lower the boiler to ${whole(f.manual)}.`),'notice'));
    if(!f.stale&&f.manual>=30&&f.manual<=80&&(set===null||f.advice)){const b=make('button',tr?`Öneriyi kombiye girdim (${whole(f.manual)})`:`I set the boiler to ${whole(f.manual)}`);b.disabled=!can;
      b.addEventListener('click',()=>{if(window.confirm(tr?`Kombide ${whole(f.manual)} ayarlı olarak kaydedilsin mi?`:`Record ${whole(f.manual)} as the boiler setting?`))void this.setBoiler(f.manual);});section.append(b);}
    section.append(more());
    return section;
  }
  // One state banner at a time on the device tab; null when the settings are writable.
  lockReason(v){const tr=this.tr,c=v?.control;
    if(!v&&this._busy)return {title:tr?'Cihaz okunuyor…':'Reading device…',body:'',action:null};
    if(!v?.available)return {title:!v?this.t.unavailable:tr?'Termostata ulaşılamıyor':'Thermostat not reachable',body:tr?'Veri gelene kadar ayarlar kilitli.':'Settings stay locked until data arrives.',action:{label:tr?'Yeniden dene':'Try again',run:()=>void this.reload()}};
    if(this.isPending(v))return null;  // the notice above all tabs explains it
    if(c&&c.capabilities?.normal!==true){
      if(v.mode==='ventilation'||c.ventilation===true)return {title:tr?'Havalandırma açık':'Ventilation is on',body:tr?'Bitince ayarlar yeniden açılır.':'Settings unlock when it ends.',action:null};
      return {title:tr?'Ayarlar kilitli':'Settings locked',body:tr?'Ayarlar yalnız Manuel ve Haftalık programda değişir.':'Settings change only in Manual and Weekly program modes.',action:null};}
    return null;}
  deviceBanner(make,v){const r=this.lockReason(v);if(!r)return null;
    const box=make('div',null,'notice deviceBanner'),text=make('div',null,'bannerText'),title=make('div',r.title,'bannerTitle');text.append(title);
    if(r.body){const body=make('p',r.body);body.id='lockReason';text.append(body);}else title.id='lockReason';box.append(text);
    if(r.action){const b=make('button',r.action.label,'pillAction');b.disabled=this._busy;b.addEventListener('click',r.action.run);box.append(b);}
    return box;}
  renderDevice(main,make,v){const d=this.d,tr=this.tr,live=v?.available===true,c=live?v.control:null;
    // 0) State banner; offline and loading show no settings or radiator water.
    const banner=this.deviceBanner(make,v);if(banner)main.append(banner);
    const grid=make('div',null,live?'split deviceGrid':'deviceGrid');let settings=null;
    if(live){
      // 1) Settings written to the thermostat.
      settings=make('section',null,'surface deviceSettings');settings.append(make('h2',tr?'Termostat ayarları':'Thermostat settings'));const srows=make('div',null,'deviceRows');srows.dataset.msgSlot='device';
      if(c){
        const detect=make('div',null,'settingValue');const toggle=this.action(make,null,'window_detection',{enabled:!c.detection},c.capabilities.normal,'toggle');toggle.id='window-detection';toggle.setAttribute('role','switch');toggle.setAttribute('aria-label',d.detection);toggle.setAttribute('aria-checked',String(c.detection));detect.append(make('span',c.detection?d.on:d.off),toggle);srows.append(this.row(make,'shield',d.detection,detect));
        const select=make('select',null);select.id='window-duration';select.setAttribute('aria-label',d.duration);for(const minutes of [15,30,45,60,75,90]){const o=make('option',`${minutes} ${d.minutes}`);o.value=String(minutes);select.append(o);}select.value=String(c.duration);select.disabled=this._busy||!c.capabilities.normal;select.addEventListener('change',()=>void this.control('window_duration',{minutes:Number(select.value)}));srows.append(this.row(make,'timer',d.duration,select));}
      srows.append(...this.pidRows(make,v));
      if(srows.childElementCount){settings.append(srows);grid.append(settings);}else settings=null;
    }
    // 3) Read-only status.
    const section=make('section',null,'surface deviceInformation');section.append(make('h2',tr?'Durum':'Status'));const rows=make('div',null,'deviceRows');
    rows.append(this.row(make,'wifi',tr?'Bağlantı':'Connection',this.connectionText(v)));
    if(c)rows.append(this.row(make,'power',d.power,Object.hasOwn(d.powerValues,c.powerSource)?d.powerValues[c.powerSource]:'—'),this.row(make,'signal',d.signal,this.format(c.rssi,'dBm',0)),
      this.row(make,'window',tr?'Açık pencere':'Open window',c.window_detected===true?(tr?'Algılandı':'Detected'):c.window_detected===false?(tr?'Algılanmadı':'Not detected'):'—'),
      this.row(make,'lock',d.child,this.lockValue(make,c.child_lock)));
    section.append(rows);grid.append(section);
    // 2) Radiator water, full width.
    if(live){const advice=this.heatingAdviceCard();if(advice)grid.append(advice);}
    main.append(grid);
    if((banner||this.isPending(v))&&settings)for(const el of settings.querySelectorAll('button:disabled,select:disabled'))el.setAttribute('aria-describedby','lockReason');
    this.renderPreferences(main,make,v);
    if(v?.last_action){
      const a=v.last_action, label=k=>KEYS.includes(k)?this.t[k]:'—';
      const info=make('section',null,'surface');
      info.append(make('h2',tr?'Son otomatik müdahale':'Last automatic action'),
        make('p',new Date(a.at*1000).toLocaleString(tr?'tr-TR':'en-GB',{timeZone:this._hass.config?.time_zone})),
        make('p',label(a.previous)+' → '+label(a.profile)),
        make('p',a.scheduled?(tr?'Haftalık program':'Weekly schedule'):(tr?'Manuel koruma':'Manual guard')),
        make('p',tr?'Cihaz doğruladı':'Confirmed by device','small'));
      main.append(info);
    }
    if(v?.health){
      const h=v.health,clock=ts=>ts?new Date(ts*1000).toLocaleString(tr?'tr-TR':'en-GB',{timeZone:this._hass.config?.time_zone}):'—';
      const info=make('section',null,'surface');
      info.append(make('h2',tr?'Bağlantı sağlığı':'Connection health'));
      const problem=h.problem==='disconnected'?(tr?'Bağlantı kesildi':'Disconnected'):(tr?'Komut doğrulanamadı':'Command unconfirmed');
      for(const [label,value] of [
        [tr?'Son bağlantı':'Last connection',clock(h.connected_at)],
        [tr?'Kesintisiz bağlantı':'Connected for',h.uptime==null?'—':Math.floor(h.uptime/60)+(tr?' dk':' min')],
        [tr?'Kesinti (son 24 saat)':'Disconnects (24 h)',String(h.disconnects)],
        [tr?'Son doğrulanan komut':'Last confirmed command',clock(h.last_confirmed_at)],
        [tr?'Yanıt süresi':'Response time',h.latency_ms==null?'—':h.latency_ms+' ms'],
        [tr?'Son sorun':'Last issue',h.problem?problem+' · '+clock(h.problem_at):'—'],
        [tr?'Alıcı / termostat yazılımı':'Receiver / thermostat firmware',(h.receiver_firmware||'—')+' / '+(h.thermostat_firmware||'—')]
      ])info.append(this.row(make,'info',label,value));
      info.append(make('p',tr?'Sayaçlar entegrasyon yüklendiğinde sıfırlanır.':'Counters reset when the integration loads.','small'));main.append(info);
    }
    // 4) Advanced, folded.
    const details=this.compact(make,tr?'Gelişmiş':'Advanced','_diagnosticsOpen'),drows=make('div',null,'deviceRows');drows.append(...this.diagnosticRows(make,v));details.append(drows,make('p',d.localNote));if(v&&!v.simulation)details.append(make('div',d.physicalWarning,'notice'));main.append(details);
  }
  renderCopy(main,make,v){const t=this.t,d=this.d;const section=this.compact(make,d.copy,'_copyOpen');const form=make('div',null,'form copyForm');const count=make('span',null,'small');const button=make('button',d.copyApply,'primary');button.addEventListener('click',()=>void this.copyDay());const update=()=>{const {source,destination}=this._copy;const n=source===destination?0:[...v.rows[source]].filter((c,i)=>c!==v.rows[destination][i]).length;count.textContent=`${t.pendingChanges}: ${n}`;button.disabled=this._busy||!n;};for(const key of ['source','destination']){const label=make('label',d[key]);const select=make('select',null);select.setAttribute('aria-label',d[key]);for(let i=0;i<7;i++){const o=make('option',t.days[i]);o.value=String(i);select.append(o);}select.value=String(this._copy[key]);select.disabled=this._busy;select.addEventListener('change',()=>{this._copy[key]=Number(select.value);update();});label.append(select);form.append(label);}const actions=make('div',null,'actions');actions.append(count,button);section.append(form,actions);main.append(section);update();}
  // Every redraw rebuilds the DOM: keep keyboard focus, list scroll and one
  // persistent live region across it (a recreated region is not announced).
  render(){const root=this.shadowRoot;
    if(!this._focusWatch){this._focusWatch=true;root.addEventListener('focusin',e=>{if(!this._rendering)this._focus=this.focusInfo(e.target);});
      root.addEventListener('focusout',e=>{if(!this._rendering&&!(e.relatedTarget&&root.contains(e.relatedTarget)))this._focus=null;});}
    if(root.activeElement)this._focus=this.focusInfo(root.activeElement);
    const scroll=[...root.querySelectorAll('.statRows')].map(e=>e.scrollTop);
    this._rendering=true;try{const next=document.createDocumentFragment();this.draw(next);this.replaceContent(next);}finally{this._rendering=false;}
    root.querySelectorAll('.statRows').forEach((e,i)=>{if(scroll[i])e.scrollTop=scroll[i];});
    const f=this._focus;if(f&&!root.activeElement){const all=[...root.querySelectorAll(FOCUSABLE)];
      const el=(f.id&&root.getElementById(f.id))||all.filter(e=>this.sig(e,true)===f.strict)[f.si]||all.filter(e=>this.sig(e,false)===f.loose)[f.li];
      if(el&&!el.disabled){this._rendering=true;try{el.focus({preventScroll:true});}finally{this._rendering=false;}}}
    this.announce();this.revealError();}
  // A list or field in use stays the same element, everything else is replaced.
  replaceContent(next){
    const root=this.shadowRoot,field=root.activeElement,keep=[this._live,this._alert];
    const twin=['SELECT','INPUT'].includes(field?.tagName)&&field.id?next.getElementById(field.id):null;
    if(twin&&redrawAround(root,next,field,twin,keep))return;
    for(const n of [...root.childNodes])if(!keep.includes(n))n.remove();
    root.append(next);
  }
  // Two persistent regions (a recreated one is not read out): failures assertively, everything else politely.
  announce(){const root=this.shadowRoot;
    if(!this._live){this._live=document.createElement('div');this._live.className='sr-only';this._live.setAttribute('role','status');this._live.setAttribute('aria-live','polite');}
    if(!this._alert){this._alert=document.createElement('div');this._alert.className='sr-only';this._alert.setAttribute('role','alert');}
    if(!this._alert.isConnected)root.prepend(this._alert);if(!this._live.isConnected)root.prepend(this._live);
    const f=this._feedback,message=root.getElementById('panelMessage')?.textContent||'',failed=this.isFailure(message);
    const polite=[f&&f.tone!=='error'&&f.tab===this._tab?f.text:'',failed?'':message,this._resync?this.m.reconnecting:''];
    const urgent=[f?.tone==='error'?f.text:'',failed?message:'',this._resyncFailed&&this.isPending(this._view)?this.m.noAnswer:''];
    for(const [region,parts] of [[this._live,polite],[this._alert,urgent]]){
      const value=parts.filter(Boolean).join(' ');if(region.textContent!==value)region.textContent=value;}}
  isFailure(text){const t=this.t;return !!text&&(text===t.error||text===t.invalid||text===t.unavailable||text.startsWith(t.partial));}
  sig(el,strict){const tag=el.tagName,base=[tag,el.className,el.getAttribute('role')||'',el.getAttribute('aria-label')||'',el.dataset?.cell??''].join('|');
    return strict?base+'|'+(tag==='SELECT'||tag==='INPUT'?'':(el.textContent||'').trim().slice(0,40)):base;}
  focusInfo(el){const all=[...this.shadowRoot.querySelectorAll(FOCUSABLE)];const strict=this.sig(el,true),loose=this.sig(el,false);
    return {id:el.id||'',strict,loose,si:all.filter(e=>this.sig(e,true)===strict).indexOf(el),li:all.filter(e=>this.sig(e,false)===loose).indexOf(el)};}
  draw(root){const t=this.t,d=this.d,m=this.m;const style=document.createElement('style');style.textContent=CSS;root.append(style);
    const make=(tag,text,cls)=>{const el=document.createElement(tag);if(text!==null)el.textContent=text;if(cls)el.className=cls;return el;};
    if(this._narrow){const header=make('div',null,'header');const menu=document.createElement('ha-menu-button');menu.hass=this._hass;menu.narrow=this._narrow;header.append(menu);root.append(header);}
    const main=make('main',null);root.append(main);const top=make('div',null,'top masthead');const titles=make('div',null);titles.append(make('h1',t.title));const right=make('div',null,'mastRight');const v=this._view;
    // Simulation is never shown as a green "Local": a warning pill and a one-line notice instead.
    const sim=v?.simulation===true||this._entries.find(e=>e.entry_id===this._entry)?.simulation===true;
    right.append(this.connectionPill(make,v,sim));top.append(titles,right);main.append(top);
    if(sim&&this.admin)main.append(make('p',d.simNotice,'notice simNotice'));
    if(!this.admin){main.append(make('p',t.denied));return;}
    const refresh=make('button',null,'refresh');refresh.id='refresh';refresh.setAttribute('aria-label',t.refresh);refresh.title=t.refresh;refresh.append(glyph('refresh'));refresh.disabled=this._busy||Boolean(this._resync);refresh.addEventListener('click',()=>void this.reload());right.append(refresh);
    if(this._entries.length>1){const label=make('label',t.choose,'entrySelector');const select=make('select',null);select.id='device-select';const names=entryLabels(this._entries,t);this._entries.forEach((e,i)=>{const o=make('option',names[i]);o.value=e.entry_id;select.append(o);});select.value=this._entry;select.disabled=this._busy||Boolean(this._tempPending||this._tempSent);select.addEventListener('change',()=>this.chooseDevice(select));label.append(select);main.append(label);}
    const tabs=make('div',null,'tabs');tabs.setAttribute('role','tablist');for(const [key,label] of [['general',d.general],['program',d.program],['statistics',this.tr?'İstatistik':'Statistics'],['device',d.deviceTab]]){const b=make('button',label);b.setAttribute('role','tab');b.id='tab-'+key;b.setAttribute('aria-controls','tabpanel');b.setAttribute('aria-selected',String(this._tab===key));b.tabIndex=this._tab===key?0:-1;b.addEventListener('click',()=>this.go(key));b.addEventListener('keydown',event=>{const order=TABS;let next;if(event.key==='ArrowRight')next=order[(order.indexOf(key)+1)%4];else if(event.key==='ArrowLeft')next=order[(order.indexOf(key)+3)%4];else if(event.key==='Home')next=order[0];else if(event.key==='End')next=order[3];if(next){event.preventDefault();this.go(next,true);}});tabs.append(b);}main.append(tabs);
    // The device tab banner already explains offline and loading states.
    const waiting=['general','device'].includes(this._tab)&&(!v?.available||!v?.control),message=waiting&&this._message===t.unavailable?'':this._message;
    const shown=message||(!v&&this._busy&&!waiting?t.loading:''),state=make('div',shown,'status'+(this.isFailure(shown)?' error':''));
    state.id='panelMessage';state.setAttribute('aria-hidden','true');main.append(state);
    const pending=this.pendingNotice(make,v);if(pending)main.append(pending);
    const panel=make('div',null,'tabPanel');panel.id='tabpanel';panel.setAttribute('role','tabpanel');panel.setAttribute('aria-labelledby','tab-'+this._tab);main.append(panel);
    if(this._tab==='device')this.renderDevice(panel,make,v);else if(this._tab==='statistics')this.renderStats(panel,make);else if(this._tab==='general')this.renderGeneral(panel,make,v);else if(v?.available)this.renderProgram(panel,make,v);else if(this._tab==='program'){
      panel.append(make('p',this.draftDirty()?(this.tr?'Taslak korunuyor. Cihaz verisi gelene kadar yazma kapalı.':'Draft retained. Writing disabled until fresh device data returns.'):(this.tr?'Cihazın güncel haftalık programı henüz alınamadı.':'Fresh device program is not available yet.'),'notice'));
      this.renderTemplates(panel,make,false);
    }
    this.placeFeedback(make,panel);
    main.append(make('div',(v?.simulation?t.simulation:(this.tr?'Yerel · Home Assistant':'Local · Home Assistant'))+(v?.version?' · v'+v.version:''),'footer'));
  }
  connectionPill(make,v,sim){
    const d=this.d,m=this.m,s=v?.status;
    const [text,cls]=this.isPending(v)&&(this._resync||s?.connected===true)?[m.waiting,' waiting']
      :sim?[d.simPill,' sim']
      :!v?(this._busy?[m.reading,' waiting']:[m.noData,' offline'])  // no answer yet says nothing about the device
      :s?.connected!==true?[d.disconnected,' offline']
      :s.live_ready!==true?[this.tr?'Veri bekleniyor':'Awaiting data',' waiting']:[d.local,''];
    const pill=make('span',null,'localStatus'+cls);pill.append(glyph('wifi'),document.createTextNode(text));return pill;
  }
  formatReadTime(){if(!this._readAt)return '—';try{return this._readAt.toLocaleTimeString(this._hass?.language||'en',{...(this._hass?.config?.time_zone?{timeZone:this._hass.config.time_zone}:{})});}catch(_){return '—';}}

  resetDraft(){this._restored=false;this._pidDraft=null;this._pidOpen=false;this._draft=null;this._base=null;this._chosen=new Set();this._undo=[];this._drag=null;this._focusSlot=0;this._rangeDays=new Set([0]);this._rangeStart=32;this._rangeEnd=70;this._copySource=0;this._copyDays=new Set([1,2,3,4]);}
  draftDirty(){return Boolean(this._draft&&this._base&&this._draft.some((r,i)=>r!==this._base[i]));}
  // The draft follows the device program until something is changed in it, and again once the device has it.
  syncDraft(){const v=this._view;if(!v?.available||!draftRowsValid(v.rows))return;
    const device=v.rows.join(''),dirty=this.draftDirty();
    if(dirty&&this._draft.join('')!==device)return;
    const changed=!this._base||this._base.join('')!==device;
    this._base=v.rows.slice();this._draft=v.rows.slice();
    if(changed){this._chosen.clear();this._undo=[];}
    if(dirty)this.rememberDraft();
  }
  rememberDraft(){
    const name='draft:'+this._entry;this._restored=false;
    if(this.draftDirty())remember(name,{user:this._hass.user.id,entry:this._entry,rows:this._draft,base:this._base});
    else forget(name);
  }
  restoreDraft(){
    this.resetDraft();
    const kept=this._entry&&recall('draft:'+this._entry);
    if(!kept||kept.user!==this._hass.user.id||!draftRowsValid(kept.rows)||!draftRowsValid(kept.base))return;
    this._draft=kept.rows;this._base=kept.base;this._restored=true;
  }
  // Only a different program on the device needs a comparison; mode, profile and temperatures do not matter.
  programChanged(v){return this.draftDirty()&&draftRowsValid(v?.rows)&&v.rows.join('')!==this._base.join('');}
  draftCount(){return this._draft&&this._base?[...this._draft.join('')].reduce((n,c,i)=>n+(c!==this._base[Math.floor(i/96)][i%96]),0):0;}
  reviewDraft(){const v=this._view;if(!v?.editable||!this._draft)return;
    const merged=rebaseRows(this._base,this._draft,v.rows);
    if(!merged){this.say('error',this.tr?'Aynı zaman dilimleri cihazda da değişmiş. Çakışmayı inceleyip taslağı yeniden oluşturun.':'Conflicting device edits. Review and recreate the draft.',{slot:'program'});this.render();return;}
    if(!window.confirm(this.tr?'Taslak güncel cihaz programıyla birleştirilsin mi? Henüz cihaza yazılmaz.':'Rebase draft on current device program? Nothing is written yet.'))return;
    this._base=v.rows.slice();this._draft=merged;this._undo=[];this._chosen.clear();this.rememberDraft();if(this._feedback?.slot==='program')this.dropFeedback();this.render();
  }
  editDraft(rows){if(!draftRowsValid(rows)||!this._draft)return;this._undo.push(this._draft.slice());if(this._undo.length>30)this._undo.shift();this._draft=rows;this._chosen.clear();this.rememberDraft();if(this._feedback?.tone==='ok')this.dropFeedback();this.render();}
  paintDraft(profile){if(!this._chosen.size||!this._draft)return;const a=[...this._draft.join('')];for(const i of this._chosen)a[i]=CODES[profile];this.editDraft(Array.from({length:7},(_,d)=>a.slice(d*96,(d+1)*96).join('')));}
  selectDays(days){this._chosen=new Set(days.flatMap(d=>Array.from({length:96},(_,i)=>d*96+i)));this.updateDraftSelection();}
  toggleDay(day){const ids=Array.from({length:96},(_,i)=>day*96+i),all=ids.every(i=>this._chosen.has(i));for(const i of ids)all?this._chosen.delete(i):this._chosen.add(i);this.updateDraftSelection();}
  updateDraftSelection(root=this.shadowRoot){for(const el of root.querySelectorAll('[data-cell]')){const active=this._chosen.has(Number(el.dataset.cell));el.classList.toggle('selected',active);el.setAttribute('aria-pressed',String(active));}
    const count=root.querySelector('.selectionCount');if(count)count.textContent=(this.tr?'Seçilen dilim: ':'Selected slots: ')+this._chosen.size;
    for(const el of root.querySelectorAll('[data-paint]'))el.disabled=!this._chosen.size||this._busy;
  }
  selectRectangle(a,b,baseline,remove){const set=new Set(baseline);for(let d=Math.min(Math.floor(a/96),Math.floor(b/96));d<=Math.max(Math.floor(a/96),Math.floor(b/96));d++)for(let i=Math.min(a%96,b%96);i<=Math.max(a%96,b%96);i++)remove?set.delete(d*96+i):set.add(d*96+i);this._chosen=set;this.updateDraftSelection();}
  wireDraftGrid(grid){
    const hit=(event)=>{const bars=[...grid.querySelectorAll('.bar')];for(let day=0;day<bars.length;day++){const r=bars[day].getBoundingClientRect();if(event.clientY>=r.top&&event.clientY<=r.bottom&&r.width>0){const slot=Math.max(0,Math.min(95,Math.floor((event.clientX-r.left)*96/r.width)));return day*96+slot;}}return null;};
    const start=drag=>{
      drag.started=true;if(!drag.finger)grid.setPointerCapture(drag.id);  // a finger is captured by itself
      this.selectRectangle(drag.a,drag.a,drag.base,drag.remove);
      const cell=grid.querySelector('[data-cell="'+drag.a+'"]'),previous=grid.querySelector('[data-cell][tabindex="0"]');
      if(previous)previous.tabIndex=-1;cell.tabIndex=0;cell.focus({preventScroll:true});this._focusSlot=drag.a;
    };
    // A finger may be about to scroll the page: it selects only after moving sideways, or with a tap.
    grid.addEventListener('pointerdown',event=>{const cell=event.target.closest('[data-cell]');if(!cell||cell.disabled||event.button!==0)return;
      const a=Number(cell.dataset.cell),finger=event.pointerType==='touch';if(!finger)event.preventDefault();
      this._drag={a,base:new Set(this._chosen),remove:this._chosen.has(a),id:event.pointerId,finger,x:event.clientX,y:event.clientY};
      if(!finger)start(this._drag);});
    grid.addEventListener('pointermove',event=>{const drag=this._drag;if(!drag||drag.id!==event.pointerId)return;
      const dx=Math.abs(event.clientX-drag.x),dy=Math.abs(event.clientY-drag.y);
      if(!drag.started){if(dx<8||dx<=dy)return;start(drag);}
      const b=hit(event);if(b!==null)this.selectRectangle(drag.a,b,drag.base,drag.remove);});
    const finish=event=>{const drag=this._drag;if(drag?.id!==event.pointerId)return;this._drag=null;
      const moved=Math.hypot(event.clientX-drag.x,event.clientY-drag.y);
      if(event.type==='pointerup'&&!drag.started&&moved<8)start(drag);
      // The browser took over to scroll: nothing was meant to be selected.
      if(event.type==='pointercancel'&&drag.finger&&drag.started){this._chosen=new Set(drag.base);this.updateDraftSelection();}};
    grid.addEventListener('pointerup',finish);grid.addEventListener('pointercancel',finish);grid.addEventListener('lostpointercapture',finish);
    grid.addEventListener('keydown',event=>{const cell=event.target.closest('[data-cell]');if(!cell||cell.disabled)return;const i=Number(cell.dataset.cell);let next=i;
      if(event.key==='ArrowLeft')next=Math.max(0,i-1);else if(event.key==='ArrowRight')next=Math.min(671,i+1);else if(event.key==='ArrowUp')next=Math.max(0,i-96);else if(event.key==='ArrowDown')next=Math.min(671,i+96);else return;
      event.preventDefault();cell.tabIndex=-1;this._focusSlot=next;const n=grid.querySelector('[data-cell="'+next+'"]');if(n){n.tabIndex=0;n.focus();}
    });
  }
  canSave(){return !this._busy&&this.admin&&this._view?.editable===true&&this.draftDirty()&&draftRowsValid(this._draft)&&!this.programChanged(this._view);}
  async saveDraft(){
    if(!this.canSave()||!window.confirm(this.m.saveQuestion(this.draftCount())))return;
    // A temperature still waiting for its debounce goes first, so it is not lost.
    const waiting=this._tempPending;
    if(waiting){clearTimeout(waiting.timer);if(!await this.flushTemp(waiting)||!this.canSave())return;}
    const v=this._view,rows=this._draft.slice(),program=rows.join('');
    await this.run({type:'cosa_local/program/draft',revision:v.program_revision??v.revision,rows},
      {operation:'program',slot:'program',okText:this.m.saved,sameText:this.m.sameProgram,quiet:true,
        wanted:view=>view.rows.join('')===program});
  }
  saving(){return this._feedback?.tone==='busy'&&this._feedback.operation==='program';}
  selectControl(make,label,values,current,onChange,id=''){const select=make('select',null);if(id)select.id=id;select.setAttribute('aria-label',label);
    for(const [value,caption] of values){const o=make('option',caption);o.value=String(value);select.append(o);}select.value=String(current);select.disabled=this._busy;select.addEventListener('change',()=>onChange(select.value));return select;}
  renderProfileLegend(section,make,v){const c=v?.control,t=this.t,tr=this.tr;if(!c||!v.available)return;
    // The colours of the grid mean nothing without their temperatures, so they sit right above it.
    const legend=make('div',null,'profileLegend');for(const k of KEYS){const b=make('button',null,'legendChip '+k);b.id='legend-'+k;b.append(make('i',null,'dot'),make('span',t[k]),make('b',this.format(this.shownTemp('profile:'+k,v.profiles[k]),'°C')));b.setAttribute('aria-expanded',String(this._tempEdit===k));b.setAttribute('aria-label',(tr?`${this.d.profileTemp[k]} ${this.format(v.profiles[k],'°C')}, düzenlemek için açın`:`${this.d.profileTemp[k]} ${this.format(v.profiles[k],'°C')}, open to edit`));b.addEventListener('click',()=>{this._tempEdit=this._tempEdit===k?null:k;this.render();});legend.append(b);}section.append(legend);
    if(KEYS.includes(this._tempEdit)){const k=this._tempEdit,box=make('div',null,'legendEditor '+k);box.dataset.msgSlot='legend';box.append(make('div',this.d.profileTemp[k],'label'),this.stepper(make,v,k),make('p',tr?'Programda bu rengi kullanan tüm saatler değişir.':'Every slot using this colour changes.','small'));section.append(box);}}
  // Panel-only preference, on the device tab (used by the dial on the overview tab).
  renderPreferences(main,make,v){const tr=this.tr,box=make('section',null,'surface panelSettings'),s=make('div',null,'panelPrefs deviceRows');box.append(make('h2',tr?'Panel ayarı':'Panel setting'));
    s.append(this.row(make,'gear',tr?'Kadran adımı':'Dial increment',this.selectControl(make,tr?'Kadran adımı':'Dial increment',[[.1,this.format(.1,'°C')],[.2,this.format(.2,'°C')]],this._step,x=>{this._step=Number(x);this.render();},'dial-step')));
    s.append(make('p',tr?'Yalnız bu panelde geçerli; cihaza yazılmaz.':'This panel only; not written to the device.','small'));box.append(s);main.append(box);}
  // Heating band (PID window): text plus "Change"; the editor opens as a full-width block below the row.
  pidRows(make,v){const tr=this.tr,pid=v?.pid,label=tr?'Isıtma aralığı':'Heating band';
    const low=pid?.pidWindowLow,high=pid?.pidWindowHigh;
    if(!pid||!Number.isFinite(low)||!Number.isFinite(high))return [];
    const num=x=>this.format(x,'',1),text=`−${num(low)} / +${num(high)} °C`;
    const onGrid=x=>x>=.1-1e-9&&x<=1+1e-9&&Math.abs(x*10-Math.round(x*10))<1e-6;
    // Off the 0.1-1.0 grid (set elsewhere): show it, do not offer a write that would be refused.
    if(!onGrid(low)||!onGrid(high)){const box=make('div',null,'lockValue');box.append(make('span',text),make('span',tr?'Buradan değiştirilemez':'Not editable here','lockHint'));return [this.row(make,'gear',label,box)];}
    const device={low:Math.round(low*10)/10,high:Math.round(high*10)/10};
    if(this._pidDraft&&this._pidDraft.low===device.low&&this._pidDraft.high===device.high)this._pidDraft=null;
    const conflict=this._pidDraft&&(this._pidDraft.base.low!==device.low||this._pidDraft.base.high!==device.high);
    const writable=v?.available===true&&v?.control?.capabilities?.normal===true&&v?.status?.pending_write!==true;
    if(!writable)this._pidOpen=false;
    const draft=this._pidDraft||device,changed=!!this._pidDraft,open=this._pidOpen===true;
    const value=make('div',null,'settingValue'),edit=make('button',tr?'Değiştir':'Change','pillAction compactAction');edit.id='pid-edit';
    edit.disabled=this._busy||!writable;edit.setAttribute('aria-expanded',String(open));edit.setAttribute('aria-controls','pidEditor');
    edit.addEventListener('click',()=>{this._pidOpen=!open;if(open)this._pidDraft=null;this.render();});
    value.append(make('span',text),edit);const out=[this.row(make,'gear',label,value)];
    if(!open)return out;
    const editor=make('div',null,'pidEditor');editor.id='pidEditor';const fields=make('div',null,'pidGrid');
    for(const [key,caption] of [['low',tr?'Başlasın: hedefin altında':'Start: below target'],['high',tr?'Dursun: hedefin üstünde':'Stop: above target']]){
      // Arrow keys fire change on a closed select: only the draft changes, nothing is written.
      const wrap=make('label',null),sel=make('select',null);sel.id='pid-'+key;sel.setAttribute('aria-label',caption);
      for(let i=1;i<=10;i++){const o=make('option',this.format(i/10,'°C',1));o.value=String(i/10);sel.append(o);}
      sel.value=String(draft[key]);sel.disabled=this._busy;
      sel.addEventListener('change',()=>{this._pidDraft={...draft,base:draft.base||device,[key]:Number(sel.value)};this.render();});
      wrap.append(make('span',caption),sel);fields.append(wrap);}
    editor.append(fields,make('p',tr?'Dar aralık odayı sabit tutar ama kombi sık çalışır.':'A narrow band keeps the room steady but the boiler runs more often.','small'));
    const actions=make('div',null,'actions'),cancel=make('button',tr?'Vazgeç':'Cancel','pillAction'),save=make('button',tr?'Kaydet':'Save','primary');cancel.id='pid-cancel';save.id='pid-save';
    cancel.disabled=this._busy;cancel.addEventListener('click',()=>{this._pidDraft=null;this._pidOpen=false;this.render();});
    if(conflict)editor.append(make('p',tr?'Cihazdaki aralık değişti. Vazgeçip güncel değerlerle yeniden düzenleyin.':'Device settings changed. Cancel and edit the current values.','notice'));
    save.disabled=this._busy||!changed||!!conflict;
    save.addEventListener('click',()=>{const next=this._pidDraft;if(!next)return;this._pidOpen=false;
      void this.control('pid_window',{low:next.low,high:next.high},{okText:tr?`Isıtma aralığı kaydedildi: −${num(next.low)} / +${num(next.high)} °C`:`Heating band saved: −${num(next.low)} / +${num(next.high)} °C`});});
    actions.append(cancel,save);editor.append(actions);out.push(editor);return out;}
  statisticsKey(){return JSON.stringify([this._entry,this._statsDays,this._tolerance,
    this._statsDays==='custom'?this._range.start:null,this._statsDays==='custom'?this._range.end:null]);}
  async readStats(){
    if(!this.admin||!this._entry||this._tab!=='statistics')return;
    const epoch=this._epoch,entry=this._entry,days=this._statsDays,tolerance=this._tolerance,range=this._range;
    const previous=this._statsRequest;
    if(previous&&previous.epoch===epoch&&previous.entry===entry&&previous.days===days&&
       previous.tolerance===tolerance&&previous.range===range)return;
    // An earlier device or date range may still be waiting for a WebSocket response.
    const key=this.statisticsKey(),request={epoch,entry,days,tolerance,range};
    this._statsRequest=request;
    this.render();
    const current=()=>this._statsRequest===request&&this.valid(epoch)&&key===this.statisticsKey();
    try{
      const r=await this.readWS({type:'cosa_local/statistics',entry_id:entry,days,tolerance,...(days==='custom'?range:{})});
      if(current()){this._stats=r;this._statsKey=key;this._statsAt=Date.now();}
    }catch(_){
      if(current()){this._stats={available:false};this._statsKey=key;this._statsAt=Date.now();}
    }finally{
      if(this._statsRequest===request){
        this._statsRequest=null;
        if(this.isConnected&&this._tab==='statistics')this.render();
      }
    }
  }
  renderStats(main,make){
    const tr=this.tr,r=this._statsKey===this.statisticsKey()?this._stats:null,choose=make('div',null,'draftChips');for(const [days,label] of [[1,tr?'Bugün':'Today'],['yesterday',tr?'Dün':'Yesterday'],[7,tr?'7 gün':'7 days'],['month',tr?'Bu ay':'This month'],['previous',tr?'Geçen ay':'Last month'],[30,tr?'30 gün':'30 days'],[365,tr?'365 gün':'365 days']]){
      const b=make('button',label);b.id='stats-'+days;b.setAttribute('aria-pressed',String(this._statsDays===days));b.addEventListener('click',()=>{this._statsDays=days;this._statsAt=0;this.render();void this.readStats();});choose.append(b);}
    const refresh=make('button',null,'refresh statsRefresh');refresh.id='stats-refresh';refresh.append(glyph('refresh'));refresh.setAttribute('aria-label',tr?'İstatistikleri yenile':'Refresh statistics');refresh.title=tr?'Yenile':'Refresh';refresh.disabled=Boolean(this._statsRequest);refresh.addEventListener('click',()=>void this.readStats());choose.append(refresh);main.append(choose);
    const dates=this.compact(make,tr?'Özel tarih aralığı':'Custom date range','_datesOpen');
    const fields=make('div',null,'draftChips');
    for(const key of ['start','end']){
      const label=make('label',key==='start'?(tr?'Başlangıç':'Start'):(tr?'Bitiş':'End'));
      const input=make('input',null);input.type='date';input.id='stats-'+key;input.value=this._dates[key]||'';
      input.addEventListener('input',()=>{this._dates[key]=input.value;});label.append(input);fields.append(label);
    }
    const apply=make('button',tr?'Göster':'Show');apply.id='stats-custom';
    apply.addEventListener('click',()=>{
      const {start,end}=this._dates,span=(Date.parse(end)-Date.parse(start))/86400000;
      const today=new Intl.DateTimeFormat('sv-SE',{timeZone:this._hass.config?.time_zone}).format(new Date());
      if(!Number.isFinite(span)||span<0||span>=367||end>today){
        window.alert(tr?'Geçmişten en fazla 367 gün seçin.':'Select up to 367 days through today.');return;
      }
      this._range={start,end};this._statsDays='custom';this._statsAt=0;this.render();void this.readStats();
    });
    fields.append(apply);dates.append(fields);main.append(dates);
    if(this._statsDays==='custom')main.append(make('p',this._range.start+' – '+this._range.end,'small'));
    if(r?.available&&this._statsRequest){const note=make('p',tr?'Güncelleniyor…':'Updating…','notice');note.setAttribute('role','status');main.append(note);}
    if(!r?.available){
      if(r?.simulation){main.append(make('p',tr?'Simülasyon geçmişi gerçek istatistik değildir.':'Simulation is not real statistics.','notice'));return;}
      if(!r){
        const wait=make('div',null,'skeletonBox');wait.setAttribute('role','status');wait.setAttribute('aria-busy','true');
        wait.setAttribute('aria-label',tr?'Yerel kayıtlar okunuyor…':'Reading local records…');
        for(let n=0;n<3;n++)wait.append(make('div',null,'skeleton'));
        main.append(wait,make('p',tr?'Yerel kayıtlar okunuyor…':'Reading local records…','notice'));return;
      }
      const fail=make('p',tr?'Yerel istatistik verisi henüz alınamadı.':'Local statistics unavailable.','notice');fail.setAttribute('role','alert');
      const retry=make('button',tr?'Yeniden dene':'Retry');retry.id='stats-retry';
      retry.addEventListener('click',()=>{this._stats=null;this._statsAt=0;this.render();void this.readStats();});
      main.append(fail,retry);return;
    }
    const dur=x=>typeof x==='number'&&Number.isFinite(x)?Math.floor(x/3600)+(tr?' sa ':' h ')+Math.floor(x%3600/60)+(tr?' dk':' min'):'—',pct=x=>typeof x==='number'&&Number.isFinite(x)?(tr?'%'+String(this.format(x*100,'',0)).trim():this.format(x*100,'%',0)):'—',tol=this.format(this._tolerance,'°C');
    // 1. What a homeowner asks first: how long did the boiler run?
    const hero=make('section',null,'surface statHero');hero.append(make('div',tr?'Isıtma talebi süresi':'Heating demand duration','label'),make('div',dur(r.heat),'statVal'),
      make('p',tr?`Sürenin ${pct(r.ratio)} kadarı · ${this.format(r.starts,'',0)} kez ısı talebi başladı`:`${pct(r.ratio)} of the time · started ${this.format(r.starts,'',0)} times`));main.append(hero);
    if(typeof r.coverage==='number'&&r.coverage<.9)main.append(make('p',tr?`Bu dönemin ${pct(r.coverage)} kadarı kayıtlı; eksik süreler hesaba katılmadı.`:`${pct(r.coverage)} of this period is recorded; missing time is not counted.`,'notice'));
    if(r.recording===false)main.append(make('p',tr?'İstatistik kaydı kapalı.':'Recording is disabled.','notice'));
    if(r.comparison){
      const period=this._statsDays===1?(tr?'Dün':'Yesterday'):(tr?'Geçen ay':'Previous month');
      hero.append(make('p',period+' · '+dur(r.comparison.heat)+' · '+(tr?'Kayıt kapsamı ':'Coverage ')+pct(r.comparison.coverage),'small'));
    }
    // 2. Per-day run time with room / target on the same row
    const chart=make('section',null,'surface');chart.append(make('h2',tr?'Döneme göre ısıtma talebi':'Heating demand by period'));const series=Array.isArray(r.series)?r.series.filter(x=>x&&typeof x.label==='string'&&Number.isFinite(x.seconds)&&x.valid>0):[],max=Math.max(1,...series.map(x=>x.seconds));const list=make('div',null,'statRows');
    for(const x of series){const line=make('div',null,'statRow'),b=make('div',null,'statBar'),i=make('i',null),val=make('span',null,'statRowVal');i.style.width=(100*Math.max(0,Math.min(1,x.seconds/max)))+'%';b.append(i);val.append(make('b',dur(x.seconds)),make('small',this.format(x.room,'°C')+' / '+this.format(x.target,'°C')));line.append(make('span',x.label),b,val);list.append(line);}
    if(!series.length)list.append(make('p',tr?'Bu dönem için kayıt yok.':'No records for this period.','small'));
    chart.append(list,make('p',tr?'Sağdaki küçük değerler: ortalama oda / hedef.':'Small values: mean room / target.','small'));main.append(chart);
    // 3. Comfort in one sentence
    const comfort=make('section',null,'surface');comfort.append(make('h2',tr?'Konfor':'Comfort'),make('div',pct(r.comfort),'statVal'),
      make('p',tr?`Sürenin ${pct(r.comfort)} kadarında oda hedefe ±${tol} yakındı.`:`For ${pct(r.comfort)} of the time the room was within ±${tol} of target.`),
      this.row(make,'home',tr?'Ortalama oda / hedef':'Mean room / target',this.format(r.room,'°C')+' / '+this.format(r.target,'°C')));main.append(comfort);
    // 4. Estimated efficiency and savings (docs/verim-ve-tasarruf.md)
    this.renderEfficiency(main,make,r.efficiency);
    // 5. Technical numbers folded
    const more=this.compact(make,tr?'Ayrıntılar':'Details','_statsMoreOpen');
    for(const [label,val] of [[tr?'Hedefin altında kalma':'Below target',this.format(r.cold,tr?'°C·sa':'°C·h',2)],[tr?'Hedefin üstüne çıkma':'Above target',this.format(r.hot,tr?'°C·sa':'°C·h',2)],[tr?'Ortalama sapma':'Mean deviation',this.format(r.mae,'°C',2)],[tr?'Ortalama ısıtma talebi süresi':'Mean demand cycle',dur(r.cycle)],[tr?'Kayıtlı süre':'Recorded time',pct(r.coverage)+' · '+dur(r.valid)]])more.append(this.row(make,'info',label,val));
    more.append(make('p',tr?'Dışarıda, havalandırma ve kaydı olmayan süreler konfor hesabına katılmaz.':'Away, ventilation and unrecorded time are left out of comfort.','small'));main.append(more);
    main.append(make('p',tr?'Süre, termostatın ısı talebini gösterir. Brülör süresi ve gaz tüketimi ayrıca ölçülmelidir.':'Duration measures thermostat demand. Burner time and gas use require separate measurements.','small'));
    const storage=this.compact(make,tr?'Geçmişi yönet':'Manage history','_storageOpen');
    if(Number.isFinite(r.size_bytes))storage.append(make('p',(tr?'İstatistik dosyası · ':'Statistics file · ')+String(this.format(r.size_bytes/1024,'',1)).trim()+' KiB','small'));
    const download=make('button',tr?'CSV indir':'Download CSV');download.id='stats-csv';download.disabled=!series.length||Boolean(this._statsRequest);
    download.addEventListener('click',()=>{
      if(this._statsRequest||this._stats!==r||this._statsKey!==this.statisticsKey())return;
      const rows=[['period','demand_seconds','observed_seconds','room_c','target_c'],...series.map(x=>[x.label,x.seconds,x.valid,x.room,x.target])];
      const url=URL.createObjectURL(new Blob([rows.map(row=>row.join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}));
      const a=document.createElement('a');a.href=url;a.download='cosa-'+this._statsDays+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
    });
    const clear=make('button',tr?'İstatistikleri sil':'Clear statistics');clear.id='stats-clear';clear.disabled=this._busy||Boolean(this._statsRequest);
    clear.addEventListener('click',async()=>{
      if(!window.confirm(tr?'Bu cihazın tüm dönemlerine ait istatistikleri silinsin mi? Bu işlem geri alınamaz. Petek suyu öğrenme verisi korunur.':'Permanently erase statistics for every period of this entry? Radiator learning data is kept.'))return;
      const entry=this._entry,epoch=++this._epoch;this._busy=true;this.render();
      try{await this._hass.callWS({type:'cosa_local/statistics/clear',entry_id:entry,confirm:true});
        if(this.valid(epoch)){this._stats=null;this._statsAt=0;await this.readStats();}
      }catch(_){if(this.valid(epoch))window.alert(tr?'İstatistikler silinemedi.':'Could not clear statistics.');}
      finally{if(this.valid(epoch)){this._busy=false;this.render();}}
    });
    storage.append(download,clear);main.append(storage);
  }
  renderEfficiency(main,make,e){
    const tr=this.tr,num=x=>typeof x==='number'&&Number.isFinite(x),p1=x=>num(x)?(tr?'%'+String(this.format(x,'',1)).trim():this.format(x,'%',1)):'—';
    const box=make('section',null,'surface');box.id='stats-efficiency';box.append(make('h2',tr?'Verim ve tasarruf (tahmini)':'Efficiency and savings (estimate)'));
    if(!e?.available){box.append(make('p',e?.reason==='outdoor_history'?(tr?'Tahmin için en az 12 saatlik dış sıcaklık kaydı gerekiyor.':'At least 12 hours of outdoor temperature records are needed.'):(tr?'Bu dönem için tahmin yapılamadı.':'No estimate for this period.'),'small'));main.append(box);return;}
    if(e.preliminary)box.append(make('p',tr?`Ön tahmin: yalnızca ${this.format(e.hours,'sa',0)} dış sıcaklık kaydına dayanıyor. 3 gün dolduğunda daha güvenilir olur.`:`Preliminary: based on only ${this.format(e.hours,'h',0)} of outdoor records. It becomes more reliable after 3 days.`,'small'));
    const f=e.flow||{};
    if(num(f.saving)){const v=make('div',p1(f.saving),'statVal');box.append(v,make('p',tr?`Petek suyunu öneriye göre ayarlamak, kombideki şimdiki değere göre gazın yaklaşık ${p1(f.saving)} kadarını kazandırır (yoğuşma verimi ${p1(f.efficiency_now)} → ${p1(f.efficiency_recommended)}).`:`Following the recommended flow would save about ${p1(f.saving)} gas against the current boiler setting (condensing efficiency ${p1(f.efficiency_now)} → ${p1(f.efficiency_recommended)}).`));}
    else if(num(f.efficiency_recommended))box.append(this.row(make,'info',tr?'Öneriyle kombi verimi':'Boiler efficiency on the recommendation',p1(f.efficiency_recommended)));
    box.append(this.row(make,'home',tr?'Odayı 1 °C düşürmek':'Room 1 °C cooler',p1(e.per_kelvin)+(tr?' daha az ısı':' less heat')));
    if(num(e.schedule))box.append(this.row(make,'schedule',tr?'Programın kazancı (sürekli konfora göre)':'Schedule saving (vs. comfort all day)',p1(e.schedule)));
    if(num(e.cycling_loss))box.append(this.row(make,'info',tr?'Aç/kapa kaybı (en az)':'On/off cycling loss (at least)',p1(e.cycling_loss)+(tr?' verim':' efficiency')));
    const detail=this.compact(make,tr?'Nasıl hesaplandı?':'How is this calculated?','_effMoreOpen');
    detail.append(this.row(make,'info',tr?'Dış sıcaklık kaydı / ortalaması':'Outdoor record / mean',this.format(e.hours,tr?'sa':'h',0)+' · '+this.format(e.outdoor,'°C')),
      this.row(make,'info',tr?'Bedava ısı (güneş, insan, cihaz)':'Free heat (sun, people, appliances)',this.format(e.gains,'K')+' · '+(e.gains_source==='measured'?(tr?'bu evden ölçüldü':'measured in this home'):(tr?'varsayılan (ASHRAE)':'assumed (ASHRAE)'))),
      this.row(make,'info',tr?'Derece-saat':'Degree-hours',this.format(e.degree_hours,tr?'K·sa':'K·h',0)));
    if(e.signature)detail.append(this.row(make,'info',tr?'Enerji imzası (PRISM)':'Energy signature (PRISM)',(tr?'eğim ':'slope ')+this.format(e.signature.slope*100,'%/K',1)+' · R² '+this.format(e.signature.r2,'',2)+' · '+this.format(e.signature.days,tr?'gün':'days',0)));
    detail.append(make('p',tr?'Isı ihtiyacı derece-saat yöntemiyle (oda − bedava ısı − dış sıcaklık), kombi verimi doğalgaz yanma hesabıyla (baca gazı dönüş suyundan 5 K sıcak, BRE ile doğrulandı), aç/kapa kaybı Orr vd. 2009 ölçümleriyle hesaplanır. Verim üst ısıl değere göredir. Sayaç ölçümü değildir; kaynaklar ve formüller belgede.':'Heat need by degree-hours (room − free heat − outdoor), boiler efficiency from natural-gas combustion (flue 5 K above return, checked against BRE), cycling loss from Orr et al. 2009. Gross (HHV) efficiency. Not metered gas; sources and formulas in the docs.','small'));
    box.append(detail);main.append(box);
  }
  renderTemplates(main,make,editable,fold=editable){
    const t=this.t,tr=this.tr,section=make('section',null,'surface'),grid=make('div',null,'templateGrid');
    section.append(make('h2',tr?'Hazır programlar':'Templates'));
    const options=[
      ['office',tr?'Mesai düzeni':'Office',tr?'08.00–17.30 dışarıda · Akşam evde':'08:00–17:30 away · Home in the evening','away'],
      ['remote',tr?'Evden çalışma':'Remote work',tr?'06.30–23.00 evde · Gece uyku':'06:30–23:00 home · Sleep at night','home'],
      ['early',tr?'Erken mesai':'Early shift',tr?'06.30–15.30 dışarıda · 22.00 uyku':'06:30–15:30 away · Sleep at 22:00','away'],
      ['evening',tr?'Akşam mesaisi':'Evening shift',tr?'13.00–22.00 dışarıda · Gece evde':'13:00–22:00 away · Home late','sleep']
    ];
    for(const [key,label,description,icon] of options){
      const b=make('button',null,'template');b.type='button';b.id='template-'+key;b.dataset.template=key;b.setAttribute('aria-label',label);b.disabled=!editable;
      b.append(glyph(icon),make('b',label),make('p',description));
      const rows=templateRows(key);
      for(const [day,caption] of [[0,tr?'Hafta içi':'Weekdays'],[5,tr?'Hafta sonu':'Weekend']]){
        b.append(make('span',caption,'miniLabel'));
        const bar=make('div',null,'miniBar');
        const segments=runs(rows[day]);
        bar.setAttribute('role','img');
        bar.setAttribute('aria-label',caption+': '+segments.map(run=>timeLabel(run.start)+'–'+timeLabel(run.end)+' '+t[run.profile]).join(', '));
        for(const run of segments){const seg=make('span',null,run.profile);seg.style.flexGrow=String(run.end-run.start);seg.title=timeLabel(run.start)+'–'+timeLabel(run.end)+' · '+t[run.profile];bar.append(seg);}
        const axis=make('div',null,'miniAxis');for(const tick of ['00','12','24'])axis.append(make('span',tick));b.append(bar,axis);
      }
      b.addEventListener('click',()=>{const v=this._view;if(!this.admin||this._busy||!v?.available||v.editable!==true||!draftRowsValid(v.rows)||!this._draft)return;this.editDraft(rows);});
      grid.append(b);
    }
    section.append(grid);
    const legend=make('div',null,'templateLegend');for(const key of KEYS){const label=make('span',null,key);label.append(make('i',null,'dot'),document.createTextNode(t[key]));legend.append(label);}section.append(legend);
    section.append(make('p',fold?(tr?'Şablonlar yalnız taslağa uygulanır. Profil sıcaklıkları değişmez; cihaza yazmak için Kaydet gerekir.':'Templates modify the draft only. Profile temperatures remain unchanged; Save is required to write.'):(tr?'Önizleme açık. Cihazın güncel programı ve yazma izni hazır olduğunda şablonlar uygulanabilir.':'Preview only. Templates can be applied when fresh program data and editing permission are available.'),'templateHelp'));
    if(fold){const box=this.compact(make,tr?'Hazır programlar':'Templates','_templatesOpen');section.firstChild.remove();box.append(section);main.append(box);}
    else main.append(section);
  }
  renderProgram(main,make,v){
    const t=this.t,d=this.d,tr=this.tr;this.syncDraft();const valid=draftRowsValid(v.rows),editable=valid&&v.editable===true&&!this._busy;const rows=this.draftDirty()?this._draft:valid?(this._draft||v.rows):v.rows;
    const section=make('section',null,'surface programCard');main.append(section);section.append(make('h2',t.heading));const next=nextTransition(v.rows,this._hass?.config?.time_zone);section.append(make('p',next?(tr?'Sonraki değişim: ':'Next change: ')+d.shortDays[next.day]+' '+timeLabel(next.slot)+' · '+t[next.profile]:t.noAuto));if(this._restored&&this.draftDirty())section.append(make('p',this.m.restored,'notice restoredNote'));this.renderProfileLegend(section,make,v);
    const grid=make('div',null,'timeline draftGrid');grid.append(make('span',null));const axis=make('div',null,'axis');for(const h of [0,4,8,12,16,20,24])axis.append(make('span',String(h).padStart(2,'0')));grid.append(axis);
    for(let day=0;day<7;day++){const label=make('button',d.shortDays[day],'day');label.id='grid-day-'+day;label.title=t.days[day];label.setAttribute('aria-label',t.days[day]);label.disabled=!editable;label.addEventListener('click',()=>this.toggleDay(day));grid.append(label);const bar=make('div',null,'bar');bar.setAttribute('role','group');bar.setAttribute('aria-label',t.days[day]);
      for(let slot=0;slot<96;slot++){const i=day*96+slot,key=PROFILES[rows[day][slot]]||'unknown',cell=make('button',null,'cell segment '+key+(this._base&&rows[day][slot]!==this._base[day][slot]?' changed':''));cell.dataset.cell=String(i);cell.dataset.slots='1';cell.title=t.days[day]+' '+timeLabel(slot)+'–'+timeLabel(slot+1)+' · '+t[key];cell.setAttribute('aria-label',cell.title);cell.tabIndex=i===this._focusSlot?0:-1;cell.disabled=!editable;cell.addEventListener('click',event=>{if(event.detail!==0)return;this._chosen.has(i)?this._chosen.delete(i):this._chosen.add(i);this.updateDraftSelection();});bar.append(cell);}grid.append(bar);}
    section.append(grid,make('p',tr?'Telefonda kareler dokunmaya kapalıdır; gün adına dokunun ya da aralığı aşağıdan seçin.':'On phones the cells do not respond to touch; tap a day name or choose a range below.','small touchHint'));this.wireDraftGrid(grid);
    const paint=make('div',null,'draftActions draftPaint');for(const key of KEYS){const b=make('button',null,key);b.id='paint-'+key;b.dataset.paint=key;b.append(make('i',null,'dot'),document.createTextNode(t[key]));b.disabled=!editable||!this._chosen.size;b.addEventListener('click',()=>this.paintDraft(key));paint.append(b);}section.append(paint,make('p','','draftMeta selectionCount'));
    const quick=make('div',null,'draftActions');for(const [id,label,fn] of [['quick-weekdays',tr?'Hafta içi':'Weekdays',()=>this.selectDays([0,1,2,3,4])],['quick-weekend',tr?'Hafta sonu':'Weekend',()=>this.selectDays([5,6])],['quick-clear',tr?'Seçimi temizle':'Clear selection',()=>this.selectDays([])]]){const b=make('button',label);b.id=id;b.disabled=!editable;b.addEventListener('click',fn);quick.append(b);}
    const undo=make('button',tr?'Geri al':'Undo');undo.id='draft-undo';undo.disabled=!editable||!this._undo.length;undo.addEventListener('click',()=>{this._draft=this._undo.pop();this._chosen.clear();this.rememberDraft();this.render();});quick.append(undo);section.append(quick);
    const save=make('div',null,'draftActions saveBar');save.dataset.msgSlot='program';save.append(make('span',t.pendingChanges+': '+this.draftCount(),'small'));const discard=make('button',tr?'Vazgeç':'Discard');discard.id='draft-discard';discard.disabled=this._busy||!this.draftDirty();discard.addEventListener('click',()=>{if(window.confirm(tr?'Taslak silinsin mi?':'Discard draft?')){this.resetDraft();this.syncDraft();this.rememberDraft();this.render();}});save.append(discard);
    const commit=make('button',this.saving()?this.m.saving:tr?'Kaydet':'Save','primary');commit.id='draft-save';if(this.saving())commit.setAttribute('aria-busy','true');commit.disabled=!editable||!this.canSave();commit.addEventListener('click',()=>void this.saveDraft());save.append(commit);section.append(save);
    if(this.programChanged(v)){section.append(make('p',this.m.programChanged,'notice'));const b=make('button',tr?'Güncel programla karşılaştır':'Review against current program');b.disabled=!editable;b.addEventListener('click',()=>this.reviewDraft());section.append(b);}
    if(!(valid&&v.editable===true))section.append(make('p',this.lockText(v),'notice'));
    section.append(make('p',tr?'Her kare 15 dakika. Değişiklikler Kaydet’e basınca cihaza gider.':'Each cell is 15 minutes. Changes reach the device when you press Save.','programFoot'));main.append(make('p',t.last+': '+this.formatReadTime()+' · '+t.mode+': '+this.mode(v),'programMeta'));this.updateDraftSelection(main);
    const writable=valid&&v.editable===true;  // busy only disables, it does not change the layout
    if(!writable){for(const b of paint.querySelectorAll('button'))b.disabled=true;this.renderTemplates(main,make,false);return;}
    const dayChips=(container,set,exclude,prefix)=>{const wrap=make('div',null,'draftChips');for(let day=0;day<7;day++){const b=make('button',d.shortDays[day]);b.id=prefix+day;b.disabled=day===exclude;b.setAttribute('aria-pressed',String(set.has(day)&&day!==exclude));b.addEventListener('click',()=>{set.has(day)?set.delete(day):set.add(day);b.setAttribute('aria-pressed',String(set.has(day)));});wrap.append(b);}container.append(wrap);};
    const narrow=window.matchMedia?.('(max-width:650px)').matches;if(narrow&&this._editorTouched!==true)this._editorOpen=true;
    const range=this.compact(make,tr?'Aralık seç · Mobil ve hassas seçim':'Select range · Mobile and precise','_editorOpen');range.addEventListener('toggle',()=>{this._editorTouched=true;});dayChips(range,this._rangeDays,undefined,'range-day-');const form=make('div',null,'form');
    for(const [key,label,values] of [['_rangeStart',t.start,Array.from({length:96},(_,i)=>[i,timeLabel(i)])],['_rangeEnd',t.end,Array.from({length:96},(_,i)=>[i+1,timeLabel(i+1)])]]){const l=make('label',label);l.append(this.selectControl(make,label,values,this[key],x=>{this[key]=Number(x);},key==='_rangeStart'?'range-start':'range-end'));form.append(l);}range.append(form);const rb=make('button',tr?'Aralığı seç':'Select range','primary');rb.id='range-select';rb.addEventListener('click',()=>{if(this._rangeStart>=this._rangeEnd||!this._rangeDays.size){this.say('error',t.invalid,{slot:'range'});this.render();return;}if(this._feedback?.slot==='range'){this.dropFeedback();this.render();}this._chosen=new Set([...this._rangeDays].flatMap(day=>Array.from({length:this._rangeEnd-this._rangeStart},(_,i)=>day*96+this._rangeStart+i)));this.updateDraftSelection();
      // Next step is choosing the profile: move there and say how much is selected.
      const first=this.shadowRoot.querySelector('.draftPaint button:not(:disabled)');first?.focus();if(this._live){const msg=(tr?'Seçilen dilim: ':'Selected slots: ')+this._chosen.size+(tr?'. Profil seçin.':'. Choose a profile.');this._live.textContent='';queueMicrotask(()=>{if(this._live)this._live.textContent=msg;});}});rb.disabled=!editable;const rangeActions=make('div',null,'actions');rangeActions.dataset.msgSlot='range';rangeActions.append(rb);range.append(rangeActions);if(narrow)section.insertBefore(range,paint);else main.append(range);
    const copy=this.compact(make,tr?'Gün kopyala':'Copy days','_copyOpen');copy.append(this.selectControl(make,d.source,t.days.map((name,i)=>[i,name]),this._copySource,x=>{this._copySource=Number(x);this._copyDays.delete(this._copySource);this.render();},'copy-source'));dayChips(copy,this._copyDays,this._copySource,'copy-day-');
    const cb=make('button',tr?'Taslağa kopyala':'Copy into draft');cb.id='copy-apply';cb.disabled=!editable;cb.addEventListener('click',()=>{const next=this._draft.slice();for(const day of this._copyDays)if(day!==this._copySource)next[day]=this._draft[this._copySource];this.editDraft(next);});copy.append(cb);main.append(copy);this.renderTemplates(main,make,editable,true);
  }

}
if(!customElements.get('cosa-local-panel'))customElements.define('cosa-local-panel',CosaLocalPanel);
