# Kombiye otomatik yazma kuralı

Cosa Local kombinin petek suyu sıcaklığını yalnız **siz bir `number` varlığı seçerseniz** değiştirir. Seçmediyseniz hiçbir şey yazılmaz; öneri yalnız sensörde ve panelde görünür. Bu sayfa seçtiğinizde ne olduğunu anlatır.

Kural 1.0'ın sözleşmesidir: aşağıdaki davranış kasıtlıdır ve testlerle ([sürüm senaryoları](surum-senaryolari.md) A1-A5, G1-G2) korunur.

## Ne zaman yazar

Hepsi birlikte doğru olmalıdır:

1. **Yapılandır → Petek suyu sıcaklığı** sayfasında **Kombinin su sıcaklığı varlığı** (`number`) seçilmiştir. Cosa Local'in kendi `number` varlıkları seçilemez.
2. Petek suyu modu **Öneriyi izle**'dir. **Sabit tut** seçiliyse hiçbir şey yazılmaz.
3. Dış sıcaklık kaynağı güncel ve geçerlidir (hava durumu için en çok 3 saat, sensör için 12 saat eski; -50 ile 45 °C arası).
4. Cihazın durumu bilinir ve ısıtma modundadır; pencere açığı algılanmamıştır ve havalandırma çalışmıyordur.
5. Seçilen çıkışın aralığı, yapılandırdığınız alt ve üst sınırla kesişir ve çıkış cihazın adımına uyar. Yerden ısıtmada üst sınır 45 °C'dir.
6. Kayıtlı mod okunabilmiştir. Okunamıyorsa Home Assistant **Onarımlar**'da bildirim açar ve modu yeniden seçene kadar yazılmaz.

## Ne sıklıkla yazar

- İki yazma arasında en az **600 saniye** geçer. Entegrasyon yeniden yüklense ya da sistem saati düzeltilse de bu süre kısalmaz.
- Yeni değer çıkıştaki değerden **1 K'den az** farklıysa yazılmaz.
- Değer her zaman çıkışın alt ve üst sınırına ve adımına yuvarlanır. Tek yazmanın büyüklüğüne ek bir sınır yoktur.

## Ne olursa durur

- Kombi entegrasyonu yanıt vermezse (30 saniye) bu tur atlanır, günlüğe uyarı yazılır, tekrar 600 saniye sonra denenir. Hata durumunda başka bir şey değiştirilmez.
- Dış sıcaklık kaynağı kesilirse son hesap "eski" olarak işaretlenir ve **yeni değer yazılmaz**.
- Bir ayar kaydı doğrulanamazsa (disk dolu, salt okunur) otomatik çıkış başlamaz.

## Kapatmak

**Yapılandır → Petek suyu sıcaklığı** sayfasında **Kombinin su sıcaklığı varlığı** alanını boş bırakın. Yazılmış son değer kombide kalır; Cosa Local onu geri almaz.

## Neden bu kadar temkinli

Cosa Local seçtiğiniz `number` varlığına, yapılandırılan aralık ile varlığın bildirdiği aralığın kesişiminde bir değer gönderir. Bu denetim, yanlış varlığın seçilmesini ya da kombi entegrasyonunun yanlış değer bildirmesini önleyemez. Özelliği açmadan önce varlığın gerçekten kalorifer gidiş suyu ayarına ait olduğunu ve aralığın ekipmanınıza uygun olduğunu doğrulayın. Kombinin kendi emniyet düzenekleri bu özelliğin dışında çalışır. Tek bir yazmanın büyüklüğü için ayrı bir sınır bulunmaz; komutlar arasında en az 600 saniye geçer.
