# Kurulum ve güncelleme

Home Assistant **2026.12.0 veya üzeri** gerekir. Destek kapsamı ve gerçek cihazda yapılan denemeler için [doğrulama kaydına](dogrulama.md) bakın.

## Başlamadan

- Home Assistant'ın yapılandırmasını içeren tam bir yedek alın. Yedek ve şifreleme anahtarı için [geri yükleme notlarına](#yedekleme-geri-yükleme-ve-adres-değişikliği) bakın.
- Modeminizde Home Assistant'ın IP adresini sabitleyin. Cosa bu adresi hatırlar.
- Cosa uygulamasındaki modu, profil sıcaklıklarını ve haftalık programı not edin.
- Isıtmanın kısa süre durması sorun olmayacak bir zaman seçin.
- Wi-Fi adınız, şifreniz ve [modemin Wi-Fi adresi](#modemin-wi-fi-adresi-bssid) yanınızda olsun.

## Paketi yüklemek

Home Assistant'ta **Ayarlar → Marketplace → Bağlantıdan ekle** yolundan `https://github.com/trkenankement/cosa-local` adresini girin. Tür sorulursa **Entegrasyon** seçin. Özel depo eklemek için Marketplace GitHub bağlantısı isteyebilir. Cosa Local'ı yükleyin ve Home Assistant yeniden başlatma isterse tamamlayın. [Resmî Marketplace rehberi](https://www.home-assistant.io/integrations/marketplace/)

## Cihazsız denemek (simülasyon)

1. **Ayarlar → Cihazlar ve hizmetler → Entegrasyon ekle → Cosa Local** yolunu açın.
2. **Önce simülasyonla dene (cihaz gerekmez)** seçeneğini seçin.

"Cosa Local (Simülasyon)" adlı bir kayıt oluşur ve panelin başında **Simülasyon** etiketi görünür. Sahte ev ısınır, soğur ve programı izler. Değişiklikleriniz kombiye gitmez; istatistikler örnek olarak uydurulmuştur. İşiniz bitince kaydı **⋮ → Sil** ile silin.

## Cosa'yı kurmak

1. **Ayarlar → Cihazlar ve hizmetler → Entegrasyon ekle → Cosa Local** yolunu açın ve **Yeni ya da sıfırlanmış Cosa kur (dosya gerekmez)** seçeneğini seçin.
2. Home Assistant'ın IP adresini onaylayın. Cosa'nın IP adresini ve dış sıcaklık kaynağını bilmiyorsanız boş bırakın. **Gönder**'i seçince kayıt oluşur.
3. Aynı pencerede **Cosa'ya Wi-Fi bilgilerini gönder** seçeneğini seçin.
4. Kombinin yanındaki kontrol ünitesinde **Wi-Fi tuşuna** basın. Işık hızlı yanıp sönmeye başlayınca Cosa hazırdır; başlamazsa tuşu birkaç saniye basılı tutun ([resmî Cosa v5 kılavuzu](https://web-files.nuvia.com.tr/Cosa_v5_Kurulum_Kullanim_Kilavuzu.pdf), s. 26-27).
5. Wi-Fi adını, şifreyi ve modemin Wi-Fi adresini yazıp gönderin. Pencere, Cosa bağlanana kadar bekler ve bağlanınca **✓ Cosa bağlandı** yazar.

Bir şey ters giderse pencere nedenini söyler ve yazdıklarınız durur; yalnız şifreyi yeniden yazarsınız. **Daha sonra yapacağım** derseniz bağlama adımı **Yapılandır** altında sizi bekler.

Termostat kendi programını ve ayarlarını korur. Cosa hesabınız ya da konumunuz gerekmez. Termostat ile kontrol ünitesi birbirine eşli olmalıdır; üniteyi kuran kişi bunu yapmıştır. Bu yol 20 Aralık 2026'da önceki bir sürümle gerçek bir cihazda denendi ([doğrulama kaydı](dogrulama.md)).

> [!IMPORTANT]
> Cosa'nın ESPTouch kurulum yöntemi Wi-Fi şifresini kablosuz yayında şifrelemez. Kurulumu güvendiğiniz bir ortamda yapın. Ayrı bir cihaz ağı kullanıyorsanız Cosa'nın Home Assistant'a yerelden erişebildiğini doğrulayın. Entegrasyon Wi-Fi şifresini ayarlarında saklamaz. Ağ parolası değişirse Cosa'ya yeni bilgileri göndermeniz gerekir.

### Modemin Wi-Fi adresi (BSSID)

Cosa'nın bağlanacağı 2,4 GHz yayının adresidir; `aa:bb:cc:dd:ee:ff` biçiminde 12 haneden oluşur. Sırayla deneyin:

1. **Listeden seçin.** Home Assistant'ın çalıştığı makinede Wi-Fi varsa çevredeki ağlar listelenir. Kendi ağınızı seçin.
2. **Modeme bakın.** Modemin arayüzünde kablosuz ağ (2,4 GHz) sayfasında "BSSID" ya da "MAC adresi" olarak yazar.
3. **Windows bilgisayarla.** Bilgisayarı 2,4 GHz ağa bağlayın, Komut İstemi'ni açıp `netsh wlan show interfaces` yazın. "BSSID" satırındaki adrestir.
4. **Android telefonla.** Telefonu 2,4 GHz ağa bağlayın. Wi-Fi ayrıntılarında yazmıyorsa bir Wi-Fi analiz uygulaması ağların adreslerini gösterir.

Birden fazla erişim noktanız varsa kontrol ünitesine en yakın olanın adresini yazın. 2,4 GHz ve 5 GHz ağların adresleri farklıdır.

### Ağı önceden kontrol etmek

Kurulum menüsündeki **Ağımı kontrol et (kayıt oluşturmaz)** Cosa Local'in bu adreste çalışıp çalışamayacağını söyler. Hiçbir şey kaydetmez.

### Birden fazla Cosa

Her Cosa ayrı bir kayıttır ve Home Assistant'ın ayrı bir IP adresini ister. Kayıtlar "Cosa Local", "Cosa Local 2" adını alır; **⋮ → Yeniden adlandır** ile değiştirebilirsiniz.

## Bağlantıdan sonra

- Sol menüde **Cosa Local** paneli görünür. Panel yalnız Home Assistant yöneticilerine açıktır.
- İlk oda ölçümü birkaç dakika gecikebilir; termostat pille çalışır ve seyrek bildirir.
- Küçük bir sıcaklık değişikliği yapın, termostatın ekranında gördükten sonra geri alın.
- Ardından [Cosa'nın internetini kapatın](tamamen-yerel.md).

Bütün ayarlar **Ayarlar → Cihazlar ve hizmetler → Cosa Local → Yapılandır** altındadır:

| Seçenek | Ne işe yarar |
| --- | --- |
| Dış sıcaklık kaynağı | Hava durumu ya da kendi sensörünüz. Tek bir hava durumu varsa kendiliğinden kullanılır |
| Petek suyu sıcaklığı | [Öneri hesabı](petek-suyu-sicakligi.md) ve isteğe bağlı [kombiye yazma](otomatik-yazma.md) |
| Haftalık program ve manuel mod | [Programı Home Assistant yürütsün](tamamen-yerel.md#3-programı-home-assistant-yürütsün) |
| Gaz ve faturalar | [Enerji sayfasındaki gaz kaynağı](isi-karnesi.md#gaz-kaynağı) |
| İstatistik ve depolama | [Kayıt aralığı ve saklama süresi](kullanim.md#geçmiş-ve-istatistikler) |
| Cosa'ya Wi-Fi bilgilerini gönder | İlk bağlantı; Wi-Fi ya da Home Assistant'ın adresi değişince yeniden |
| Cosa'nın bağlanmasına izin ver | Cosa bu adrese zaten yönlendirilmiş, ama bağlantısı kabul edilmiyorsa |
| Yerel ad ve saat hizmeti | Yalnız [saati Home Assistant'tan vermek](tamamen-yerel.md#2-saati-home-assistanttan-vermek) isterseniz |

## Güncelleme

1. [Sürüm notlarına](../CHANGELOG.md) bakın ve yapılandırmanızı yedekleyin. 2.0.0, 1.0 öncesinde elle onaylanmış eski kayıtları açmaz. Bu durum için Onarımlar bildirimi görürseniz eski sürümde erişebildiğiniz kayıtları önce yedekleyin ve gerekiyorsa CSV olarak indirin. Sonra yeniden kurulum adımlarını izleyin.
2. Sürümü **Ayarlar → Güncellemeler** veya **Marketplace → Cosa Local** üzerinden yükleyin. Yeni sürüm listede henüz görünmüyorsa Marketplace paket sayfasında gösterilen sürümü kontrol edin. Home Assistant isterse Core'u yeniden başlatın.
3. 2.0.0 veya daha eski bir sürümden geçiyorsanız **Ayarlar → Cihazlar ve hizmetler → Cosa Local → Yapılandır → Cosa'nın bağlanmasına izin ver** yoluyla bir kez yeniden eşleştirin. Cosa zaten bu Home Assistant adresine bağlanıyorsa Wi-Fi bilgilerini tekrar göndermeniz gerekmez. Bağlanmazsa kontrol ünitesinin bağlantıyı yeniden denemesini bekleyin. Entegrasyon kaydını koruyun, böylece program ve geçmiş istatistikler de yerinde kalır.
4. Paneli yenileyin. Alt kısımdaki çalışan sürümü, **Bağlı** durumunu, oda sıcaklığını, haftalık programı ve geçmiş grafiği kontrol edin.

## Yedekleme, geri yükleme ve adres değişikliği

Yedeğin Home Assistant yapılandırmasını içerdiğini ve saklandığı konumda şifreli olduğunu kontrol edin. Geri yükleme için gereken yedekleme acil durum kitini güvenli bir yerde saklayın. Home Assistant arayüzünden indirilen bir kopya şifresi çözülerek indirilebilir; `.tar` dosyasını ya da acil durum kitini destek bildirimiyle paylaşmayın. [Home Assistant yedekleri](https://www.home-assistant.io/common-tasks/general/backups/) · [Acil durum kiti](https://www.home-assistant.io/more-info/backup-emergency-kit/)

Yedeği başka bir makineye yüklerseniz ya da modem Home Assistant'a yeni bir adres verirse Onarımlar'da bir bildirim çıkar:

1. **Ayarlar → Cihazlar ve hizmetler → Cosa Local → ⋮ → Yeniden yapılandır** adımında yeni IP adresini yazın.
2. **Yapılandır → Cosa'ya Wi-Fi bilgilerini gönder** adımını yapın; Cosa hâlâ eski adresi arar.

## Kaydı silmek

**⋮ → Sil** Cosa Local kaydını ve kendi istatistik geçmişini kaldırır. Geçmişi saklamak için önceden panelin **İstatistik** sekmesinden CSV indirin veya yapılandırmayı yedekleyin. Home Assistant'ın Recorder geçmişi ayrı tutulur; erişim ve saklama süresi Recorder ayarlarına ve yeniden kurulan varlık kimliklerine bağlıdır.

## Sorun giderme

| Belirti | Çözüm |
| --- | --- |
| Kurulumda "8883 numaralı portu … başka bir program kullanıyor" | Aynı IP ve portu hangi hizmetin kullandığını kontrol edin. Mosquitto kullanıyorsanız durdurmadan veya portunu değiştirmeden önce ona bağlı cihazları ve otomasyonları belirleyin. Cosa Local için ayrı bir yerel IP de kullanılabilir. |
| "Cosa yanıt vermedi" | Işığın hızlı yanıp söndüğünü, Wi-Fi adını, şifreyi ve [modemin Wi-Fi adresini](#modemin-wi-fi-adresi-bssid) kontrol edin. Home Assistant kabloyla bağlıysa bazı modemler bu bilgiyi Wi-Fi'a iletmez; [bilgisayardan gönderebilirsiniz](#wi-fi-bilgilerini-bilgisayardan-göndermek). |
| "Cosa henüz bağlanmadı" | Kontrol ünitesinin elektriğini kesip verin. Cosa ve Home Assistant aynı ev ağında olmalı; misafir ağı olmaz. |
| Cosa'nın IP adresi değişti, artık bağlanmıyor | **Yapılandır → Yerel ad ve saat hizmeti** sayfasında adresi düzeltin ya da silin. |
| Cosa bağlanamıyor, günlükte "device login refused" | **Yapılandır → Cosa'nın bağlanmasına izin ver** adımını yapın ve pencereyi bağlanana kadar açık bırakın. |
| Onarımlar: "Cosa'nın yerel hizmeti çalışmıyor" | Yazan portu başka bir program kullanıyor. O programı durdurun ya da **Yapılandır → Yerel ad ve saat hizmeti** sayfasında hizmeti kapatın. Termostat bu sırada çalışır. |
| Onarımlar: Cosa'nın saati yanlış ya da yok | Termostatın saatini düzeltin ya da termostatı ve kontrol ünitesini yeniden başlatın. Kalıcı çözüm için [saat seçeneklerine](tamamen-yerel.md#saat) bakın. |
| Petek suyu önerisi görünmüyor | **Yapılandır → Dış sıcaklık kaynağı** sayfasında "Şu anda kullanılan" satırı boşsa bir kaynak seçin. |
| Panelde ayarın doğrulanmadığı yazıyor | Termostattan onay gelmedi; Cosa Local komutu kendiliğinden tekrarlamaz. Önce termostatın ekranına bakın, sonra paneldeki düğmeyle termostatın durumunu yeniden okutun. |

## Hata bildirmek

1. **Ayarlar → Cihazlar ve hizmetler → Cosa Local → ⋮ → Tanılamayı indir** ile tanılama dosyasını indirin. Cosa Local yalnız belirli durum ve sürüm alanlarını dışa aktarır. Home Assistant'ın eklediği bölümler için de paylaşmadan önce dosyanın tamamını gözden geçirin.
2. Gerekirse ayrıntılı günlüğü açın: `configuration.yaml` dosyasına ekleyip Home Assistant'ı yeniden başlatın, sorunu yeniden oluşturun, sonra **Ayarlar → Sistem → Günlükler** sayfasından ilgili satırları alın.

   ```yaml
   logger:
     default: warning
     logs:
       custom_components.cosa_local: debug
   ```

3. Olağan çalışma sorunları için [hata bildirimi](https://github.com/trkenankement/cosa-local/issues/new/choose) açın. Cihaz modeli ve sürümlerle başlayın. Gerekirse yalnız ilgili satırları ekleyin ve adres, kimlik, parola, erişim anahtarı, Wi-Fi bilgisi veya ev verilerini çıkarın. Ayrıntılı günlüğü topladıktan sonra tekrar kapatın. Güvenlik sorunları için [özel bildirim](../SECURITY.md) kullanın.

## Resmi uygulamaya dönmek

1. **Yapılandır → Yerel ad ve saat hizmeti** sayfasında iki hizmeti de kapatın.
2. Modeminizde, AdGuard Home ya da Pi-hole'da `time.nuvia.com.tr` ve `kiwi-iot.cosa.com.tr` için eklediğiniz kayıtları silin.
3. Modemde Cosa için koyduğunuz internet engelini kaldırın; IPv6 için ayrı bir kural eklediyseniz onu da.
4. Kontrol ünitesinde Wi-Fi tuşuna basın ve cihazı Cosa uygulamasıyla yeniden kurun. Sunucu adresi eski haline döner.
5. Cihaz uygulamada çevrimiçi görününce Cosa Local kaydını [silin](#kaydı-silmek).

## İleri düzey

### Başlangıç dosyasıyla kurmak

Yalnız Cosa'nıza özel bir `cosa_bootstrap.json` dosyanız varsa kullanın. Bu dosya artık gerekmez ve Cosa hesabından üretilemez ([doğrulama kaydı](dogrulama.md)); başkasının dosyası sizin cihazınızda çalışmaz.

1. Dosyayı Home Assistant yapılandırma klasörüne koyun.
2. Kurulum menüsünde **Başlangıç dosyasıyla kur (ileri düzey)** seçeneğini seçin. Sonrası yukarıdakiyle aynıdır.
3. Kurulum bitince **Ayarlar → Onarımlar**'daki "Cosa başlangıç dosyasını silin" bildirimini açıp **Gönder**'i seçin. Dosyada cihazınızın kimlik bilgileri vardır; Cosa Local kendi kopyasını saklar.

<details>
<summary>Dosyanın iskeleti</summary>

```json
{
  "format": "cosa-local-v11-bootstrap-v1",
  "messages": {
    "config":              { "topic": "/endpoint/<E>",     "payload": { "action": "config" } },
    "nodeSetup":           { "topic": "/endpoint/<E>",     "payload": { "action": "nodeSetup" } },
    "configRelaySchedule": { "topic": "/endpoint/<E>",     "payload": { "action": "configRelaySchedule" } },
    "subscription":        { "topic": "/subscription/<R>", "payload": { "action": "subscription" } }
  }
}
```

Alanlar [protokol sayfasında](protokol.md) anlatılır. `config` ve `nodeSetup` zorunlu, diğer ikisi isteğe bağlıdır. Dosyada parola benzeri bir alan varsa dosya reddedilir.

</details>

### Wi-Fi bilgilerini bilgisayardan göndermek

Home Assistant'ın gönderdiği bilgi Cosa'ya ulaşmıyorsa aynı Wi-Fi ağındaki bir bilgisayardan gönderebilirsiniz.

1. Cosa Local kaydınızın 24 haneli kimliğini bulun: `.storage/cosa_local/<kayıt klasörü>/device.json` dosyasında `template → identity → endpoint` alanı. Dosyayı değiştirmeyin ve paylaşmayın.
2. **Yapılandır → Cosa'nın bağlanmasına izin ver** adımını onaylayın ve pencereyi açık bırakın. İzin 10 dakika sürer, pencereyi kapatınca sona erer.
3. Kontrol ünitesinde Wi-Fi tuşuna basın ve depodaki aracı çalıştırın. Şifreyi kendisi sorar:

   ```sh
   python3 tools/cosa_native_setup.py --ssid AGINIZ --bssid aa:bb:cc:dd:ee:ff \
       --local-ip BILGISAYARIN_IP --ha-ip HOME_ASSISTANT_IP --endpoint 24_HANELI_KIMLIK
   ```
