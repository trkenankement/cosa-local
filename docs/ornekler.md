# Örnekler ve otomasyonlar

Cosa Local'in bütün işleri panelden, termostat penceresinden ve karttan yapılır; otomasyon yazmanız gerekmez. Bu sayfa, Home Assistant'ın başka bilgileriyle birlikte kullanmak isteyenler içindir.

| Ne istiyorsunuz? | Nasıl? |
| --- | --- |
| Hafta içi ve hafta sonu farklı saatlerde ısıtma | Panelde **Program** sekmesi; otomasyon gerekmez |
| Birkaç saatliğine farklı sıcaklık | Termostat penceresi ya da kart; sonra **Program**'a dönün |
| Evde kimse yokken daha düşük sıcaklık | [Birinci örnek](#evde-kimse-yokken) |
| Misafir ya da film gecesi | [İkinci örnek](#bu-akşam-iki-saat-daha) |
| Açık unutulan pencereden haberdar olmak | [Üçüncü örnek](#açık-kalan-pencere) |
| Isıtmanın habersiz kalmaması | [Dördüncü örnek](#bağlantı-kesilirse) |
| Kombinin suyunu havaya göre ayarlamak | [Petek suyu önerisi](petek-suyu-sicakligi.md) ve isteğe bağlı [kombiye yazma](otomatik-yazma.md) |
| Bu kışın faturasını geçen kışla karşılaştırmak | [Isı karnesi](isi-karnesi.md) |

## Örnekleri eklemek

1. **Ayarlar → Otomasyonlar ve sahneler → Otomasyon oluştur** deyip boş bir otomasyon açın. İkinci örnek için aynı yerde **Senaryolar** sekmesini kullanın.
2. Sağ üstteki menüden **YAML olarak düzenle**'yi seçin ve örneği yapıştırın.
3. Örnekteki varlık kimliklerini kendi kurulumunuzdakilerle değiştirin. Etkinleştirmeden önce koşulları ve hedef profili inceleyin. Aşağıdaki örnekler tek bir Cosa içindir.

Profiller otomasyonlarda şu adlarla seçilir: `home` (Evde), `sleep` (Uyku), `away` (Dışarıda), `custom` (Özel), `schedule` (haftalık program).

## Evde kimse yokken

Herkes çıktıktan 15 dakika sonra Dışarıda profiline geçer, ilk kişi dönünce haftalık programa döner. Kişilerin konumu Home Assistant'ta tanımlı olmalıdır.

```yaml
alias: Cosa - Evde kimse yokken
triggers:
  - trigger: numeric_state
    entity_id: zone.home
    below: 1
    for: "00:15:00"
    id: herkes_cikti
  - trigger: numeric_state
    entity_id: zone.home
    above: 0
    id: biri_dondu
actions:
  - action: climate.set_preset_mode
    target:
      entity_id: climate.cosa_local
    data:
      preset_mode: "{{ 'away' if trigger.id == 'herkes_cikti' else 'schedule' }}"
mode: restart
```

> Programı Home Assistant yürütüyorsa (**Yapılandır → Haftalık program ve manuel mod**) seçilen profil bir sonraki program geçişine kadar kalır, sonra program devam eder.

## Bu akşam iki saat daha

Bir düğmeye ya da panoya bağlayabileceğiniz bir senaryo: iki saat Evde profilinde tutar, sonra haftalık programa döner.

```yaml
alias: Cosa - İki saat daha Evde
sequence:
  - action: climate.set_preset_mode
    target:
      entity_id: climate.cosa_local
    data:
      preset_mode: home
  - delay: "02:00:00"
  - action: climate.set_preset_mode
    target:
      entity_id: climate.cosa_local
    data:
      preset_mode: schedule
mode: restart
```

Bu iki saat içinde Home Assistant yeniden başlarsa senaryonun beklemesi yarıda kalabilir. Geri geldiğinde etkin profili kontrol edin ve gerekirse programa elle dönün. Haftalık programı Home Assistant yürütüyorsa, sıradaki program geçişi iki saat dolmadan Evde profilini değiştirebilir.

## Açık kalan pencere

**Açık pencere algılama** açıksa termostat pencereyi kendisi fark eder ve ısıtmayı keser. Bu örnek yalnız haber verir.

```yaml
alias: Cosa - Pencere açık kaldı
triggers:
  - trigger: state
    entity_id: binary_sensor.cosa_local_acik_pencere_algilandi
    to: "on"
    for: "00:15:00"
actions:
  - action: persistent_notification.create
    data:
      title: Cosa
      message: Pencere 15 dakikadır açık görünüyor, ısıtma kapalı.
mode: single
```

## Bağlantı kesilirse

Termostat bağlantı olmadan da kendi haftalık programıyla çalışır; programı Home Assistant yürütüyorsa son profilde kalır. Bu örnek, kopukluk 15 dakikayı geçerse haber verir.

```yaml
alias: Cosa - Bağlantı koptu
triggers:
  - trigger: state
    entity_id: binary_sensor.cosa_local_baglanti
    to: "off"
    for: "00:15:00"
actions:
  - action: persistent_notification.create
    data:
      title: Cosa
      message: Termostata 15 dakikadır ulaşılamıyor.
mode: single
```

Bildirim telefona gelsin isterseniz `persistent_notification.create` yerine telefonunuzun bildirim eylemini yazın.

## Bilmeniz gerekenler

- Bir komut onaylanmazsa otomasyon hata verir; komut kendiliğinden yeniden gönderilmez.
- Açık pencere ya da havalandırma sırasında profil ve sıcaklık değiştirilemez. O sırada çalışan otomasyon hata verir.
- Hedef sıcaklığı `climate.set_temperature` ile değiştirmek, panelin **+** ve **−** düğmeleriyle [aynı şeyi yapar](kullanim.md#hedef-sıcaklık).
