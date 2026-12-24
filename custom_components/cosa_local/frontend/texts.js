/* Every text of the panel, Turkish and English side by side: [Turkish, English].
   Functions fill in a value. Shared words stand in the first groups, the rest is grouped by where it is shown. */
const TABLE = {
  days: [
    ['Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma', 'Cumartesi', 'Pazar'],
    ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'],
  ],
  shortDays: [
    ['Pzt', 'Sal', 'Çar', 'Per', 'Cum', 'Cmt', 'Paz'],
    ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'],
  ],
  profile: {
    home: ['Evde', 'Home'],
    sleep: ['Uyku', 'Sleep'],
    away: ['Dışarıda', 'Away'],
    custom: ['Özel', 'Custom'],
    unknown: ['Bilinmeyen', 'Unknown'],
  },
  mode: {
    manual: ['Manuel', 'Manual'],
    schedule: ['Haftalık', 'Schedule'],
    ventilation: ['Havalandırma', 'Ventilation'],
    station: ['İstasyon', 'Station'],
    auto: ['Otomatik', 'Auto'],
    unknown: ['Bilinmeyen', 'Unknown'],
  },
  unit: {
    minutes: ['dk', 'min'],
    hours: ['sa', 'h'],
    days: ['gün', 'days'],
    degreeHours: ['°C·sa', '°C·h'],
    kelvinHours: ['K·sa', 'K·h'],
    duration: [(hours, minutes) => `${hours} sa ${minutes} dk`, (hours, minutes) => `${hours} h ${minutes} min`],
  },
  common: {
    on: ['Açık', 'On'],
    off: ['Kapalı', 'Off'],
    now: ['şu an', 'now'],
    save: ['Kaydet', 'Save'],
    cancel: ['Vazgeç', 'Cancel'],
    change: ['Değiştir', 'Change'],
    increase: ['Artır', 'Increase'],
    decrease: ['Azalt', 'Decrease'],
    sending: ['Gönderiliyor…', 'Sending…'],
    details: ['Ayrıntılar', 'Details'],
    tryAgain: ['Yeniden dene', 'Try again'],
    retry: ['Yeniden dene', 'Retry'],
  },

  shell: {
    title: ['Cosa Local', 'Cosa Local'],
    tabs: {
      general: ['Genel', 'Overview'],
      program: ['Program', 'Program'],
      statistics: ['İstatistik', 'Statistics'],
      device: ['Cihaz', 'Device'],
    },
    chooseDevice: ['Cihaz', 'Device'],
    localDevice: ['Yerel cihaz', 'Local device'],
    simulation: ['Simülasyon — gerçek cihaz bağlı değil', 'Simulation — no physical device connected'],
    simulationNotice: [
      'Simülasyon: gerçek cihaz yok; yapılan değişiklikler kombiye gitmez.',
      'Simulation: no real device; changes do not reach the boiler.',
    ],
    localFooter: ['Yerel · Home Assistant', 'Local · Home Assistant'],
    refresh: ['Cihazdan oku', 'Read device'],
    loading: ['Program okunuyor…', 'Reading program…'],
    empty: [
      'Cosa Local entegrasyonu eklenmemiş. Ayarlar → Cihazlar ve hizmetler → Entegrasyon ekle → Cosa Local ile ekleyin.',
      'No Cosa Local integration is loaded. Add it under Settings → Devices & services → Add integration → Cosa Local.',
    ],
    denied: [
      'Bu panel yalnızca HA yöneticileri için kullanılabilir.',
      'This panel is available to HA administrators only.',
    ],
    // Why nothing could be read, see failures.js.
    failure: {
      unavailable: ['Güncel cihaz durumu alınamadı.', 'Fresh device state is unavailable.'],
      lost: [
        'Home Assistant bağlantısı koptu. Bağlantı gelince sayfa kendiliğinden yenilenir.',
        'The connection to Home Assistant was lost. The page updates by itself once it is back.',
      ],
      timeout: [
        'Home Assistant zamanında yanıt vermedi. Yeniden deneniyor.',
        'Home Assistant did not answer in time. Trying again.',
      ],
      notLoaded: [
        'Bu cihaz şu anda Home Assistant’ta yüklü değil. Home Assistant yeni başladıysa biraz bekleyin; sürerse Ayarlar → Cihazlar ve hizmetler → Cosa Local bölümüne bakın.',
        'This device is not loaded in Home Assistant right now. If Home Assistant has just started, wait a moment; otherwise see Settings → Devices & services → Cosa Local.',
      ],
      invalid: [
        'Beklenmeyen bir yanıt geldi. Sayfayı yenileyin; sürerse Home Assistant’ı yeniden başlatın.',
        'An unexpected answer arrived. Reload the page; if this continues, restart Home Assistant.',
      ],
    },
    discardDraft: ['Kaydedilmemiş taslak silinsin mi?', 'Discard unsaved draft?'],
    pill: {
      local: ['Yerel', 'Local'],
      simulation: ['Simülasyon', 'Simulation'],
      disconnected: ['Bağlı değil', 'Disconnected'],
      reading: ['Okunuyor…', 'Reading…'],
      noData: ['Veri yok', 'No data'],
      waitingForData: ['Veri bekleniyor', 'Awaiting data'],
      waiting: ['Onay bekleniyor', 'Waiting for confirmation'],
    },
  },

  // What became of a command. The subject depends on the operation, the rest on what happened to it.
  result: {
    subject: {
      manual_target: ['Hedef sıcaklık değişikliği', 'The target temperature change'],
      manual: ['Profil değişikliği', 'The preset change'],
      schedule: ['Haftalık programa dönüş', 'The return to the weekly program'],
      ventilation_on: ['Havalandırmayı açma isteği', 'The request to start ventilation'],
      ventilation_off: ['Havalandırmayı kapatma isteği', 'The request to stop ventilation'],
      temperature: ['Profil sıcaklığı değişikliği', 'The preset temperature change'],
      window_detection: ['Açık pencere algılama ayarı', 'The open window detection setting'],
      window_duration: ['Havalandırma süresi değişikliği', 'The ventilation duration change'],
      pid_window: ['Isıtma aralığı değişikliği', 'The heating band change'],
      program: ['Program değişikliği', 'The program change'],
    },
    confirmed: ['Cihaz değişikliği doğruladı.', 'Device confirmed the change.'],
    alreadySet: ['Değer zaten ayarlı.', 'Value already set.'],
    stale: [
      () => 'Durum bu sırada değişti, komut gönderilmedi. Yeni durumu görüp tekrar deneyin.',
      () => 'The state changed in the meantime, the command was not sent. Check the new state and try again.',
    ],
    failed: [
      what => `${what} gönderilemedi. Termostatın bağlı olduğunu kontrol edip tekrar deneyin.`,
      what => `${what} could not be sent. Check that the thermostat is connected and try again.`,
    ],
    unconfirmed: [
      what => `${what} gönderildi ama termostat onaylamadı. Uygulanıp uygulanmadığı henüz belli değil.`,
      what => `${what} was sent, but the thermostat did not confirm it. It is not known yet whether it was applied.`,
    ],
    not_applied: [
      what => `${what} uygulanmadı. Ekranda termostatın şimdiki durumu var; isterseniz tekrar deneyin.`,
      what => `${what} was not applied. You see the current state of the thermostat; try again if you wish.`,
    ],
    not_loaded: [
      what => `${what} gönderilmedi: cihaz şu anda Home Assistant’ta yüklü değil. Biraz bekleyip tekrar deneyin.`,
      what => `${what} was not sent: the device is not loaded in Home Assistant right now. Wait a moment and try again.`,
    ],
    half_applied: [
      (_, value) => `Özel profilinin sıcaklığı ${value} oldu ama termostat bu profile geçmedi; hâlâ önceki hedefle çalışıyor. Geçmek için “Özel” düğmesine basın.`,
      (_, value) => `The temperature of the Custom preset is now ${value}, but the thermostat did not switch to it and still uses the previous target. Press “Custom” to switch.`,
    ],
    lost: [
      what => `Home Assistant bağlantısı koptu. ${what} uygulandı mı belli değil; bağlantı gelince ekrandan kontrol edin.`,
      what => `The connection to Home Assistant was lost. ${what} may or may not have been applied; check the screen once the connection is back.`,
    ],
    conflict: [
      () => 'Siz kaydederken program termostatta da değiştirildi. Çizelgeyi kontrol edin.',
      () => 'The program was also changed on the thermostat while you were saving. Check the timetable.',
    ],
    draftKept: ['Taslağınız duruyor.', 'Your draft is kept.'],
    close: ['Mesajı kapat', 'Close message'],
  },

  // The notice about a setting that the thermostat has not confirmed.
  pending: {
    title: ['Son ayar doğrulanmadı', 'Last setting not confirmed'],
    body: [
      'Termostatın onayı bekleniyor. Bu sürede ayarlar kilitli.',
      'Waiting for the thermostat to confirm. Settings are locked meanwhile.',
    ],
    offline: [
      'Termostat bağlı değil. Bağlanınca durumunu bildirir ve ayarlar açılır.',
      'The thermostat is not connected. Once it is back it reports its state and the settings unlock.',
    ],
    resync: ['Termostattan doğrula', 'Check with thermostat'],
    resyncing: ['Doğrulanıyor…', 'Checking…'],
    reconnecting: [
      'Termostat yeniden bağlanıyor ve durumunu bildiriyor. Bu birkaç saniye sürebilir.',
      'The thermostat is reconnecting and reports its state. This can take a few seconds.',
    ],
    noAnswer: [
      'Termostat yanıt vermedi. Kontrol ünitesinin elektriğini ve Wi-Fi bağlantısını kontrol edin; yeniden bağlanınca ayarlar kendiliğinden açılır.',
      'The thermostat did not answer. Check the power and Wi-Fi of the control unit; the settings unlock by themselves once it is connected again.',
    ],
    cannotAsk: [
      'Bu kayıt eski kurulum yöntemiyle eklenmiş; bağlantısını buradan yenileyemez. Ayarlar → Cihazlar ve hizmetler → Cosa Local → Yapılandır bölümünde “Onaylı başlangıç”ı onaylayın, sonra kontrol ünitesinin elektriğini kapatıp açın.',
      'This entry was added with the old setup method and cannot renew its connection from here. Approve the start under Settings → Devices & services → Cosa Local → Configure, then switch the control unit off and on.',
    ],
  },

  general: {
    readings: ['Oda ölçümleri', 'Room readings'],
    room: ['Oda sıcaklığı', 'Room temperature'],
    humidity: ['Nem', 'Humidity'],
    target: ['Hedef sıcaklık', 'Target temperature'],
    increaseTarget: ['Hedefi artır', 'Increase target'],
    decreaseTarget: ['Hedefi azalt', 'Decrease target'],
    step: [step => `Adım ${step}`, step => `Step ${step}`],
    targetLocked: ['Hedef bu durumda değiştirilemez.', 'The target cannot be changed in this state.'],
    targetOtherMode: [
      'Bu modda hedefi termostat belirler; + ve − bu yüzden yok.',
      'In this mode the thermostat sets the target, so there is no + and −.',
    ],
    switchesToCustom: [
      'Sıcaklığı değiştirirseniz termostat Manuel moda geçer ve Özel profili kullanır.',
      'If you change the temperature, the thermostat switches to Manual mode and uses the Custom preset.',
    ],
    changesProfile: [
      name => `${name} sıcaklığını kalıcı olarak değiştirir. Bu profili kullanan bütün saatler etkilenir.`,
      name => `Permanently changes the ${name} temperature, for every hour that uses this preset.`,
    ],
    heating: ['Isıtıyor', 'Heating'],
    idle: ['Isıtma beklemede', 'Heating idle'],
    controls: ['Isıtma kontrolü', 'Heating controls'],
    noControlData: ['Güncel kontrol verisi yok.', 'No fresh control data.'],
    checking: ['Bağlantı kontrol ediliyor.', 'Checking connection.'],
    unreachable: ['Cihaza ulaşılamıyor.', 'Device not reachable.'],
    modeHeading: ['Çalışma modu', 'Operating mode'],
    weeklyProgram: ['Haftalık program', 'Weekly program'],
    otherMode: [
      name => `Termostat ${name} modunda. Haftalık program ya da bir profil seçince bu moddan çıkar ve sıcaklığı buradan değiştirebilirsiniz.`,
      name => `The thermostat is in ${name} mode. Choosing the weekly program or a preset leaves this mode; then you can change the temperature here.`,
    ],
    windowOpen: [
      'Termostat açık pencere algıladı. Ayarlar pencere kapanınca açılır.',
      'The thermostat detected an open window. The settings unlock once it is closed.',
    ],
    limits: ['Ayarlar bu durumda değiştirilemez.', 'The settings cannot be changed in this state.'],
    profileNote: [
      'Manuel profil · seçerseniz haftalık program durur',
      'Manual profile · choosing one pauses the weekly program',
    ],
    ventilation: ['Havalandırma', 'Ventilation'],
    startVentilation: ['Havalandırmayı aç', 'Start ventilation'],
    stopVentilation: ['Havalandırmayı kapat', 'Stop ventilation'],
    ventilationEnd: ['Cihazın bildirdiği bitiş', 'Device-reported end'],
    ventilationNeedsDetection: [
      'Havalandırma için “Açık pencere algılama” açık olmalı. Cihaz sekmesinden açabilirsiniz.',
      'Ventilation needs “Open window detection”. You can switch it on in the Device tab.',
    ],
  },

  program: {
    heading: ['Haftalık program', 'Weekly program'],
    readFromDevice: ['Cihazdan okunan program', 'Program read from the device'],
    nextChange: ['Sonraki değişim: ', 'Next change: '],
    restored: ['Kaydedilmemiş taslağınız geri yüklendi.', 'Your unsaved draft was restored.'],
    phoneHint: [
      'Telefonda kareler dokunmaya kapalıdır; gün adına dokunun ya da aralığı aşağıdan seçin.',
      'On phones the cells do not respond to touch; tap a day name or choose a range below.',
    ],
    selected: ['Seçilen dilim: ', 'Selected slots: '],
    thenProfile: ['. Profil seçin.', '. Choose a profile.'],
    weekdays: ['Hafta içi', 'Weekdays'],
    weekend: ['Hafta sonu', 'Weekend'],
    clearSelection: ['Seçimi temizle', 'Clear selection'],
    undo: ['Geri al', 'Undo'],
    discard: ['Vazgeç', 'Discard'],
    discardQuestion: ['Taslak silinsin mi?', 'Discard draft?'],
    changes: ['Değişecek dilim', 'Slots to change'],
    saveQuestion: [
      count => `Program termostata yazılsın mı? Değişecek dilim: ${count}`,
      count => `Write the program to the thermostat? Slots to change: ${count}`,
    ],
    saving: ['Kaydediliyor…', 'Saving…'],
    saved: ['Program kaydedildi.', 'Program saved.'],
    same: ['Program zaten aynı.', 'The program is already the same.'],
    changedOnDevice: [
      'Termostattaki program bu sırada değişti. Kaydetmeden önce taslağınızla karşılaştırın.',
      'The program on the thermostat has changed. Compare it with your draft before saving.',
    ],
    compare: ['Güncel programla karşılaştır', 'Review against current program'],
    compareQuestion: [
      'Taslak güncel cihaz programıyla birleştirilsin mi? Henüz cihaza yazılmaz.',
      'Rebase draft on current device program? Nothing is written yet.',
    ],
    conflict: [
      (count, where) => `${count} dilimi hem siz hem termostat farklı değiştirdi: ${where}. Çizelgede işaretli; hangisi kalsın?`,
      (count, where) => `You and the thermostat changed ${count} slots differently: ${where}. They are marked in the timetable; which one should stay?`,
    ],
    conflictMore: [count => `ve ${count} yer daha`, count => `and ${count} more`],
    keepMine: ['Benimki kalsın', 'Keep mine'],
    keepDevice: ['Termostattaki kalsın', 'Keep the thermostat’s'],
    onDevice: [name => `termostatta: ${name}`, name => `on the thermostat: ${name}`],
    nothingPainted: [
      'Seçilen dilimler zaten böyle, bir şey değişmedi.',
      'The selected slots are like this already, nothing changed.',
    ],
    nothingCopied: ['Bu günler zaten aynı, bir şey değişmedi.', 'These days are the same already, nothing changed.'],
    nothingApplied: ['Program zaten böyle, bir şey değişmedi.', 'The program is like this already, nothing changed.'],
    lock: {
      pending: [
        'Son ayar doğrulanana kadar program düzenlenemez.',
        'The program cannot be edited until the last setting is confirmed.',
      ],
      ventilation: [
        'Havalandırma sürerken program düzenlenemez.',
        'The program cannot be edited while ventilation is active.',
      ],
      window: [
        'Açık pencere algılandı; program pencere kapanınca düzenlenebilir.',
        'Open window detected; the program can be edited once the window is closed.',
      ],
      mode: [
        'Program yalnız Manuel ve Haftalık program modlarında düzenlenebilir.',
        'The program can only be edited in Manual and Weekly program modes.',
      ],
      manual_required: ['Program şu anda düzenlenemez.', 'The program cannot be edited right now.'],
      unknown_code: [
        'Bilinmeyen program kodu var. Orijinal program korunuyor; yazma kapalı.',
        'Unknown schedule code. Original schedule retained; editing disabled.',
      ],
    },
    legendNote: [
      'Her kare 15 dakika. Değişiklikler Kaydet’e basınca cihaza gider.',
      'Each cell is 15 minutes. Changes reach the device when you press Save.',
    ],
    lastRead: ['Son okuma', 'Last read'],
    mode: ['Mod', 'Mode'],
    draftOffline: [
      'Taslak korunuyor. Cihaz verisi gelene kadar yazma kapalı.',
      'Draft retained. Writing disabled until fresh device data returns.',
    ],
    notReadYet: [
      'Cihazın güncel haftalık programı henüz alınamadı.',
      'Fresh device program is not available yet.',
    ],
    profileTemperature: {
      home: ['Evde profili sıcaklığı', 'Home preset temperature'],
      sleep: ['Uyku profili sıcaklığı', 'Sleep preset temperature'],
      away: ['Dışarıda profili sıcaklığı', 'Away preset temperature'],
      custom: ['Özel profil sıcaklığı', 'Custom preset temperature'],
    },
    openToEdit: [
      (label, value) => `${label} ${value}, düzenlemek için açın`,
      (label, value) => `${label} ${value}, open to edit`,
    ],
    profileNote: ['Programda bu rengi kullanan tüm saatler değişir.', 'Every slot using this colour changes.'],
    range: ['Aralık seç · Mobil ve hassas seçim', 'Select range · Mobile and precise'],
    start: ['Başlangıç', 'Start'],
    end: ['Bitiş', 'End'],
    selectRange: ['Aralığı seç', 'Select range'],
    invalidRange: ['Bitiş, başlangıçtan sonra olmalı.', 'End must follow start.'],
    noDay: ['Önce en az bir gün seçin.', 'Choose at least one day first.'],
    noTargetDay: ['Önce kopyalanacak günleri seçin.', 'Choose the days to copy to first.'],
    copy: ['Gün kopyala', 'Copy days'],
    copySource: ['Kaynak gün', 'Source day'],
    copyApply: ['Taslağa kopyala', 'Copy into draft'],
  },

  templates: {
    heading: ['Hazır programlar', 'Templates'],
    office: { name: ['Mesai düzeni', 'Office'],
      description: ['08.00–17.30 dışarıda · Akşam evde', '08:00–17:30 away · Home in the evening'] },
    remote: { name: ['Evden çalışma', 'Remote work'],
      description: ['06.30–23.00 evde · Gece uyku', '06:30–23:00 home · Sleep at night'] },
    early: { name: ['Erken mesai', 'Early shift'],
      description: ['06.30–15.30 dışarıda · 22.00 uyku', '06:30–15:30 away · Sleep at 22:00'] },
    evening: { name: ['Akşam mesaisi', 'Evening shift'],
      description: ['13.00–22.00 dışarıda · Gece evde', '13:00–22:00 away · Home late'] },
    help: [
      'Şablonlar yalnız taslağa uygulanır. Profil sıcaklıkları değişmez; cihaza yazmak için Kaydet gerekir.',
      'Templates modify the draft only. Profile temperatures remain unchanged; Save is required to write.',
    ],
    previewHelp: [
      'Önizleme açık. Cihazın güncel programı ve yazma izni hazır olduğunda şablonlar uygulanabilir.',
      'Preview only. Templates can be applied when fresh program data and editing permission are available.',
    ],
  },

  statistics: {
    period: {
      1: ['Bugün', 'Today'],
      yesterday: ['Dün', 'Yesterday'],
      7: ['7 gün', '7 days'],
      month: ['Bu ay', 'This month'],
      previous: ['Geçen ay', 'Last month'],
      30: ['30 gün', '30 days'],
      365: ['365 gün', '365 days'],
    },
    refresh: ['Yenile', 'Refresh'],
    refreshLabel: ['İstatistikleri yenile', 'Refresh statistics'],
    customRange: ['Özel tarih aralığı', 'Custom date range'],
    start: ['Başlangıç', 'Start'],
    end: ['Bitiş', 'End'],
    show: ['Göster', 'Show'],
    dates: {
      missing: ['Başlangıç ve bitiş tarihini seçin.', 'Choose a start and an end date.'],
      reversed: ['Bitiş, başlangıçtan önce olamaz.', 'The end cannot be before the start.'],
      future: ['Bitiş bugünden sonra olamaz.', 'The end cannot be after today.'],
      tooLong: ['Bir seferde en fazla 367 gün seçebilirsiniz.', 'You can choose up to 367 days at once.'],
    },
    updating: ['Güncelleniyor…', 'Updating…'],
    simulation: ['Simülasyon geçmişi gerçek istatistik değildir.', 'Simulation is not real statistics.'],
    example: [
      'Örnek kayıtlar: simülasyonun geçmişi uydurmadır, gerçek ölçüm değildir.',
      'Example records: the history of the simulation is made up, not measured.',
    ],
    reading: ['Yerel kayıtlar okunuyor…', 'Reading local records…'],
    unavailable: ['Yerel istatistik verisi henüz alınamadı.', 'Local statistics unavailable.'],
    storageFailed: [
      'İstatistik dosyası okunamadı. Ayrıntı için Ayarlar → Onarımlar bölümüne bakın.',
      'The statistics file could not be read. See Settings → Repairs for details.',
    ],
    collecting: ['Veri toplanıyor', 'Collecting data'],
    collectingNote: [
      'Oranlar yaklaşık bir saatlik kayıttan sonra gösterilir.',
      'Shares are shown after about one hour of records.',
    ],
    tooFewRecords: [
      'Bu dönemde oran hesaplamaya yetecek kayıt yok.',
      'This period has too few records for shares.',
    ],
    demand: ['Isıtma talebi süresi', 'Heating demand duration'],
    demandShare: [
      (share, starts) => `Sürenin ${share} kadarı · ${starts} kez ısı talebi başladı`,
      (share, starts) => `${share} of the time · started ${starts} times`,
    ],
    partlyRecorded: [
      share => `Bu dönemin ${share} kadarı kayıtlı; eksik süreler hesaba katılmadı.`,
      share => `${share} of this period is recorded; missing time is not counted.`,
    ],
    hardlyRecorded: [
      time => `Bu dönemin yalnız ${time} kadarı kayıtlı; eksik süreler hesaba katılmadı.`,
      time => `Only ${time} of this period is recorded; missing time is not counted.`,
    ],
    recordingOff: ['İstatistik kaydı kapalı.', 'Recording is disabled.'],
    comparison: [
      (period, time, share) => `${period} · ${time} · Kayıt kapsamı ${share}`,
      (period, time, share) => `${period} · ${time} · Coverage ${share}`,
    ],
    previousMonth: ['Geçen ay', 'Previous month'],
    byPeriod: ['Döneme göre ısıtma talebi', 'Heating demand by period'],
    noRecords: ['Bu dönem için kayıt yok.', 'No records for this period.'],
    byPeriodNote: ['Sağdaki küçük değerler: ortalama oda / hedef.', 'Small values: mean room / target.'],
    comfort: ['Konfor', 'Comfort'],
    comfortText: [
      (share, tolerance) => `Sürenin ${share} kadarında oda hedefe ±${tolerance} yakındı.`,
      (share, tolerance) => `For ${share} of the time the room was within ±${tolerance} of target.`,
    ],
    meanRoom: ['Ortalama oda / hedef', 'Mean room / target'],
    below: ['Hedefin altında kalma', 'Below target'],
    above: ['Hedefin üstüne çıkma', 'Above target'],
    deviation: ['Ortalama sapma', 'Mean deviation'],
    cycle: ['Ortalama ısıtma talebi süresi', 'Mean demand cycle'],
    recorded: ['Kayıtlı süre', 'Recorded time'],
    comfortNote: [
      'Dışarıda, havalandırma ve kaydı olmayan süreler konfor hesabına katılmaz.',
      'Away, ventilation and unrecorded time are left out of comfort.',
    ],
    demandNote: [
      'Süre, termostatın ısı talebini gösterir. Brülör süresi ve gaz tüketimi ayrıca ölçülmelidir.',
      'Duration measures thermostat demand. Burner time and gas use require separate measurements.',
    ],
    storage: ['Geçmişi yönet', 'Manage history'],
    fileSize: [size => `İstatistik dosyası · ${size} KiB`, size => `Statistics file · ${size} KiB`],
    download: ['CSV indir', 'Download CSV'],
    clear: ['İstatistikleri sil', 'Clear statistics'],
    clearQuestion: [
      'Bu cihazın tüm dönemlerine ait istatistikleri silinsin mi? Bu işlem geri alınamaz. Petek suyu öğrenme verisi korunur.',
      'Permanently erase statistics for every period of this entry? Radiator learning data is kept.',
    ],
    clearFailed: ['İstatistikler silinemedi.', 'Could not clear statistics.'],
  },

  efficiency: {
    heading: ['Verim ve tasarruf (tahmini)', 'Efficiency and savings (estimate)'],
    needsOutdoor: [
      'Tahmin için en az 12 saatlik dış sıcaklık kaydı gerekiyor.',
      'At least 12 hours of outdoor temperature records are needed.',
    ],
    none: ['Bu dönem için tahmin yapılamadı.', 'No estimate for this period.'],
    preliminary: [
      hours => `Ön tahmin: yalnızca ${hours} dış sıcaklık kaydına dayanıyor. 3 gün dolduğunda daha güvenilir olur.`,
      hours => `Preliminary: based on only ${hours} of outdoor records. It becomes more reliable after 3 days.`,
    ],
    saving: [
      (saving, now, then) => `Petek suyunu öneriye göre ayarlamak, kombideki şimdiki değere göre gazın yaklaşık ${saving} kadarını kazandırır (yoğuşma verimi ${now} → ${then}).`,
      (saving, now, then) => `Following the recommended flow would save about ${saving} gas against the current boiler setting (condensing efficiency ${now} → ${then}).`,
    ],
    alreadyGood: ['Kombi ayarınız zaten uygun', 'Your boiler setting is already right'],
    alreadyGoodNote: [
      (now, then) => `Öneriye geçmek gaz kullanımını belirgin değiştirmez (yoğuşma verimi ${now}, öneriyle ${then}).`,
      (now, then) => `Following the recommendation would hardly change the gas use (condensing efficiency ${now}, recommended ${then}).`,
    ],
    moreGas: ['Öneri daha çok gaz kullanır', 'The recommendation uses more gas'],
    moreGasNote: [
      (extra, now, then) => `Petek suyunu öneriye çıkarmak gazı yaklaşık ${extra} artırır (yoğuşma verimi ${now} → ${then}). Oda istediğiniz sıcaklığa ulaşıyorsa değiştirmeniz gerekmez.`,
      (extra, now, then) => `Raising the flow to the recommendation would use about ${extra} more gas (condensing efficiency ${now} → ${then}). If the room reaches the temperature you want, there is no need to change it.`,
    ],
    recommended: ['Öneriyle kombi verimi', 'Boiler efficiency on the recommendation'],
    cooler: ['Odayı 1 °C düşürmek', 'Room 1 °C cooler'],
    lessHeat: [share => `${share} daha az ısı`, share => `${share} less heat`],
    schedule: ['Programın kazancı (sürekli konfora göre)', 'Schedule saving (vs. comfort all day)'],
    cycling: ['Aç/kapa kaybı (en az)', 'On/off cycling loss (at least)'],
    cyclingValue: [share => `${share} verim`, share => `${share} efficiency`],
    how: ['Nasıl hesaplandı?', 'How is this calculated?'],
    outdoor: ['Dış sıcaklık kaydı / ortalaması', 'Outdoor record / mean'],
    gains: ['Bedava ısı (güneş, insan, cihaz)', 'Free heat (sun, people, appliances)'],
    gainsMeasured: ['bu evden ölçüldü', 'measured in this home'],
    gainsAssumed: ['varsayılan (ASHRAE)', 'assumed (ASHRAE)'],
    degreeHours: ['Derece-saat', 'Degree-hours'],
    signature: ['Enerji imzası (PRISM)', 'Energy signature (PRISM)'],
    slope: [slope => `eğim ${slope}`, slope => `slope ${slope}`],
    method: [
      'Isı ihtiyacı derece-saat yöntemiyle (oda − bedava ısı − dış sıcaklık), kombi verimi doğalgaz yanma hesabıyla (baca gazı dönüş suyundan 5 K sıcak, BRE ile doğrulandı), aç/kapa kaybı Orr vd. 2009 ölçümleriyle hesaplanır. Verim üst ısıl değere göredir. Sayaç ölçümü değildir; kaynaklar ve formüller belgede.',
      'Heat need by degree-hours (room − free heat − outdoor), boiler efficiency from natural-gas combustion (flue 5 K above return, checked against BRE), cycling loss from Orr et al. 2009. Gross (HHV) efficiency. Not metered gas; sources and formulas in the docs.',
    ],
  },

  device: {
    banner: {
      reading: ['Cihaz okunuyor…', 'Reading device…'],
      unreachable: ['Termostata ulaşılamıyor', 'Thermostat not reachable'],
      unreachableBody: ['Veri gelene kadar ayarlar kilitli.', 'Settings stay locked until data arrives.'],
      ventilation: ['Havalandırma açık', 'Ventilation is on'],
      ventilationBody: ['Bitince ayarlar yeniden açılır.', 'Settings unlock when it ends.'],
      locked: ['Ayarlar kilitli', 'Settings locked'],
      lockedBody: [
        'Ayarlar yalnız Manuel ve Haftalık programda değişir.',
        'Settings change only in Manual and Weekly program modes.',
      ],
    },
    settings: ['Termostat ayarları', 'Thermostat settings'],
    detection: ['Açık pencere algılama', 'Open window detection'],
    duration: ['Havalandırma süresi', 'Ventilation duration'],
    status: ['Durum', 'Status'],
    connection: ['Bağlantı', 'Connection'],
    connected: ['Bağlı', 'Connected'],
    connectedNoData: ['Bağlı · veri bekleniyor', 'Connected · awaiting data'],
    disconnected: ['Bağlı değil', 'Disconnected'],
    power: ['Güç kaynağı', 'Power source'],
    powerSource: {
      battery: ['Pille çalışıyor', 'Running on battery'],
      adapter: ['Adaptöre bağlı', 'Adapter connected'],
      plugged: ['Adaptöre bağlı', 'Adapter connected'],
      unplugged: ['Adaptöre bağlı değil', 'Adapter not connected'],
      mains: ['Adaptöre bağlı', 'Adapter connected'],
      charging: ['Adaptöre bağlı', 'Adapter connected'],
      discharging: ['Pille çalışıyor', 'Running on battery'],
    },
    signal: ['Sinyal', 'Signal'],
    window: ['Açık pencere', 'Open window'],
    windowDetected: ['Algılandı', 'Detected'],
    windowNotDetected: ['Algılanmadı', 'Not detected'],
    childLock: ['Çocuk kilidi', 'Child lock'],
    childLocked: ['Kilitli', 'Locked'],
    childUnlocked: ['Kilitli değil', 'Not locked'],
    childUnknown: ['Henüz bildirim gelmedi', 'Not reported yet'],
    childHint: ['Termostatta P04 menüsünden', 'On the thermostat, menu P04'],
    preferences: ['Panel ayarı', 'Panel setting'],
    dialStep: ['Kadran adımı', 'Dial increment'],
    preferencesNote: [
      'Yalnız bu panelde geçerli; cihaza yazılmaz.',
      'This panel only; not written to the device.',
    ],
    lastAction: {
      heading: ['Son otomatik müdahale', 'Last automatic action'],
      scheduled: ['Haftalık program', 'Weekly schedule'],
      guard: ['Manuel koruma', 'Manual guard'],
      confirmed: ['Cihaz doğruladı', 'Confirmed by device'],
    },
    health: {
      heading: ['Bağlantı sağlığı', 'Connection health'],
      since: ['Son bağlantı', 'Last connection'],
      uptime: ['Kesintisiz bağlantı', 'Connected for'],
      disconnects: ['Kesinti (son 24 saat)', 'Disconnects (24 h)'],
      lastCommand: ['Son doğrulanan komut', 'Last confirmed command'],
      latency: ['Yanıt süresi', 'Response time'],
      lastProblem: ['Son sorun', 'Last issue'],
      disconnected: ['Bağlantı kesildi', 'Disconnected'],
      unconfirmed: ['Komut doğrulanamadı', 'Command unconfirmed'],
      firmware: ['Alıcı / termostat yazılımı', 'Receiver / thermostat firmware'],
      note: ['Sayaçlar entegrasyon yüklendiğinde sıfırlanır.', 'Counters reset when the integration loads.'],
    },
    advanced: {
      heading: ['Gelişmiş', 'Advanced'],
      mode: ['Mod', 'Mode'],
      data: ['Cihaz verisi', 'Device data'],
      ready: ['Hazır', 'Ready'],
      notReady: ['Hazır değil', 'Not ready'],
      lastSetting: ['Son ayar', 'Last setting'],
      waiting: ['Onay bekliyor', 'Awaiting confirmation'],
      confirmed: ['Onaylandı', 'Confirmed'],
      localNote: [
        'Bu panel verileri Home Assistant’tan okur ve dış hizmetlere doğrudan bağlanmaz.',
        'This panel reads data from Home Assistant and does not connect directly to external services.',
      ],
      localOnly: [
        'Cihaz yalnızca Home Assistant üzerinden, yerel ağda çalışır.',
        'The device works only through Home Assistant on the local network.',
      ],
    },
  },

  // Heating band: how far around the target the thermostat starts and stops heating.
  band: {
    label: ['Isıtma aralığı', 'Heating band'],
    notEditable: ['Buradan değiştirilemez', 'Not editable here'],
    low: ['Başlasın: hedefin altında', 'Start: below target'],
    high: ['Dursun: hedefin üstünde', 'Stop: above target'],
    help: [
      'Dar aralık odayı sabit tutar ama kombi sık çalışır.',
      'A narrow band keeps the room steady but the boiler runs more often.',
    ],
    changedOnDevice: [
      'Cihazdaki aralık değişti. Vazgeçip güncel değerlerle yeniden düzenleyin.',
      'Device settings changed. Cancel and edit the current values.',
    ],
    saved: [band => `Isıtma aralığı kaydedildi: ${band}`, band => `Heating band saved: ${band}`],
  },

  // Temperature of the water that the boiler sends to the radiators.
  boiler: {
    heading: ['Petek suyu sıcaklığı', 'Boiler flow temperature'],
    live: ['Anlık öneri (oda düzeltmeli)', 'Live recommendation'],
    curve: ['Eğri değeri', 'Curve value'],
    roomCorrection: ['Oda düzeltmesi', 'Room correction'],
    learnedShift: ['Öğrenilen kaydırma', 'Learned shift'],
    outdoor: ['Ortalama dış sıcaklık', 'Averaged outdoor'],
    coldest: ['Son 7 günün en soğuk saati', 'Coldest hour of last 7 days'],
    condensing: ['Yoğuşma', 'Condensing'],
    condensingYes: ['Beklenir', 'Expected'],
    condensingNo: ['Beklenmez', 'Unlikely'],
    how: ['Hesap ayrıntıları', 'How it was calculated'],
    explanation: [
      'Petek suyu sıcaklığı, kombideki kalorifer suyu ayarıdır (kombiden peteklere giden su). Cosa Local kombiye yazmaz.',
      'The flow temperature is the heating water setting on the boiler (water sent to the radiators). Cosa Local never writes to the boiler.',
    ],
    handBlocked: [
      'Manuel öneri için 30–80 °C arasında geçerli bir tam sayı aralığı seçin.',
      'Choose a whole-degree manual range within 30–80 °C.',
    ],
    modeUncertain: [
      'Kayıtlı mod doğrulanamadı. Otomatik yazma durduruldu. Depolamayı kontrol edip modu yeniden seçin.',
      'Stored mode unavailable. Automatic writes paused. Check storage and select the mode again.',
    ],
    outputBlocked: [
      'Otomatik yazma durduruldu. Kombi çıkışını, birimini ve sıcaklık sınırlarını kontrol edin.',
      'Automatic writes paused. Check the boiler output, units and temperature limits.',
    ],
    stale: [
      'Dış hava verisi şu an yok; son hesap gösteriliyor.',
      'Outdoor data is missing right now; showing the last result.',
    ],
    modeLabel: ['Petek suyu sıcaklığı ayarı', 'Boiler flow temperature setting'],
    follow: ['Öneriyi izle', 'Follow advice'],
    fixed: ['Sabit tut', 'Keep fixed'],
    fixedAutomatic: [
      'Sabit tutuluyor: kombi varlığına yazılmıyor.',
      'Kept fixed: nothing is written to the boiler entity.',
    ],
    tooLowAutomatic: [
      'Son 3 saattir kombi neredeyse hep çalıştı ama oda hedefin altında kaldı; kombi değeri bu havada yetmiyor.',
      'For 3 hours the boiler ran nearly all the time yet the room stayed below target; the boiler value is not enough in this weather.',
    ],
    decrease: ['Kombi değerini azalt', 'Decrease boiler value'],
    increase: ['Kombi değerini artır', 'Increase boiler value'],
    fixedValue: ['Sabit değer', 'Fixed value'],
    adequacy: ['Son 3 saatte bu değer', 'Last 3 h this value was'],
    adequate: {
      short: ['Yetmiyor', 'Not enough'],
      ok: ['Yetiyor', 'Enough'],
      ample: ['Bol geliyor', 'More than enough'],
      unknown: ['Henüz veri yok (3 saat gerekir)', 'Not enough data yet (needs 3 h)'],
    },
    askValue: [
      'Kombinizde ayarlı kalorifer suyu sıcaklığını girin: + ya da − ile kombide gördüğünüz değere gelin. Yeterli olup olmadığı ondan sonra gösterilir.',
      'Enter the heating water temperature that is set on your boiler: use + or − to reach the value shown there. Only then can the panel tell whether it is enough.',
    ],
    tooLow: [
      (value, next) => `Son 3 saattir kombi neredeyse hep çalıştı ama oda hedefin altında kaldı. ${value} bu havada yetmiyor; ${next ? next + ' değerini deneyebilirsiniz.' : 'üst sınırdasınız, petek vanalarını ve kombi ayarını kontrol edin.'}`,
      (value, next) => `For 3 hours the boiler ran nearly all the time yet the room stayed below target. ${value} is not enough in this weather; ${next ? 'try ' + next + '.' : 'you are at the upper limit, check the radiator valves and boiler setting.'}`,
    ],
    didRaise: [value => `Kombiyi ${value} yaptım`, value => `I set the boiler to ${value}`],
    adviceInfo: ['Bu hava için öneri (bilgi)', 'Recommendation for this weather (info)'],
    advice: ['Öneri', 'Recommended'],
    current: ['Kombide', 'On the boiler'],
    raise: [value => `Kombiyi ${value}’ye çıkarın.`, value => `Raise the boiler to ${value}.`],
    lower: [value => `Kombiyi ${value}’ye düşürebilirsiniz.`, value => `You can lower the boiler to ${value}.`],
    didFollow: [value => `Öneriyi kombiye girdim (${value})`, value => `I set the boiler to ${value}`],
    recordQuestion: [
      value => `Kombide ${value} ayarlı olarak kaydedilsin mi?`,
      value => `Record ${value} as the boiler setting?`,
    ],
    valueNotSaved: ['Kombi değeri kaydedilemedi.', 'Boiler value not saved.'],
    modeNotSaved: ['Ayar kaydedilemedi.', 'Setting not saved.'],
  },
};

function pick(node, index) {
  if (Array.isArray(node)) return node[index];
  return Object.fromEntries(Object.entries(node).map(([key, value]) => [key, pick(value, index)]));
}
const TURKISH = pick(TABLE, 0);
const ENGLISH = pick(TABLE, 1);

export const isTurkish = language => String(language ?? '').toLowerCase().startsWith('tr');
export const textsFor = language => (isTurkish(language) ? TURKISH : ENGLISH);
