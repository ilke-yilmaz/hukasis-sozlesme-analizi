import json
import re
import sys
from typing import Any

try:
    from backend.parser import parse_document, split_into_clauses
except ImportError:
    from parser import parse_document, split_into_clauses


def _tr_lower(text: str) -> str:
    """Türkçe büyük/küçük harf dönüşümünü (İ->i, I->ı) doğru şekilde yapar."""
    return text.replace("İ", "i").replace("I", "ı").lower()


def _parse_tr_number(raw: str) -> float:
    """'1.000.000' veya '45.000,50' biçimindeki Türkçe sayıları float'a çevirir."""
    cleaned = raw.strip().replace(".", "").replace(",", ".")
    return float(cleaned)


class ContractRuleEngine:
    """
    Çoklu Sözleşme Türü Destekli Hibrit Hukuki Kural ve Çapraz Çelişki Motoru:
    - İş Sözleşmesi (`is`)    : 4857 sayılı İş Kanunu + 6098 sayılı TBK
    - Kira Sözleşmesi (`kira`): 6098 sayılı TBK (m. 342, m. 344, m. 346, m. 347, m. 352)
    - Gizlilik / NDA (`nda`)  : 6098 sayılı TBK + 6102 sayılı TTK (Ticari Sır)
    Ayrıca maddeler arası çapraz mantıksal çelişki (cross-clause consistency) denetimi
    ve revize yasal metin önerileri üretir.
    """

    CONTRACT_TYPE_META: dict[str, dict[str, str]] = {
        "is": {
            "code": "is",
            "label": "İş Sözleşmesi",
            "legislation": "4857 sayılı İş Kanunu · 6098 sayılı TBK · 7036 sayılı İş Mahkemeleri K. · 6698 sayılı KVKK",
        },
        "kira": {
            "code": "kira",
            "label": "Kira Sözleşmesi",
            "legislation": "6098 sayılı TBK (Konut ve Çatılı İşyeri Kiraları)",
        },
        "nda": {
            "code": "nda",
            "label": "Gizlilik Sözleşmesi (NDA)",
            "legislation": "6098 sayılı TBK · 6102 sayılı TTK · 6698 KVKK",
        },
        "satis": {
            "code": "satis",
            "label": "Satış Sözleşmesi",
            "legislation": "6098 sayılı TBK (Satış Sözleşmesi m. 207-281) · 6502 sayılı TKHK",
        },
    }

    # Sözleşme türüne göre zorunlu bölümler ve revize DOCX için örnek taslak maddeler
    REQUIRED_SECTIONS_BY_TYPE: dict[str, dict[str, dict[str, Any]]] = {
        "is": {
            "TARAFLAR": {
                "title_keywords": ["taraf"],
                "content_keywords": ["işveren", "işçi"],
                "require_all_content": True,
                "level": "RED",
                "law_reference": "4857 sayılı İş Kanunu m. 8",
                "explanation": "Sözleşmede işveren ve işçinin kimlik/unvan bilgileri açıkça yer almalıdır.",
                "suggestion": "Tarafların tam unvan, ad-soyad, adres ve iletişim bilgilerini içeren bir 'Taraflar' maddesi ekleyin.",
                "draft_clause": "İşbu sözleşme, bir tarafta [İŞVEREN UNVANI] (İŞVEREN) ile diğer tarafta [İŞÇİ ADI SOYADI] (İŞÇİ) arasında akdedilmiştir.",
            },
            "ÜCRET VE ÖDEME": {
                "title_keywords": ["ücret", "maaş"],
                "content_keywords": ["aylık", "net ücret", "brüt ücret", "ücret öden", "maaş"],
                "require_all_content": False,
                "level": "RED",
                "law_reference": "4857 sayılı İş Kanunu m. 32",
                "explanation": "İşçiye ödenecek ücret miktarı, ödeme dönemi ve ödeme şekli sözleşmede belirtilmelidir.",
                "suggestion": "Ücretin tutarını (net/brüt), ödeme gününü ve banka yoluyla ödeme esasını düzenleyen bir madde ekleyin.",
                "draft_clause": "İşçinin aylık ücreti her ayın en geç 5. iş gününe kadar işçinin yazılı olarak bildirdiği banka hesabına yatırılır.",
            },
            "ÇALIŞMA SÜRESİ": {
                "title_keywords": ["çalışma süre", "mesai"],
                "content_keywords": ["haftalık", "çalışma süresi", "çalışma saat"],
                "require_all_content": False,
                "level": "YELLOW",
                "law_reference": "4857 sayılı İş Kanunu m. 63",
                "explanation": "Haftalık çalışma düzeni ve mesai saatleri açıkça düzenlenmelidir.",
                "suggestion": "Haftalık en çok 45 saat olacak şekilde çalışma saatlerini ve fazla mesai esaslarını belirten bir madde ekleyin.",
                "draft_clause": "Haftalık normal çalışma süresi 4857 sayılı İş Kanunu m. 63 uyarınca en çok 45 saattir. Fazla çalışmalar yıllık 270 saati aşmamak kaydıyla işçinin yazılı onayı ile yapılır.",
            },
            "FESİH VE BİLDİRİM SÜRELERİ": {
                "title_keywords": ["fesih", "ihbar", "sona erme"],
                "content_keywords": [
                    "ihbar süresi",
                    "ihbar süreleri",
                    "ihbar tazminatı",
                    "fesih bildirimi",
                    "bildirim süreleri",
                    "haklı nedenle fesih",
                    "sözleşmenin feshi",
                    "sözleşmenin sona ermesi",
                    "madde 17",
                ],
                "require_all_content": False,
                "level": "YELLOW",
                "law_reference": "4857 sayılı İş Kanunu m. 17, m. 24-25",
                "explanation": "Sözleşmenin sona erme koşulları ve kıdeme bağlı ihbar bildirim süreleri düzenlenmemiştir.",
                "suggestion": "4857 sayılı İş Kanunu m. 17'deki kıdeme göre 2, 4, 6 ve 8 haftalık ihbar süreleri ile fesih prosedürünü ekleyin.",
                "draft_clause": "Belirsiz süreli iş sözleşmesinin feshinde 4857 sayılı İş Kanunu m. 17 uyarınca kıdeme bağlı 2, 4, 6 ve 8 haftalık bildirim sürelerine uyulur. Tarafların m. 24 ve m. 25 kapsamındaki haklı nedenle fesih hakları saklıdır.",
            },
            "YILLIK ÜCRETLİ İZİN": {
                "title_keywords": ["yıllık izin", "izin"],
                "content_keywords": ["yıllık izin", "yıllık ücretli izin", "ücretli izin hakkı"],
                "require_all_content": False,
                "level": "YELLOW",
                "law_reference": "4857 sayılı İş Kanunu m. 53",
                "explanation": "İşçinin yıllık ücretli izin hakkı ve kullanım esasları sözleşmede yer almamaktadır.",
                "suggestion": "Kıdeme göre en az 14, 20 ve 26 günlük yıllık ücretli izin haklarını düzenleyen bir madde ekleyin.",
                "draft_clause": "İşçi, 4857 sayılı İş Kanunu m. 53 uyarınca en az bir yıl çalıştıktan sonra kıdemine göre 14, 20 veya 26 iş günü yıllık ücretli izin hakkına sahiptir.",
            },
            "YETKİLİ MAHKEME VE UYUŞMAZLIK": {
                "title_keywords": ["yetkili mahkeme", "uyuşmazlık", "yetki"],
                "content_keywords": [
                    "yetkili mahkeme",
                    "iş mahkemeleri",
                    "icra daireleri",
                    "arabuluculuk",
                    "uyuşmazlıkların çözümü",
                ],
                "require_all_content": False,
                "level": "YELLOW",
                "law_reference": "7036 sayılı İş Mahkemeleri Kanunu m. 3 ve m. 6",
                "explanation": "Uyuşmazlık halinde başvurulacak zorunlu arabuluculuk ve yetkili iş mahkemesi belirtilmemiştir.",
                "suggestion": "Uyuşmazlıklarda arabuluculuk ve kanunen yetkili iş mahkemelerinin yetkisini belirten bir madde ekleyin.",
                "draft_clause": "İşbu sözleşmeden doğan uyuşmazlıklarda 7036 sayılı Kanun uyarınca zorunlu arabuluculuk süreci işletilir; anlaşma sağlanamazsa kanunen yetkili İş Mahkemeleri ve İcra Daireleri yetkilidir.",
            },
            "KİŞİSEL VERİLERİN KORUNMASI (KVKK)": {
                "title_keywords": ["kvkk", "kişisel veri"],
                "content_keywords": [
                    "6698",
                    "kvkk",
                    "kişisel verilerin korunması",
                    "kişisel veri",
                    "aydınlatma metni",
                ],
                "require_all_content": False,
                "level": "YELLOW",
                "law_reference": "6698 sayılı KVKK m. 5, m. 6 ve m. 10",
                "explanation": "İşçinin özlük ve kişisel verilerinin işlenmesi, saklanması ve aydınlatma yükümlülüğüne ilişkin KVKK düzenlemesi yer almamaktadır.",
                "suggestion": "6698 sayılı KVKK kapsamında veri işleme amaçlarını, saklama süresini ve aydınlatma metnine atıf içeren bir madde ekleyin.",
                "draft_clause": "İşveren, işçiye ait kişisel verileri 6698 sayılı Kişisel Verilerin Korunması Kanunu (KVKK) hükümlerine uygun olarak iş sözleşmesinin ifası ve yasal yükümlülükler kapsamında işler; özel nitelikli kişisel veriler için açık rıza ve aydınlatma yükümlülüğünü yerine getirir.",
            },
        },
        "kira": {
            "TARAFLAR VE KİRALANAN": {
                "title_keywords": ["taraf", "kiralanan"],
                "content_keywords": ["kiracı", "kiralayan", "kiraya veren"],
                "require_all_content": False,
                "level": "RED",
                "law_reference": "6098 sayılı TBK m. 299",
                "explanation": "Kiraya veren, kiracı ve kiralanan taşınmazın açık adresi sözleşmede belirtilmelidir.",
                "suggestion": "Tarafların kimlik bilgilerini ve taşınmazın açık adres/tapu bilgilerini ekleyin.",
                "draft_clause": "İşbu kira sözleşmesi, Kiraya Veren ile Kiracı arasında aşağıda açık adresi belirtilen taşınmazın kiralanması amacıyla düzenlenmiştir.",
            },
            "KİRA BEDELİ VE ÖDEME": {
                "title_keywords": ["kira bedel", "ödeme"],
                "content_keywords": ["aylık", "kira bedeli", "banka"],
                "require_all_content": False,
                "level": "RED",
                "law_reference": "6098 sayılı TBK m. 313-314",
                "explanation": "Aylık kira bedeli, ödeme günü ve banka hesabı bilgisi açıkça yer almalıdır.",
                "suggestion": "Kira tutarını, ödeme tarihini ve IBAN/banka ödeme esasını sözleşmeye yazın.",
                "draft_clause": "Aylık kira bedeli her ayın en geç 5. iş gününe kadar Kiraya Veren'in banka hesabına 'kira bedeli' açıklamasıyla ödenir.",
            },
            "KİRA ARTIŞ ORANI": {
                "title_keywords": ["artış", "yenileme"],
                "content_keywords": ["tüfe", "artış oranı", "artırılacak"],
                "require_all_content": False,
                "level": "YELLOW",
                "law_reference": "6098 sayılı TBK m. 344",
                "explanation": "Yenilenen kira dönemindeki artış esasları düzenlenmemiştir.",
                "suggestion": "Kira artışının bir önceki kira yılında TÜFE 12 aylık ortalamasını geçmeyeceğini açıkça ekleyin.",
                "draft_clause": "Yenilenen kira dönemlerinde kira bedeli, 6098 sayılı TBK m. 344 uyarınca bir önceki kira yılında TÜFE'deki on iki aylık ortalamalara göre değişim oranını geçmemek koşuluyla artırılır.",
            },
            "DEPOZİTO VE GÜVENCE": {
                "title_keywords": ["depozito", "güvence"],
                "content_keywords": ["depozito", "güvence bedeli"],
                "require_all_content": False,
                "level": "YELLOW",
                "law_reference": "6098 sayılı TBK m. 342",
                "explanation": "Depozito tutarı ve iade şartları belirtilmemiştir.",
                "suggestion": "En fazla 3 aylık kira bedeliyle sınırlı olmak üzere vadeli banka hesabına yatırılacak güvence şartını düzenleyin.",
                "draft_clause": "Kiracı tarafından verilen güvence bedeli 3 aylık kira bedelini aşamaz ve 6098 sayılı TBK m. 342 uyarınca vadeli tasarruf hesabına yatırılır.",
            },
            "DEMİRBAŞ VE YAN GİDER PAYLAŞIMI": {
                "title_keywords": ["demirbaş", "aidat", "yan gider", "teslim"],
                "content_keywords": ["demirbaş", "aidat", "yan gider", "elektrik", "doğalgaz", "teslim tutanağı"],
                "require_all_content": False,
                "level": "YELLOW",
                "law_reference": "6098 sayılı TBK m. 301 ve m. 341",
                "explanation": "Taşınmazın mevcut durumu, demirbaş listesi ve aidat/yan gider paylaşımı sözleşmede yer almamaktadır.",
                "suggestion": "Teslim tutanağı, demirbaş listesi ve olağan kullanım giderleri (aidat, elektrik, su) ile malik giderlerinin ayrımını ekleyin.",
                "draft_clause": "Kiralanan taşınmaz eksiksiz ve kullanıma elverişli olarak demirbaş tutanağı ile teslim edilmiştir. Kullanıma bağlı aidat ve abonelik giderleri Kiracıya, taşınmazın esaslı onarım ve demirbaş giderleri Kiraya Verene aittir.",
            },
            "YETKİLİ MAHKEME VE ARABULUCULUK": {
                "title_keywords": ["yetkili mahkeme", "uyuşmazlık", "arabuluculuk"],
                "content_keywords": ["yetkili mahkeme", "sulh hukuk", "arabuluculuk", "mahkemeleri yetkilidir"],
                "require_all_content": False,
                "level": "YELLOW",
                "law_reference": "6325 sayılı Kanun m. 18/B (Kira Uyuşmazlıklarında Zorunlu Arabuluculuk)",
                "explanation": "Kira uyuşmazlıklarında dava şartı arabuluculuk ve yetkili mahkeme belirtilmemiştir.",
                "suggestion": "Taşınmazın bulunduğu yer Sulh Hukuk Mahkemeleri ve zorunlu arabuluculuk hükmünü ekleyin.",
                "draft_clause": "İşbu kira sözleşmesinden doğan uyuşmazlıklarda öncelikle 6325 sayılı Kanun uyarınca dava şartı arabuluculuk yoluna başvurulur; anlaşma sağlanamazsa taşınmazın bulunduğu yer Sulh Hukuk Mahkemeleri ve İcra Daireleri yetkilidir.",
            },
        },
        "nda": {
            "TARAFLAR VE AMAÇ": {
                "title_keywords": ["taraf", "amaç", "konu"],
                "content_keywords": ["ifşa eden", "alan taraf", "taraflar"],
                "require_all_content": False,
                "level": "RED",
                "law_reference": "6098 sayılı TBK m. 1",
                "explanation": "Gizli bilgiyi paylaşan ve alan taraflar ile bilgi paylaşım amacı açıkça tanımlanmalıdır.",
                "suggestion": "Tarafların unvanlarını ve gizli bilginin yalnızca hangi proje/amaç kapsamında kullanılabileceğini yazın.",
                "draft_clause": "İşbu Gizlilik Sözleşmesi, İfşa Eden Taraf ile Alan Taraf arasında yalnızca belirtilen iş birliği ve değerlendirme amacı doğrultusunda paylaşılan bilgilerin korunması için düzenlenmiştir.",
            },
            "GİZLİ BİLGİNİN TANIMI": {
                "title_keywords": ["gizli bilgi", "tanım"],
                "content_keywords": ["gizli bilgi", "ticari sır"],
                "require_all_content": False,
                "level": "RED",
                "law_reference": "6102 sayılı TTK m. 55",
                "explanation": "Hangi verilerin gizli bilgi kapsamına girdiği somut olarak tanımlanmalıdır.",
                "suggestion": "Teknik, ticari, finansal ve kişisel verileri kapsayan açık bir Gizli Bilgi tanımı ekleyin.",
                "draft_clause": "Taraflarca yazılı, sözlü veya dijital ortamda paylaşılan ve kamuya açık olmayan tüm ticari, teknik, finansal veriler ile fikri hak unsurları Gizli Bilgi kapsamındadır.",
            },
            "GİZLİ BİLGİNİN İSTİSNALARI": {
                "title_keywords": ["istisna", "kapsam dışı"],
                "content_keywords": [
                    "kamuya açık",
                    "kamuya mal olmuş",
                    "yasal zorunluluk",
                    "mahkeme kararı",
                    "bağımsız olarak geliştirilen",
                    "istisnalar",
                ],
                "require_all_content": False,
                "level": "RED",
                "law_reference": "6098 sayılı TBK m. 27 ve Ölçülülük İlkesi",
                "explanation": "Gizli bilginin istisnaları (kamuya açık bilgiler, mahkeme/resmi makam talebiyle ifşa, bağımsız geliştirme) sözleşmede yer almamaktadır.",
                "suggestion": "Kamuya açık hale gelen, yasal zorunlulukla açıklanması gereken veya taraflarca bağımsız geliştirilen bilgilerin gizlilik kapsamı dışında olduğunu belirten 'İstisnalar' maddesi ekleyin.",
                "draft_clause": "Aşağıdaki bilgiler Gizli Bilgi kapsamı dışındadır: (a) Alan Tarafın kusuru olmaksızın kamuya açık hale gelen bilgiler, (b) İfşa öncesinde Alan Tarafça bilinen veya bağımsız olarak geliştirilen bilgiler, (c) Kanun veya kesinleşmiş mahkeme/resmi kurum emri gereğince açıklanması zorunlu olan bilgiler.",
            },
            "SÜRE VE YÜRÜRLÜK": {
                "title_keywords": ["süre", "yürürlük"],
                "content_keywords": ["yürürlüğe", "süreyle", "yıl boyunca", "yıl süre"],
                "require_all_content": False,
                "level": "YELLOW",
                "law_reference": "6098 sayılı TBK m. 27",
                "explanation": "Gizlilik yükümlülüğünün başlangıç ve bitiş süresi açıkça belirlenmelidir.",
                "suggestion": "Sözleşmenin sona ermesinden itibaren makul bir süre (genellikle 3-5 yıl) belirleyin.",
                "draft_clause": "İşbu sözleşme imza tarihinde yürürlüğe girer ve ticari sır niteliğindeki bilgiler hariç gizlilik yükümlülüğü sözleşmenin sona ermesinden itibaren 5 yıl süreyle devam eder.",
            },
            "İADE VE İMHA YÜKÜMLÜLÜĞÜ": {
                "title_keywords": ["iade", "imha", "teslim"],
                "content_keywords": ["iade", "imha", "silinmesi", "kopyaların imhası"],
                "require_all_content": False,
                "level": "YELLOW",
                "law_reference": "6698 sayılı KVKK m. 7 ve Sözleşmesel Veri Güvenliği",
                "explanation": "İş ilişkisi bittiğinde gizli belgelerin ve dijital kopyaların nasıl iade veya imha edileceği düzenlenmemiştir.",
                "suggestion": "Talep halinde veya sözleşme bitiminde gizli bilgilerin en geç 15 gün içinde iade/imha edileceğine dair madde ekleyin.",
                "draft_clause": "Sözleşmenin sona ermesi veya İfşa Eden Tarafın yazılı talebi üzerine, Alan Taraf elindeki tüm gizli belge ve dijital kopyaları en geç 15 gün içinde iade eder veya geri döndürülemez şekilde imha ederek yazılı teyit sunar.",
            },
            "YETKİLİ MAHKEME": {
                "title_keywords": ["yetkili mahkeme", "uyuşmazlık", "yetki"],
                "content_keywords": ["yetkili mahkeme", "mahkemeleri", "icra daireleri", "tahkim"],
                "require_all_content": False,
                "level": "YELLOW",
                "law_reference": "6100 sayılı HMK m. 17",
                "explanation": "Uyuşmazlık halinde uygulanacak hukuk ve yetkili mahkeme belirtilmemiştir.",
                "suggestion": "Türk Hukukunun uygulanacağını ve yetkili mahkemeleri belirten bir madde ekleyin.",
                "draft_clause": "İşbu sözleşme Türk Hukukuna tabi olup, uyuşmazlıklarda tarafların kararlaştırdığı yer Mahkemeleri ve İcra Daireleri yetkilidir.",
            },
        },
        "satis": {
            "TARAFLAR (SATICI VE ALICI)": {
                "title_keywords": ["taraf", "satıcı", "alıcı"],
                "content_keywords": ["satıcı", "alıcı"],
                "require_all_content": True,
                "level": "RED",
                "law_reference": "6098 sayılı TBK m. 207",
                "explanation": "Satıcı ve alıcının açık kimlik/unvan ve tebligat bilgileri sözleşmede yer almalıdır.",
                "suggestion": "Satıcı ve Alıcının tam unvan, ad-soyad, vergi/TC kimlik ve adres bilgilerini içeren bir 'Taraflar' maddesi ekleyin.",
                "draft_clause": "İşbu Satış Sözleşmesi, bir tarafta [SATICI UNVANI] (SATICI) ile diğer tarafta [ALICI UNVANI] (ALICI) arasında akdedilmiştir.",
            },
            "SATIŞ KONUSU MAL / TAŞINMAZ": {
                "title_keywords": ["konu", "satılan", "mal", "taşınmaz", "ürün"],
                "content_keywords": ["satış konusu", "satılan", "taşınmaz", "ürün", "mal", "araç"],
                "require_all_content": False,
                "level": "RED",
                "law_reference": "6098 sayılı TBK m. 207",
                "explanation": "Satışa konu mal, ürün veya taşınmazın nitelikleri ve miktarı açıkça tanımlanmalıdır.",
                "suggestion": "Satılanın teknik özelliklerini, miktarını veya tapu/şasi bilgilerini açıkça sözleşmeye ekleyin.",
                "draft_clause": "Satışın konusu, nitelikleri ve miktarı ekli teknik şartnamede/listede belirtilen malın mülkiyet ve zilyetliğinin Alıcıya devridir.",
            },
            "SATIŞ BEDELİ VE ÖDEME": {
                "title_keywords": ["bedel", "fiyat", "ödeme", "ücret"],
                "content_keywords": ["satış bedeli", "ödeme", "tutar", "tl", "usd", "eur", "iban"],
                "require_all_content": False,
                "level": "RED",
                "law_reference": "6098 sayılı TBK m. 207 ve m. 232",
                "explanation": "Satış bedeli, para birimi, KDV durumu ve ödeme vadeleri açıkça belirlenmelidir.",
                "suggestion": "Toplam satış bedelini, ödeme tarihlerini ve banka/IBAN ödeme koşullarını ekleyin.",
                "draft_clause": "Toplam satış bedeli KDV dahil/hariç olarak belirlenmiş olup, teslim tarihinde Satıcının yazılı olarak bildirdiği banka hesabına ödenir.",
            },
            "TESLİM VE MÜLKİYETİN DEVRİ": {
                "title_keywords": ["teslim", "devir", "mülkiyet", "hasar"],
                "content_keywords": ["teslim", "devir", "mülkiyet", "hasar", "zilyetlik"],
                "require_all_content": False,
                "level": "YELLOW",
                "law_reference": "6098 sayılı TBK m. 208 ve m. 210",
                "explanation": "Satılanın teslim yeri, teslim tarihi ve hasarın geçiş anı düzenlenmemiştir.",
                "suggestion": "Teslim tarihini, teslim yerini ve hasarın teslim anında Alıcıya geçeceğini düzenleyen bir madde ekleyin.",
                "draft_clause": "Satılan, belirlenen tarihte ve yerde Alıcıya teslim edilir; 6098 sayılı TBK m. 208 uyarınca yarar ve hasar zilyetliğin devriyle Alıcıya geçer.",
            },
            "AYIPTAN SORUMLULUK VE GARANTİ": {
                "title_keywords": ["ayıp", "garanti", "sorumluluk"],
                "content_keywords": ["ayıp", "garanti", "iade", "değişim", "kusur"],
                "require_all_content": False,
                "level": "YELLOW",
                "law_reference": "6098 sayılı TBK m. 219-227",
                "explanation": "Satılanda ortaya çıkabilecek ayıplara karşı bildirim süresi ve seçimlik haklar belirtilmemiştir.",
                "suggestion": "TBK m. 219-227 kapsamında ayıptan sorumluluk, muayene/ihbar süreleri ve garanti şartlarını ekleyin.",
                "draft_clause": "Satıcı, satılanın sözleşmede kararlaştırılan niteliklere uygun olmasından ve 6098 sayılı TBK m. 219 vd. uyarınca ayıptan sorumludur.",
            },
            "YETKİLİ MAHKEME VE UYUŞMAZLIK": {
                "title_keywords": ["yetkili mahkeme", "uyuşmazlık", "yetki"],
                "content_keywords": ["yetkili mahkeme", "mahkemeleri", "icra daireleri", "tüketici", "arabuluculuk"],
                "require_all_content": False,
                "level": "YELLOW",
                "law_reference": "6100 sayılı HMK m. 17",
                "explanation": "Uyuşmazlık halinde başvurulacak yetkili mahkeme ve icra daireleri belirtilmemiştir.",
                "suggestion": "Türk Hukukunun uygulanacağını ve yetkili mahkemeleri belirten bir madde ekleyin.",
                "draft_clause": "İşbu satış sözleşmesinden doğan uyuşmazlıklarda Türk Hukuku uygulanır ve kanunen yetkili Mahkemeler ile İcra Daireleri yetkilidir.",
            },
        },
    }

    SCORE_WEIGHTS = {
        "RED_FINDING": 18,
        "YELLOW_FINDING": 9,
        "CONTRADICTION_RED": 20,
        "CONTRADICTION_YELLOW": 10,
        "MISSING_RED": 14,
        "MISSING_YELLOW": 7,
    }

    TURKISH_NUMBER_WORDS = {
        "bir": 1,
        "iki": 2,
        "üç": 3,
        "dört": 4,
        "beş": 5,
        "altı": 6,
        "yedi": 7,
        "sekiz": 8,
        "dokuz": 9,
        "on": 10,
        "on iki": 12,
    }

    MAJOR_TR_CITIES = {
        "istanbul": "İstanbul",
        "ankara": "Ankara",
        "izmir": "İzmir",
        "bursa": "Bursa",
        "antalya": "Antalya",
        "adana": "Adana",
        "konya": "Konya",
        "kocaeli": "Kocaeli",
        "gaziantep": "Gaziantep",
        "mersin": "Mersin",
        "eskişehir": "Eskişehir",
        "kayseri": "Kayseri",
        "samsun": "Samsun",
        "trabzon": "Trabzon",
        "diyarbakır": "Diyarbakır",
    }

    INVALID_CONTRACT_ERROR = (
        "Yüklenen belge geçerli bir hukuki sözleşme (İş, Kira, Gizlilik veya Satış Sözleşmesi) "
        "formatında görünmüyor. Lütfen yalnızca desteklenen sözleşme türlerinden birini yükleyin."
    )

    CONTRACT_DOMAIN_INDICATORS = (
        "sözleşme",
        "madde",
        "taraflar",
        "işveren",
        "işçi",
        "kiracı",
        "kiraya veren",
        "kiralayan",
        "kiralanan",
        "gizli bilgi",
        "ifşa eden",
        "satıcı",
        "alıcı",
        "satış bedeli",
        "satış sözleşmesi",
        "yüklenici",
        "taahhüt",
        "yürürlük",
        "fesih",
        "tazminat",
        "hüküm",
        "imza",
        "kanun",
        "tbk",
        "4857",
    )

    # İlk sayfa / başlık öncelikli kesin sözleşme türü kalıpları
    HEADER_TYPE_PATTERNS: dict[str, tuple[str, ...]] = {
        "kira": (
            "kira sözleşmesi",
            "kira kontratı",
            "kira akdi",
            "konut kira",
            "işyeri kira",
            "taşınmaz kira",
            "gayrimenkul kira",
        ),
        "satis": (
            "satış sözleşmesi",
            "alım satım sözleşmesi",
            "alım-satım sözleşmesi",
            "taşınmaz satış",
            "gayrimenkul satış",
            "araç satış",
            "satış vaadi sözleşmesi",
            "mal satış",
        ),
        "nda": (
            "gizlilik sözleşmesi",
            "gizlilik taahhütnamesi",
            "gizlilik ve ifşa etmeme",
            "non-disclosure agreement",
            "nda sözleşmesi",
        ),
        "is": (
            "iş sözleşmesi",
            "hizmet sözleşmesi",
            "belirsiz süreli iş",
            "belirli süreli iş",
            "kısmi süreli iş",
            "iş akdi",
        ),
    }

    TYPE_BODY_KEYWORDS: dict[str, tuple[str, ...]] = {
        "kira": (
            "kiracı",
            "kiraya veren",
            "kiralayan",
            "kiralanan",
            "kira bedel",
            "kira sözleşme",
            "kira kontrat",
            "depozito",
            "tahliye",
            "mesken",
            "tüfe",
        ),
        "satis": (
            "satıcı",
            "alıcı",
            "satış bedel",
            "satış sözleşme",
            "alım satım",
            "satılan",
            "mülkiyetin devri",
            "ayıptan sorumluluk",
            "teslim tutanağı",
            "tapu devri",
            "kapora",
        ),
        "nda": (
            "gizli bilgi",
            "ifşa eden",
            "alan taraf",
            "nda",
            "gizlilik sözleşmesi",
            "ticari sır",
            "gizlilik yükümlülüğü",
        ),
        "is": (
            "işveren",
            "işçi",
            "iş sözleşmesi",
            "deneme süresi",
            "fazla çalışma",
            "fazla mesai",
            "4857",
            "yıllık ücretli izin",
            "kıdem tazminatı",
            "ihbar tazminatı",
        ),
    }

    def validate_contract_document(
        self, full_text: str, clauses: list[dict[str, Any]]
    ) -> None:
        """
        Yüklenen belgenin gerçekten bir hukuki sözleşme olup olmadığını doğrular.
        En az 2 farklı hukuk/sözleşme göstergesi içermeyen alakasız belgeleri reddeder.
        """
        clauses_text = " ".join(
            f"{c.get('title', '')} {c.get('content', '')}" for c in (clauses or [])
        )
        combined = _tr_lower(f"{full_text or ''}\n{clauses_text}").strip()
        if not combined:
            raise ValueError(self.INVALID_CONTRACT_ERROR)

        matched_indicators = sum(
            1 for kw in self.CONTRACT_DOMAIN_INDICATORS if kw in combined
        )
        if matched_indicators < 2:
            raise ValueError(self.INVALID_CONTRACT_ERROR)

    def _detect_explicit_header_type(
        self, full_text: str, clauses: list[dict[str, Any]]
    ) -> str | None:
        """
        Belgenin ilk sayfasındaki üst başlıklara (ilk 10 satır ve ilk 1200 karakter)
        bakarak sözleşme türünü ('kira', 'satis', 'nda', 'is') doğrudan belirler.
        """
        source_text = full_text or "\n".join(
            f"{c.get('title', '')}\n{c.get('content', '')}" for c in (clauses or [])[:3]
        )
        lines = [ln.strip() for ln in source_text.splitlines() if ln.strip()]
        top_title_block = _tr_lower("\n".join(lines[:10]))
        first_page_block = _tr_lower(source_text[:1800])

        # 1. Öncelik: İlk 10 satırdaki ana başlık
        top_matches: list[str] = []
        for ctype, patterns in self.HEADER_TYPE_PATTERNS.items():
            if any(p in top_title_block for p in patterns):
                top_matches.append(ctype)
        if len(top_matches) == 1:
            return top_matches[0]

        # 2. Öncelik: İlk sayfanın tamamında (ilk 1800 karakter) geçen açık sözleşme adı
        page_matches: list[str] = []
        for ctype, patterns in self.HEADER_TYPE_PATTERNS.items():
            if any(p in first_page_block for p in patterns):
                page_matches.append(ctype)
        if len(page_matches) == 1:
            return page_matches[0]

        return None

    def detect_contract_type(
        self, clauses: list[dict[str, Any]], full_text: str = ""
    ) -> str:
        """
        Önce belgenin ilk sayfası / başlığına, ardından tüm madde içeriklerine bakarak
        sözleşme türünü ('is', 'kira', 'nda', 'satis') otomatik tahmin eder.
        Hiçbir desteklenen türe ait yeterli sinyal yoksa ValueError fırlatır.
        """
        clauses_combined = " ".join(f"{c['title']} {c['content']}" for c in clauses)
        full_lower = _tr_lower(f"{full_text or ''}\n{clauses_combined}")
        first_page_lower = _tr_lower((full_text or clauses_combined)[:1800])

        header_type = self._detect_explicit_header_type(full_text, clauses)

        scores: dict[str, int] = {}
        body_hits: dict[str, int] = {}
        for ctype, keywords in self.TYPE_BODY_KEYWORDS.items():
            hits_all = sum(1 for k in keywords if k in full_lower)
            hits_page1 = sum(1 for k in keywords if k in first_page_lower)
            header_bonus = 10 if header_type == ctype else 0
            body_hits[ctype] = hits_all
            scores[ctype] = header_bonus + (hits_page1 * 2) + hits_all

        best_type = max(scores, key=lambda t: scores[t])
        if header_type and body_hits.get(header_type, 0) >= 1:
            return header_type
        if max(body_hits.values()) < 2:
            raise ValueError(self.INVALID_CONTRACT_ERROR)
        return best_type

    def analyze_clauses(
        self,
        clauses: list[dict[str, Any]],
        contract_type: str = "auto",
        full_text: str = "",
    ) -> dict[str, Any]:
        """
        Parçalanmış sözleşme maddelerini önce sözleşme alan doğrulamasından geçirir,
        ilk sayfa başlığı ve içerikten sözleşme türünü tespit eder, maddeler arası
        mantıksal çelişkileri ve eksik bölümleri çıkarıp 0-100 arası risk skoru üretir.
        """
        self.validate_contract_document(full_text, clauses)

        if contract_type not in self.CONTRACT_TYPE_META:
            resolved_type = self.detect_contract_type(clauses, full_text=full_text)
        else:
            resolved_type = contract_type
            # Kullanıcı farklı bir tür seçili bıraksa bile ilk sayfa başlığı açıkça başka bir
            # sözleşme türünü (örn. "KİRA SÖZLEŞMESİ" veya "SATIŞ SÖZLEŞMESİ") beyan ediyorsa
            # belgeyi doğru türle analiz et.
            explicit_header = self._detect_explicit_header_type(full_text, clauses)
            if explicit_header and explicit_header != resolved_type:
                combined_lower = _tr_lower(
                    f"{full_text or ''}\n"
                    + " ".join(f"{c['title']} {c['content']}" for c in clauses)
                )
                header_body_hits = sum(
                    1
                    for k in self.TYPE_BODY_KEYWORDS.get(explicit_header, ())
                    if k in combined_lower
                )
                if header_body_hits >= 2:
                    resolved_type = explicit_header

        type_meta = self.CONTRACT_TYPE_META[resolved_type]

        clause_results: list[dict[str, Any]] = []
        raw_score = 0

        for clause in clauses:
            title = clause["title"]
            content = clause["content"]
            findings = self._evaluate_single_clause(title, content, resolved_type)
            clause_results.append(
                {
                    "clause_id": clause["clause_id"],
                    "title": title,
                    "content": content,
                    "risk_level": "GREEN",
                    "findings": findings,
                    "revised_content": content,
                }
            )

        # Maddeler arası çapraz mantıksal çelişki denetimi
        contradictions = self._check_cross_clause_contradictions(clauses, resolved_type)
        for conflict in contradictions:
            if conflict["level"] == "RED":
                raw_score += self.SCORE_WEIGHTS["CONTRADICTION_RED"]
            else:
                raw_score += self.SCORE_WEIGHTS["CONTRADICTION_YELLOW"]

            # Çelişkiye dahil olan maddelerin bulgularına da referans olarak ekle
            for cl in clause_results:
                if cl["clause_id"] in conflict["clause_ids"]:
                    cl["findings"].append(
                        {
                            "rule_id": conflict["rule_id"],
                            "title": f"Mantıksal Çelişki: {conflict['title']}",
                            "level": conflict["level"],
                            "law_reference": conflict["law_reference"],
                            "detected_value": " ↔ ".join(conflict["clause_titles"]),
                            "legal_limit": "Sözleşme maddeleri birbiriyle tutarlı olmalıdır",
                            "explanation": conflict["explanation"],
                            "suggestion": conflict["suggestion"],
                            "is_contradiction": True,
                        }
                    )

        # Madde bazlı nihai risk seviyesi, skor ve revize metin hesaplama
        red_count = 0
        yellow_count = 0
        green_count = 0

        for cl in clause_results:
            findings = cl["findings"]
            if any(f["level"] == "RED" for f in findings):
                cl["risk_level"] = "RED"
                red_count += 1
            elif any(f["level"] == "YELLOW" for f in findings):
                cl["risk_level"] = "YELLOW"
                yellow_count += 1
            else:
                cl["risk_level"] = "GREEN"
                green_count += 1

            for finding in findings:
                if finding.get("is_contradiction"):
                    continue  # Çelişki skoru yukarıda bir kez eklendi
                if finding["level"] == "RED":
                    raw_score += self.SCORE_WEIGHTS["RED_FINDING"]
                elif finding["level"] == "YELLOW":
                    raw_score += self.SCORE_WEIGHTS["YELLOW_FINDING"]

            if findings:
                cl["revised_content"] = self._build_revised_clause_text(
                    cl["content"], findings, resolved_type
                )

        missing_clauses = self._check_missing_clauses(
            clauses, resolved_type, full_text=full_text
        )
        for missing in missing_clauses:
            if missing["level"] == "RED":
                raw_score += self.SCORE_WEIGHTS["MISSING_RED"]
            else:
                raw_score += self.SCORE_WEIGHTS["MISSING_YELLOW"]

        overall_score = min(raw_score, 100)
        if overall_score >= 60:
            overall_level = "RED"
        elif overall_score >= 25:
            overall_level = "YELLOW"
        else:
            overall_level = "GREEN"

        return {
            "contract_type": type_meta["code"],
            "contract_type_label": type_meta["label"],
            "applicable_legislation": type_meta["legislation"],
            "overall_risk_score": overall_score,
            "overall_risk_level": overall_level,
            "summary": {
                "total_clauses": len(clauses),
                "red_count": red_count,
                "yellow_count": yellow_count,
                "green_count": green_count,
                "missing_count": len(missing_clauses),
                "contradiction_count": len(contradictions),
            },
            "clause_analyses": clause_results,
            "contradictions": contradictions,
            "missing_clauses": missing_clauses,
        }

    # ------------------------------------------------------------------ #
    # TEKİL MADDE DENETİMİ (TÜRE GÖRE YÖNLENDİRME)                        #
    # ------------------------------------------------------------------ #

    def _evaluate_single_clause(
        self, title: str, content: str, contract_type: str
    ) -> list[dict[str, Any]]:
        full_lower = f"{_tr_lower(title)}\n{_tr_lower(content)}"
        findings: list[dict[str, Any]] = []

        if contract_type == "is":
            findings.extend(self._check_probation_period(full_lower))
            findings.extend(self._check_weekly_working_hours(full_lower))
            findings.extend(self._check_daily_and_night_working_hours(full_lower))
            findings.extend(self._check_overtime_rules(full_lower))
            findings.extend(self._check_non_compete_rules(full_lower))
            findings.extend(self._check_penalty_clause(full_lower))
            findings.extend(self._check_annual_leave_rules(full_lower))
            findings.extend(self._check_wage_payment_rules(full_lower))
            findings.extend(self._check_unilateral_termination(full_lower))
            findings.extend(self._check_outdated_legislation_references(full_lower))
            findings.extend(self._check_kvkk_rules(full_lower))
        elif contract_type == "kira":
            findings.extend(self._check_rent_increase_rules(full_lower))
            findings.extend(self._check_deposit_rules(full_lower))
            findings.extend(self._check_eviction_rules(full_lower))
            findings.extend(self._check_rent_acceleration_penalty(full_lower))
        elif contract_type == "nda":
            findings.extend(self._check_nda_duration_rules(full_lower))
            findings.extend(self._check_nda_penalty_rules(full_lower))
            findings.extend(self._check_nda_broad_liability(full_lower))
        elif contract_type == "satis":
            findings.extend(self._check_sales_rules(full_lower))
            findings.extend(self._check_outdated_legislation_references(full_lower))

        return findings

    # ==================== SATIŞ SÖZLEŞMESİ KURALLARI (TBK) ==================== #

    def _check_sales_rules(self, text: str) -> list[dict[str, Any]]:
        findings: list[dict[str, Any]] = []

        # 1. Ayıptan sorumsuzluk / ağır kusur sorumsuzluk kaydı (TBK m. 221 & m. 115)
        if re.search(
            r"(?:ayıptan\s+sorumlu\s+değildir|hiçbir\s+ayıptan\s+sorumlu|ayıp\s+nedeniyle\s+sorumluluk\s+kabul\s+etmez|"
            r"olduğu\s+gibi\s+kabul\s+ed(?:er|ilmiş)|iade\s+ve\s+değişim\s+kesinlikle\s+yapılmaz)",
            text,
        ):
            findings.append(
                {
                    "rule_id": "SALES_DEFECT_WAIVER_INVALID",
                    "title": "Ayıptan Sorumsuzluk Kaydı Riski",
                    "level": "RED",
                    "law_reference": "6098 sayılı TBK m. 221 ve m. 115",
                    "detected_value": "Satıcının ayıptan sorumsuzluğu / iade yasağı",
                    "legal_limit": "Ağır kusurda ayıptan sorumsuzluk anlaşması kesin hükümsüzdür",
                    "explanation": (
                        "Satıcı satılanı ayıplı olarak devretmekte ağır kusurlu ise ayıptan sorumluluğu "
                        "kaldıran veya sınırlayan her türlü anlaşma TBK m. 221 uyarınca kesin hükümsüzdür."
                    ),
                    "suggestion": (
                        "Sorumsuzluk kaydını ağır kusur/hile hariç tutulacak ve TBK m. 219-227 kapsamındaki "
                        "yasal ayıp haklarını koruyacak şekilde revize edin."
                    ),
                }
            )

        # 2. Teslim öncesi hasarın alıcıya yüklenmesi (TBK m. 208)
        if re.search(
            r"teslimden\s+önce.*hasar.*alıcıya\s+aittir|hasar\s+sözleşme\s+imza\s+anında\s+alıcıya\s+geçer",
            text,
        ):
            findings.append(
                {
                    "rule_id": "SALES_PRE_DELIVERY_RISK_SHIFT",
                    "title": "Teslim Öncesi Hasarın Alıcıya Yüklenmesi",
                    "level": "RED",
                    "law_reference": "6098 sayılı TBK m. 208",
                    "detected_value": "Hasarın teslimden önce alıcıya geçmesi",
                    "legal_limit": "Taşınır satışında hasar zilyetliğin devriyle geçer",
                    "explanation": (
                        "TBK m. 208 uyarınca taşınır satışlarında yarar ve hasar kural olarak zilyetliğin devri, "
                        "taşınmaz satışlarında ise tescil anında alıcıya geçer."
                    ),
                    "suggestion": "Yarar ve hasarın teslim/devir anında Alıcıya geçeceğini düzenleyin.",
                }
            )

        # 3. Tek taraflı cayma / tüm bedelin irat kaydedilmesi (TBK m. 177-179, m. 182/3)
        if re.search(
            r"(?:cayma\s+halinde\s+(?:tüm\s+)?bedel\s+iade\s+edilmez|ödenen\s+tutar(?:lar)?\s+hiçbir\s+şekilde\s+iade\s+edilmez|"
            r"satıcı\s+dilediği\s+zaman\s+tek\s+taraflı\s+feshedebilir)",
            text,
        ):
            findings.append(
                {
                    "rule_id": "SALES_UNFAIR_FORFEITURE_OR_TERMINATION",
                    "title": "Tek Taraflı Fesih / Bedelin İrat Kaydedilmesi Riski",
                    "level": "YELLOW",
                    "law_reference": "6098 sayılı TBK m. 177-179 ve m. 182/3",
                    "detected_value": "Tek taraflı fesih veya ödenen bedelin tamamının yakılması",
                    "legal_limit": "Karşılıklı ve orantılı cayma/cezai şart esası",
                    "explanation": (
                        "Ödenen bedelin tamamının iadesiz alıkonulması veya yalnızca satıcıya tanınan "
                        "tek taraflı fesih yetkisi fahiş cezai şart (TBK m. 182/3) ve haksız şart riski doğurur."
                    ),
                    "suggestion": "Cayma ve cezai şart hükümlerini her iki taraf için karşılıklı ve orantılı düzenleyin.",
                }
            )

        return findings

    # ==================== İŞ SÖZLEŞMESİ KURALLARI ==================== #

    def _check_probation_period(self, text: str) -> list[dict[str, Any]]:
        if "deneme" not in text:
            return []

        findings: list[dict[str, Any]] = []
        has_tis = "toplu iş sözleşmesi" in text

        month_match = re.search(r"(\d+)\s*(?:\([^)]+\)\s*)?ay", text)
        months: int | None = int(month_match.group(1)) if month_match else None
        if months is None:
            for word, num in self.TURKISH_NUMBER_WORDS.items():
                if re.search(rf"\b{word}\s+ay\b", text):
                    months = num
                    break

        if months is not None:
            max_months = 4 if has_tis else 2
            if months > max_months:
                findings.append(
                    {
                        "rule_id": "PROBATION_MAX_DURATION",
                        "title": "Yasal Sınırı Aşan Deneme Süresi",
                        "level": "RED",
                        "law_reference": "4857 sayılı İş Kanunu m. 15",
                        "detected_value": f"{months} ay",
                        "legal_limit": "En fazla 2 ay (Toplu iş sözleşmesiyle en fazla 4 ay)",
                        "explanation": (
                            f"Bireysel iş sözleşmelerinde deneme süresi en fazla 2 ay olabilir. "
                            f"Sözleşmede belirtilen {months} aylık deneme süresinin yasal sınırı aşan kısmı geçersizdir."
                        ),
                        "suggestion": "Deneme süresini en fazla 2 ay olacak şekilde revize edin.",
                    }
                )
            return findings

        day_match = re.search(r"(\d+)\s*(?:\([^)]+\)\s*)?gün", text)
        if day_match and int(day_match.group(1)) > 60:
            days = int(day_match.group(1))
            findings.append(
                {
                    "rule_id": "PROBATION_MAX_DURATION_DAYS",
                    "title": "Yasal Sınırı Aşan Deneme Süresi",
                    "level": "RED",
                    "law_reference": "4857 sayılı İş Kanunu m. 15",
                    "detected_value": f"{days} gün",
                    "legal_limit": "En fazla 2 ay (~60 gün)",
                    "explanation": f"Belirtilen {days} günlük deneme süresi 2 aylık yasal üst sınırı aşmaktadır.",
                    "suggestion": "Deneme süresini en fazla 2 ay (60 gün) olarak güncelleyin.",
                }
            )
            return findings

        week_match = re.search(r"(\d+)\s*(?:\([^)]+\)\s*)?hafta", text)
        if week_match and int(week_match.group(1)) > 8:
            weeks = int(week_match.group(1))
            findings.append(
                {
                    "rule_id": "PROBATION_MAX_DURATION_WEEKS",
                    "title": "Yasal Sınırı Aşan Deneme Süresi",
                    "level": "RED",
                    "law_reference": "4857 sayılı İş Kanunu m. 15",
                    "detected_value": f"{weeks} hafta",
                    "legal_limit": "En fazla 2 ay (~8 hafta)",
                    "explanation": f"Belirtilen {weeks} haftalık deneme süresi 2 aylık yasal üst sınırı aşmaktadır.",
                    "suggestion": "Deneme süresini en fazla 2 ay olarak güncelleyin.",
                }
            )

        return findings

    def _check_weekly_working_hours(self, text: str) -> list[dict[str, Any]]:
        if not any(k in text for k in ["haftalık", "haftada", "çalışma süre", "mesai"]):
            return []

        patterns = [
            r"haftalık\s+(?:normal\s+|toplam\s+|azami\s+)?(?:çalışma\s+süresi\s*)?(?:en\s+(?:çok|fazla)\s+)?(\d+(?:[.,]\d+)?)\s*(?:\([^)]+\)\s*)?saat",
            r"haftada\s+(?:en\s+(?:çok|fazla)\s+)?(\d+(?:[.,]\d+)?)\s*(?:\([^)]+\)\s*)?saat",
        ]
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                hours = float(match.group(1).replace(",", "."))
                if hours > 45:
                    display_hours = int(hours) if hours.is_integer() else hours
                    return [
                        {
                            "rule_id": "WEEKLY_HOURS_EXCEEDED",
                            "title": "Haftalık Yasal Çalışma Süresi İhlali",
                            "level": "RED",
                            "law_reference": "4857 sayılı İş Kanunu m. 63",
                            "detected_value": f"Haftalık {display_hours} saat",
                            "legal_limit": "En fazla 45 saat/hafta",
                            "explanation": (
                                f"Genel bakımdan haftalık çalışma süresi en çok 45 saattir. "
                                f"Haftalık {display_hours} saat normal çalışma süresi düzenlemesi kanuna aykırıdır; "
                                f"45 saati aşan çalışmalar fazla çalışma sayılır ve %50 zamlı ödenir."
                            ),
                            "suggestion": "Haftalık normal çalışma süresini en çok 45 saat olarak düzenleyin.",
                        }
                    ]
        return []

    def _check_daily_and_night_working_hours(self, text: str) -> list[dict[str, Any]]:
        findings: list[dict[str, Any]] = []
        daily_patterns = [
            r"günlük\s+(?:normal\s+|toplam\s+|azami\s+)?(?:çalışma\s+süresi\s*)?(?:en\s+(?:çok|fazla)\s+)?(\d+(?:[.,]\d+)?)\s*(?:\([^)]+\)\s*)?saat",
            r"günde\s+(?:en\s+(?:çok|fazla)\s+)?(\d+(?:[.,]\d+)?)\s*(?:\([^)]+\)\s*)?saat",
        ]
        for pattern in daily_patterns:
            match = re.search(pattern, text)
            if match:
                hours = float(match.group(1).replace(",", "."))
                if hours > 11:
                    display_hours = int(hours) if hours.is_integer() else hours
                    findings.append(
                        {
                            "rule_id": "DAILY_HOURS_EXCEEDED",
                            "title": "Günlük Azami Çalışma Süresi İhlali",
                            "level": "RED",
                            "law_reference": "4857 sayılı İş Kanunu m. 63",
                            "detected_value": f"Günlük {display_hours} saat",
                            "legal_limit": "En fazla 11 saat/gün",
                            "explanation": f"Günlük çalışma süresi hiçbir koşulda 11 saati aşamaz ({display_hours} saat tespit edildi).",
                            "suggestion": "Günlük çalışma süresini en fazla 11 saat ile sınırlandırın.",
                        }
                    )
                    break

        night_match = re.search(
            r"gece\s+(?:çalışma(?:sı|ları)?\s*)?(?:süresi\s*)?(?:en\s+(?:çok|fazla)\s+)?(\d+(?:[.,]\d+)?)\s*saat",
            text,
        )
        if night_match:
            night_hours = float(night_match.group(1).replace(",", "."))
            if night_hours > 7.5:
                findings.append(
                    {
                        "rule_id": "NIGHT_HOURS_EXCEEDED",
                        "title": "Gece Çalışması Yasal Sınır İhlali",
                        "level": "RED",
                        "law_reference": "4857 sayılı İş Kanunu m. 69",
                        "detected_value": f"Gece {night_hours} saat",
                        "legal_limit": "En fazla 7,5 saat/gece",
                        "explanation": "İşçilerin gece çalışmaları istisnai sektörler dışında 7,5 saati geçemez.",
                        "suggestion": "Gece çalışma süresini en fazla 7,5 saat olacak şekilde düzenleyin.",
                    }
                )
        return findings

    def _check_overtime_rules(self, text: str) -> list[dict[str, Any]]:
        if not any(k in text for k in ["fazla çalışma", "fazla mesai"]):
            return []

        findings: list[dict[str, Any]] = []
        overtime_patterns = [
            r"(?:yıllık|bir\s+yılda|yılda)\s+(?:en\s+(?:çok|fazla)\s+)?(?:toplam\s+)?(\d+)\s*(?:\([^)]+\)\s*)?saat",
            r"fazla\s+(?:çalışma|mesai)[^.\n]{0,50}?(?:yıllık|yılda)[^.\n]{0,25}?(\d+)\s*saat",
        ]
        for pattern in overtime_patterns:
            match = re.search(pattern, text)
            if match:
                yearly_hours = int(match.group(1))
                if yearly_hours > 270:
                    findings.append(
                        {
                            "rule_id": "OVERTIME_ANNUAL_LIMIT_EXCEEDED",
                            "title": "Yıllık Fazla Mesai Yasal Sınır İhlali",
                            "level": "RED",
                            "law_reference": "4857 sayılı İş Kanunu m. 41/8",
                            "detected_value": f"Yıllık {yearly_hours} saat",
                            "legal_limit": "En fazla 270 saat/yıl",
                            "explanation": (
                                f"Fazla çalışma süresinin toplamı bir yılda 270 saatten fazla olamaz. "
                                f"Sözleşmedeki yıllık {yearly_hours} saat sınırı kanuna aykırıdır."
                            ),
                            "suggestion": "Yıllık fazla çalışma üst sınırını en fazla 270 saat olarak düzeltin ve işçinin yazılı onayını şart koşun.",
                        }
                    )
                break

        included_patterns = [
            r"ücrete\s+d[aâ]hil",
            r"ücretine\s+d[aâ]hil",
            r"ayrıca\s+(?:fazla\s+mesai\s+)?ücret(?:i)?\s+ödenmez",
            r"ek\s+ücret\s+ödenmez",
        ]
        if any(re.search(p, text) for p in included_patterns):
            findings.append(
                {
                    "rule_id": "OVERTIME_INCLUDED_IN_WAGE",
                    "title": "Fazla Mesainin Ücrete Dahil Edilmesi Riski",
                    "level": "YELLOW",
                    "law_reference": "4857 sayılı İş Kanunu m. 41 ve Yerleşik Yargıtay İçtihatları",
                    "detected_value": "Fazla çalışma aylık ücrete dahil",
                    "legal_limit": "Yalnızca asgari ücret üstü maaşlarda ve en fazla 270 saat/yıl ile sınırlı geçerlidir",
                    "explanation": (
                        "Fazla mesainin ücrete dahil olduğu hükümler, yalnızca işçinin ücretinin asgari ücretin "
                        "üzerinde olması koşuluyla ve yıllık 270 saatlik yasal sınır dahilinde geçerlidir."
                    ),
                    "suggestion": "Bu hükmün yalnızca yıllık 270 saat ile sınırlı olduğunu açıkça belirtin veya fazla mesaiyi ayrıca ücretlendirin.",
                }
            )
        return findings

    def _check_non_compete_rules(self, text: str) -> list[dict[str, Any]]:
        is_non_compete = "rekabet" in text or (
            "benzer faaliyet" in text
            and any(k in text for k in ["çalışamaz", "görev alamaz", "faaliyet gösteremez"])
        )
        if not is_non_compete:
            return []

        findings: list[dict[str, Any]] = []
        year_match = re.search(r"(\d+)\s*(?:\([^)]+\)\s*)?yıl", text)
        years: int | None = int(year_match.group(1)) if year_match else None
        if years is None:
            for word, num in self.TURKISH_NUMBER_WORDS.items():
                if re.search(rf"\b{word}\s+yıl\b", text):
                    years = num
                    break

        if years is not None and years > 2:
            findings.append(
                {
                    "rule_id": "NON_COMPETE_MAX_DURATION",
                    "title": "Yasal Sınırı Aşan Rekabet Yasağı Süresi",
                    "level": "RED",
                    "law_reference": "6098 sayılı Türk Borçlar Kanunu m. 445",
                    "detected_value": f"{years} yıl",
                    "legal_limit": "En fazla 2 yıl (özel durum ve koşullar dışında)",
                    "explanation": (
                        f"Rekabet yasağı, özel durum ve koşullar dışında 2 yılı aşamaz. "
                        f"Belirlenen {years} yıllık yasak işçinin ekonomik geleceğini hakkaniyete aykırı biçimde kısıtlar."
                    ),
                    "suggestion": "Rekabet yasağı süresini en fazla 2 yıl (tercihen 1 yıl) olacak şekilde daraltın.",
                }
            )
        else:
            month_match = re.search(r"(\d+)\s*(?:\([^)]+\)\s*)?ay", text)
            if month_match and int(month_match.group(1)) > 24:
                months = int(month_match.group(1))
                findings.append(
                    {
                        "rule_id": "NON_COMPETE_MAX_DURATION_MONTHS",
                        "title": "Yasal Sınırı Aşan Rekabet Yasağı Süresi",
                        "level": "RED",
                        "law_reference": "6098 sayılı Türk Borçlar Kanunu m. 445",
                        "detected_value": f"{months} ay",
                        "legal_limit": "En fazla 24 ay (2 yıl)",
                        "explanation": f"{months} aylık rekabet yasağı TBK m. 445'teki 2 yıllık üst sınırı aşmaktadır.",
                        "suggestion": "Rekabet yasağı süresini en fazla 24 ay (2 yıl) ile sınırlandırın.",
                    }
                )

        broad_geo_terms = [
            "türkiye genelinde",
            "tüm türkiye",
            "türkiye cumhuriyeti sınırları",
            "yurt genelinde",
            "ülke genelinde",
            "dünya genelinde",
            "coğrafi sınır olmaksızın",
        ]
        matched_geo = next((term for term in broad_geo_terms if term in text), None)
        if matched_geo:
            findings.append(
                {
                    "rule_id": "NON_COMPETE_OVERBROAD_GEOGRAPHY",
                    "title": "Coğrafi Olarak Aşırı Geniş Rekabet Yasağı",
                    "level": "RED",
                    "law_reference": "6098 sayılı Türk Borçlar Kanunu m. 445",
                    "detected_value": f"'{matched_geo}' kapsamında yasak",
                    "legal_limit": "İşverenin fiilen faaliyet gösterdiği belirli il/bölge ile sınırlı olmalı",
                    "explanation": (
                        "Rekabet yasağı yer bakımından işçinin ekonomik geleceğini hakkaniyete aykırı olarak "
                        "tehlikeye düşürecek biçimde genişletilemez."
                    ),
                    "suggestion": "Coğrafi kapsamı işverenin aktif faaliyet gösterdiği belirli il veya bölgeyle sınırlandırın.",
                }
            )
        return findings

    def _check_penalty_clause(self, text: str) -> list[dict[str, Any]]:
        if not any(k in text for k in ["cezai şart", "ceza koşulu"]):
            return []

        amount_match = re.search(
            r"(\d{1,3}(?:\.\d{3})+|\d+)\s*(tl|türk\s+lirası|usd|eur|dolar|euro)",
            text,
        )
        detected_amount = (
            f"{amount_match.group(1)} {amount_match.group(2).upper()}"
            if amount_match
            else "Cezai şart mevcut"
        )
        is_reciprocal = any(
            k in text for k in ["karşılıklı", "her iki taraf", "işveren de", "taraflardan herhangi biri"]
        )
        if not is_reciprocal:
            return [
                {
                    "rule_id": "UNILATERAL_OR_EXCESSIVE_PENALTY",
                    "title": "Tek Taraflı / Yüksek Cezai Şart Riski",
                    "level": "YELLOW",
                    "law_reference": "6098 sayılı TBK m. 420, m. 446 ve m. 182/3",
                    "detected_value": f"İşçi aleyhine cezai şart ({detected_amount})",
                    "legal_limit": "Cezai şart karşılıklı ve işçinin ücretiyle orantılı olmalıdır",
                    "explanation": (
                        "Hizmet sözleşmelerinde yalnızca işçi aleyhine konulan tek taraflı ceza koşulları geçersizlik riski taşır (TBK m. 420). "
                        "Fahiş tutarlar hakim tarafından indirilebilir (TBK m. 182/3)."
                    ),
                    "suggestion": "Cezai şart tutarını işçinin ücretiyle orantılı makul bir seviyeye çekin ve karşılıklılık ilkesini gözetin.",
                }
            ]
        return []

    def _check_annual_leave_rules(self, text: str) -> list[dict[str, Any]]:
        if not any(k in text for k in ["yıllık izin", "yıllık ücretli izin"]):
            return []
        day_match = re.search(r"(\d+)\s*(?:\([^)]+\)\s*)?(?:iş\s+)?gün", text)
        if day_match and int(day_match.group(1)) < 14:
            days = int(day_match.group(1))
            return [
                {
                    "rule_id": "ANNUAL_LEAVE_BELOW_MINIMUM",
                    "title": "Yasal Alt Sınırın Altında Yıllık İzin",
                    "level": "RED",
                    "law_reference": "4857 sayılı İş Kanunu m. 53",
                    "detected_value": f"{days} gün",
                    "legal_limit": "En az 14 gün (1-5 yıl kıdem için)",
                    "explanation": f"Yıllık ücretli izin süresi hiçbir koşulda 14 günden az olamaz ({days} gün tespit edildi).",
                    "suggestion": "Yıllık ücretli izin süresini en az 14 gün olacak şekilde güncelleyin.",
                }
            ]
        return []

    def _check_wage_payment_rules(self, text: str) -> list[dict[str, Any]]:
        if not any(k in text for k in ["ücret", "maaş"]):
            return []
        findings: list[dict[str, Any]] = []
        if any(k in text for k in ["elden öden", "nakit olarak öden", "nakden elden"]):
            findings.append(
                {
                    "rule_id": "CASH_WAGE_PAYMENT_WARNING",
                    "title": "Ücretin Elden Ödenmesi Riski",
                    "level": "YELLOW",
                    "law_reference": "4857 sayılı İş Kanunu m. 32",
                    "detected_value": "Elden / nakit ödeme",
                    "legal_limit": "5 ve üzeri çalışanlı işyerlerinde banka hesabı zorunludur",
                    "explanation": "Ücretlerin banka kanalıyla ödenmemesi idari para cezası ve ispat sorunları doğurabilir.",
                    "suggestion": "Ücret ödemelerinin işçinin banka hesabına yapılacağını sözleşmeye ekleyin.",
                }
            )
        if any(k in text for k in ["iki ayda bir", "üç ayda bir", "2 ayda bir", "3 ayda bir"]):
            findings.append(
                {
                    "rule_id": "WAGE_PAYMENT_PERIOD_EXCEEDED",
                    "title": "Yasal Ücret Ödeme Dönemi İhlali",
                    "level": "RED",
                    "law_reference": "4857 sayılı İş Kanunu m. 32",
                    "detected_value": "Aydan uzun ödeme dönemi",
                    "legal_limit": "En geç ayda bir ödeme",
                    "explanation": "İşçi ücreti en geç ayda bir ödenmek zorundadır.",
                    "suggestion": "Ücret ödeme dönemini en geç ayda bir olacak şekilde düzeltin.",
                }
            )
        return findings

    def _check_unilateral_termination(self, text: str) -> list[dict[str, Any]]:
        if "deneme" in text:
            return []
        arbitrary_terms = ["dilediği zaman", "gerekçe göstermeksizin", "sebep göstermeksizin", "hiçbir gerekçe"]
        no_notice_terms = ["tazminatsız", "bildirimsiz", "ihbarsız"]
        if (
            any(k in text for k in arbitrary_terms)
            and any(k in text for k in no_notice_terms)
            and any(k in text for k in ["fesih", "feshed"])
        ):
            return [
                {
                    "rule_id": "ARBITRARY_UNILATERAL_TERMINATION",
                    "title": "Gerekçesiz ve Tazminatsız Fesih Hükmü",
                    "level": "RED",
                    "law_reference": "4857 sayılı İş Kanunu m. 17, m. 18 ve m. 25",
                    "detected_value": "Gerekçesiz/tazminatsız fesih yetkisi",
                    "legal_limit": "Haklı neden yoksa ihbar süreleri ve kıdem tazminatı hakları saklıdır",
                    "explanation": "Deneme süresi dışında işverenin haklı neden olmaksızın sözleşmeyi bildirimsiz ve tazminatsız feshetmesi kanuna aykırıdır.",
                    "suggestion": "Fesih koşullarını 4857 sayılı İş Kanunu m. 17 ve m. 25 hükümlerine uygun hale getirin.",
                }
            ]
        return []

    def _check_outdated_legislation_references(self, text: str) -> list[dict[str, Any]]:
        """Yürürlükten kalkmış (mülga) kanun atıflarını tespit eder (örn. 5521 -> 7036, 818 -> 6098)."""
        findings: list[dict[str, Any]] = []
        if "5521" in text and ("mahkeme" in text or "sayılı" in text):
            findings.append(
                {
                    "rule_id": "OUTDATED_LAW_5521",
                    "title": "Yürürlükten Kalkmış Kanun Atfı (5521 Sayılı Kanun)",
                    "level": "YELLOW",
                    "law_reference": "7036 sayılı İş Mahkemeleri Kanunu (Mülga: 5521 sayılı Kanun)",
                    "detected_value": "5521 sayılı İş Mahkemeleri Kanunu",
                    "legal_limit": "Güncel mevzuat: 7036 sayılı İş Mahkemeleri Kanunu (Zorunlu Arabuluculuk dahil)",
                    "explanation": (
                        "5521 sayılı İş Mahkemeleri Kanunu 25.10.2017 tarihinde yürürlükten kaldırılmıştır. "
                        "Güncel uyuşmazlık ve zorunlu arabuluculuk esasları 7036 sayılı İş Mahkemeleri Kanunu'na tabidir."
                    ),
                    "suggestion": "Sözleşmedeki '5521 sayılı İş Mahkemeleri Kanunu' atfını '7036 sayılı İş Mahkemeleri Kanunu' olarak güncelleyin.",
                }
            )
        if "818 sayılı" in text and "borçlar" in text:
            findings.append(
                {
                    "rule_id": "OUTDATED_LAW_818",
                    "title": "Yürürlükten Kalkmış Kanun Atfı (818 Sayılı Kanun)",
                    "level": "YELLOW",
                    "law_reference": "6098 sayılı Türk Borçlar Kanunu (Mülga: 818 sayılı Kanun)",
                    "detected_value": "818 sayılı Borçlar Kanunu",
                    "legal_limit": "Güncel mevzuat: 6098 sayılı Türk Borçlar Kanunu",
                    "explanation": "818 sayılı Borçlar Kanunu yürürlükten kalkmıştır; güncel atıf 6098 sayılı Türk Borçlar Kanunu olmalıdır.",
                    "suggestion": "'818 sayılı Borçlar Kanunu' ifadesini '6098 sayılı Türk Borçlar Kanunu' olarak güncelleyin.",
                }
            )
        return findings

    def _check_kvkk_rules(self, text: str) -> list[dict[str, Any]]:
        """6698 sayılı KVKK m. 5, m. 6 ve m. 9: Açık rızasız özel nitelikli veri / sınırsız aktarım denetimi."""
        if not any(k in text for k in ["kişisel veri", "kvkk", "6698", "biyometrik", "parmak izi", "sağlık verisi"]):
            return []

        findings: list[dict[str, Any]] = []
        if any(
            k in text
            for k in [
                "sınırsız paylaş",
                "izin almaksızın yurt dışına",
                "yurt dışına sınırsız aktar",
                "açık rıza aranmaksızın",
                "her türlü üçüncü kişiyle paylaş",
            ]
        ):
            findings.append(
                {
                    "rule_id": "KVKK_UNRESTRICTED_DATA_TRANSFER",
                    "title": "KVKK'ya Aykırı Sınırsız Veri Paylaşımı / Aktarımı",
                    "level": "RED",
                    "law_reference": "6698 sayılı KVKK m. 4, m. 8 ve m. 9",
                    "detected_value": "Açık rızasız / sınırsız kişisel veri aktarımı",
                    "legal_limit": "Veri işleme ve aktarım amaçla sınırlı, ölçülü ve hukuki sebebe dayalı olmalıdır",
                    "explanation": (
                        "6698 sayılı KVKK uyarınca kişisel veriler ölçülülük ilkesine aykırı biçimde sınırsız olarak "
                        "üçüncü kişilere veya yurt dışına aktarılamaz."
                    ),
                    "suggestion": "Veri aktarımını yalnızca yasal zorunluluklar ve açık rıza/standart sözleşme şartlarıyla sınırlandırın.",
                }
            )

        if any(k in text for k in ["biyometrik", "parmak izi", "yüz tanıma", "sağlık verisi"]) and "açık rıza" not in text:
            findings.append(
                {
                    "rule_id": "KVKK_SENSITIVE_DATA_NO_CONSENT",
                    "title": "Özel Nitelikli Kişisel Veride Açık Rıza / Ölçülülük Riski",
                    "level": "RED",
                    "law_reference": "6698 sayılı KVKK m. 6",
                    "detected_value": "Açık rıza şartı belirtilmeyen biyometrik/sağlık verisi",
                    "legal_limit": "Özel nitelikli kişisel veriler kural olarak açık rıza ve ölçülülük şartına tabidir",
                    "explanation": (
                        "Parmak izi, yüz tanıma gibi biyometrik veriler ile sağlık verileri KVKK m. 6 kapsamında "
                        "özel nitelikli kişisel veridir ve Kurul kararlarına göre mesai takibinde ölçülülük riski taşır."
                    ),
                    "suggestion": "Özel nitelikli verilerin yalnızca KVKK m. 6'daki istisnalar veya ayrı açık rıza metni ile işleneceğini belirtin.",
                }
            )

        return findings

    # ==================== KİRA SÖZLEŞMESİ KURALLARI ==================== #

    def _check_rent_increase_rules(self, text: str) -> list[dict[str, Any]]:
        """6098 TBK m. 344: Kira artışı bir önceki yıl TÜFE 12 aylık ortalamasını geçemez."""
        if not any(k in text for k in ["artış", "artırıl", "zam", "tüfe"]):
            return []

        findings: list[dict[str, Any]] = []
        pct_match = re.search(r"%\s*(\d+(?:[.,]\d+)?)|(\d+(?:[.,]\d+)?)\s*%", text)
        ignores_tufe = any(
            k in text
            for k in [
                "tüfe oranına bakılmaksızın",
                "tüfe'ye bakılmaksızın",
                "sabit %",
                "en az %",
                "tüfe +",
                "tüfe+",
            ]
        )

        if pct_match or ignores_tufe:
            pct_val = (pct_match.group(1) or pct_match.group(2)) if pct_match else None
            detected = f"Sabit %{pct_val} artış" if pct_val else "TÜFE sınırını aşan artış hükmü"
            findings.append(
                {
                    "rule_id": "RENT_INCREASE_OVER_TUFE",
                    "title": "Yasal Kira Artış Sınırı (TÜFE) İhlali",
                    "level": "RED",
                    "law_reference": "6098 sayılı Türk Borçlar Kanunu m. 344",
                    "detected_value": detected,
                    "legal_limit": "En fazla TÜFE 12 aylık ortalama değişim oranı",
                    "explanation": (
                        "Konut ve çatılı işyeri kiralarında yenilenen kira dönemlerindeki artış oranı, bir önceki kira yılında "
                        "TÜFE'deki on iki aylık ortalamalara göre değişim oranını geçemez. Sabit yüksek oranların yasal sınırı aşan kısmı geçersizdir."
                    ),
                    "suggestion": "Kira artış maddesini 'bir önceki kira yılında TÜFE 12 aylık ortalamasını aşmamak kaydıyla' şeklinde düzenleyin.",
                }
            )

        if any(k in text for k in ["dolar", "usd", "euro", "eur", "döviz"]) and any(
            k in text for k in ["artış", "kira", "artırıl"]
        ):
            findings.append(
                {
                    "rule_id": "RENT_FOREIGN_CURRENCY_RESTRICTION",
                    "title": "Döviz Bazlı Kira Artışı / Bedel Riski",
                    "level": "RED",
                    "law_reference": "6098 TBK m. 344/4 ve 32 Sayılı Karar",
                    "detected_value": "Döviz bazlı kira/artış düzenlemesi",
                    "legal_limit": "Türkiye'de yerleşik kişiler arası kiralar kural olarak TL olmalıdır",
                    "explanation": "Yabancı para cinsinden kira bedeli ve yıllık artış kararlaştırılması emredici mevzuatla sınırlandırılmıştır.",
                    "suggestion": "Kira bedelini ve artışını Türk Lirası ve TÜFE esaslı olarak düzenleyin.",
                }
            )
        return findings

    def _check_deposit_rules(self, text: str) -> list[dict[str, Any]]:
        """6098 TBK m. 342: Güvence bedeli 3 aylık kira bedelini aşamaz ve vadeli banka hesabına yatırılır."""
        if not any(k in text for k in ["depozito", "güvence"]):
            return []

        findings: list[dict[str, Any]] = []
        month_match = re.search(r"(\d+)\s*(?:\([^)]+\)\s*)?ay(?:lık)?\s*(?:kira)?", text)
        months: int | None = int(month_match.group(1)) if month_match else None
        if months is None:
            for word, num in self.TURKISH_NUMBER_WORDS.items():
                if re.search(rf"\b{word}\s+ay(?:lık)?\b", text):
                    months = num
                    break

        if months is not None and months > 3:
            findings.append(
                {
                    "rule_id": "DEPOSIT_MAX_3_MONTHS",
                    "title": "Yasal Üst Sınırı Aşan Depozito (Güvence Bedeli)",
                    "level": "RED",
                    "law_reference": "6098 sayılı Türk Borçlar Kanunu m. 342",
                    "detected_value": f"{months} aylık kira bedeli",
                    "legal_limit": "En fazla 3 aylık kira bedeli",
                    "explanation": (
                        f"Konut ve çatılı işyeri kiralarında kiracının güvence verme borcu 3 aylık kira bedelini aşamaz. "
                        f"Sözleşmedeki {months} aylık depozito hükmünün 3 ayı aşan kısmı geçersizdir."
                    ),
                    "suggestion": "Depozito tutarını en fazla 3 aylık kira bedeli olacak şekilde indirin.",
                }
            )

        if any(k in text for k in ["elden", "nakit olarak teslim", "nakden teslim"]):
            findings.append(
                {
                    "rule_id": "DEPOSIT_CASH_NOT_BANK",
                    "title": "Depozitonun Vadeli Banka Hesabına Yatırılmaması",
                    "level": "YELLOW",
                    "law_reference": "6098 sayılı Türk Borçlar Kanunu m. 342/2",
                    "detected_value": "Elden / nakit depozito teslimi",
                    "legal_limit": "Kiraya verenin onayı olmadan çekilmemek üzere vadeli tasarruf hesabı",
                    "explanation": "TBK m. 342 uyarınca para olarak kararlaştırılan güvence bedeli elden tutulmamalı, vadeli tasarruf hesabına yatırılmalıdır.",
                    "suggestion": "Depozitonun kiracı adına açılacak vadeli banka hesabına yatırılacağını sözleşmeye ekleyin.",
                }
            )
        return findings

    def _check_eviction_rules(self, text: str) -> list[dict[str, Any]]:
        """6098 TBK m. 347 & m. 352: Kiraya veren haklı neden/yasal sebep olmadan keyfi tahliye isteyemez."""
        if "tahliye" not in text:
            return []

        arbitrary_terms = [
            "dilediği zaman",
            "hiçbir gerekçe göstermeksizin",
            "gerekçe göstermeksizin",
            "sebep göstermeksizin",
            "15 gün içinde tahliye",
            "15 gün önceden bildirim",
        ]
        if any(k in text for k in arbitrary_terms):
            return [
                {
                    "rule_id": "ARBITRARY_EVICTION_CLAUSE",
                    "title": "Kanuna Aykırı Keyfi Tahliye Şartı",
                    "level": "RED",
                    "law_reference": "6098 sayılı TBK m. 347, m. 350 ve m. 352",
                    "detected_value": "Gerekçesiz / tek taraflı tahliye yetkisi",
                    "legal_limit": "Yalnızca kanunda sınırlı sayılan tahliye sebepleri (ihtiyaç, geçerli tahliye taahhüdü, 10 uzama yılı vb.)",
                    "explanation": (
                        "Konut ve çatılı işyeri kiralarında kiraya veren, kanunda sınırlı sayılan tahliye nedenleri "
                        "bulunmaksızın tek taraflı bildirimle kiracıyı tahliye edemez."
                    ),
                    "suggestion": "Keyfi tahliye ifadesini kaldırarak tahliye koşullarının 6098 sayılı TBK m. 347-352 hükümlerine tabi olduğunu belirtin.",
                }
            ]
        return []

    def _check_rent_acceleration_penalty(self, text: str) -> list[dict[str, Any]]:
        """6098 TBK m. 346: Kiracı aleyhine muacceliyet şartı ve kira dışı ceza koşulu geçersizdir."""
        if any(
            k in text
            for k in ["muaccel hale gelir", "muaccel olur", "tüm kira bedelleri muaccel", "cezai şart"]
        ):
            return [
                {
                    "rule_id": "RENT_ACCELERATION_INVALID",
                    "title": "Geçersiz Muacceliyet / Ceza Koşulu",
                    "level": "RED",
                    "law_reference": "6098 sayılı Türk Borçlar Kanunu m. 346",
                    "detected_value": "Kira gecikmesinde muacceliyet / cezai şart",
                    "legal_limit": "Kiracı aleyhine muacceliyet ve ceza koşulu anlaşmaları kesin geçersizdir",
                    "explanation": (
                        "TBK m. 346 uyarınca kira bedelinin zamanında ödenmemesi hâlinde ceza koşulu ödeneceğine "
                        "veya sonraki kira bedellerinin muaccel olacağına ilişkin anlaşmalar geçersizdir."
                    ),
                    "suggestion": "Muacceliyet ve ceza koşulu cümlesini sözleşmeden çıkarın; yalnızca yasal gecikme faizi ve TBK m. 315 ihtar prosedürüne atıf yapın.",
                }
            ]
        return []

    # ==================== GİZLİLİK (NDA) KURALLARI ==================== #

    def _check_nda_duration_rules(self, text: str) -> list[dict[str, Any]]:
        """Süresiz / ömür boyu gizlilik yükümlülüğü ölçülülük ve belirlilik riski taşır."""
        infinite_terms = ["süresiz", "ömür boyu", "sonsuza kadar", "süre sınırı olmaksızın", "ilelebet"]
        matched = next((t for t in infinite_terms if t in text), None)
        if matched:
            return [
                {
                    "rule_id": "NDA_INDEFINITE_DURATION",
                    "title": "Süresiz / Ömür Boyu Gizlilik Yükümlülüğü Riski",
                    "level": "RED",
                    "law_reference": "6098 sayılı TBK m. 27 ve Ölçülülük İlkesi",
                    "detected_value": f"'{matched}' gizlilik yükümlülüğü",
                    "legal_limit": "Ticari sır niteliğindeki bilgiler hariç makul ve belirli süre (genellikle 3-5 yıl)",
                    "explanation": (
                        "Tüm bilgiler için süresiz veya ömür boyu gizlilik yükümlülüğü öngörülmesi, "
                        "uygulanabilirlik ve ölçülülük açısından yargı denetiminde geçersizlik/sınırlandırma riski taşır."
                    ),
                    "suggestion": "Gizlilik süresini ticari sırlar hariç sözleşmenin sona ermesinden itibaren 3 veya 5 yıl olarak sınırlandırın.",
                }
            ]
        return []

    def _check_nda_penalty_rules(self, text: str) -> list[dict[str, Any]]:
        """Tek taraflı ve zarar ispatı olmaksızın ağır cezai şart riski."""
        if not any(k in text for k in ["cezai şart", "ceza koşulu"]):
            return []

        amount_match = re.search(
            r"(\d{1,3}(?:\.\d{3})+|\d+)\s*(tl|türk\s+lirası|usd|eur|dolar|euro)",
            text,
        )
        detected_amount = (
            f"{amount_match.group(1)} {amount_match.group(2).upper()}"
            if amount_match
            else "Belirtilmiş cezai şart"
        )
        is_unilateral = any(k in text for k in ["yalnızca alan taraf", "sadece alan taraf", "tek taraflı"]) or not any(
            k in text for k in ["karşılıklı", "her iki taraf", "ihlal eden taraf"]
        )

        if is_unilateral:
            return [
                {
                    "rule_id": "NDA_UNILATERAL_HEAVY_PENALTY",
                    "title": "Tek Taraflı ve Ağır Cezai Şart Riski",
                    "level": "RED",
                    "law_reference": "6098 sayılı TBK m. 182/3 ve Hakkaniyet Dengesi",
                    "detected_value": f"Tek taraflı cezai şart ({detected_amount})",
                    "legal_limit": "Karşılıklı, somut ihlalle ve sözleşme değeriyle orantılı ceza koşulu",
                    "explanation": (
                        "Zarar ispatı aranmaksızın yalnızca tek taraf aleyhine yüksek tutarlı cezai şart öngörülmesi "
                        "sözleşme dengesini bozar; aşırı (fahiş) ceza koşulu TBK m. 182/3 uyarınca hakim tarafından indirilebilir."
                    ),
                    "suggestion": "Cezai şartı makul ve orantılı bir üst sınırla (ör. ispatlanan doğrudan zarar veya dengeli tutar) karşılıklı hale getirin.",
                }
            ]
        return []

    def _check_nda_broad_liability(self, text: str) -> list[dict[str, Any]]:
        if "hiçbir koşulda" in text and any(k in text for k in ["paylaşamaz", "açıklayamaz"]):
            return [
                {
                    "rule_id": "NDA_NO_LEGAL_DISCLOSURE_EXCEPTION",
                    "title": "Yasal İfşa İstisnasının Dışlanması Riski",
                    "level": "YELLOW",
                    "law_reference": "6098 sayılı TBK m. 27 (Emredici Hukuk Kuralları)",
                    "detected_value": "'Hiçbir koşulda paylaşamaz' mutlak yasağı",
                    "legal_limit": "Mahkeme kararı veya kanuni zorunluluk halleri istisna tutulmalıdır",
                    "explanation": "Mutlak paylaşım yasağı, mahkeme kararı veya resmi kurum taleplerinde tarafı hukuki ikilemde bırakır.",
                    "suggestion": "'Kanuni zorunluluk ve kesinleşmiş mahkeme/resmi makam talepleri saklı kalmak kaydıyla' ifadesini ekleyin.",
                }
            ]
        return []

    # ------------------------------------------------------------------ #
    # MADDELER ARASI ÇAPRAZ MANTIKSAL ÇELİŞKİ DENETİMİ                   #
    # ------------------------------------------------------------------ #

    def _check_cross_clause_contradictions(
        self, clauses: list[dict[str, Any]], contract_type: str
    ) -> list[dict[str, Any]]:
        """Farklı sözleşme maddeleri arasındaki mantıksal tutarsızlıkları tespit eder."""
        contradictions: list[dict[str, Any]] = []
        lowered = [
            {
                "id": c["clause_id"],
                "title": c["title"],
                "text": _tr_lower(f"{c['title']} {c['content']}"),
                "raw": c["content"],
            }
            for c in clauses
        ]

        # 1. Belirsiz süreli vs. belirli süre / kendiliğinden sona erme çelişkisi
        indef_clauses = [c for c in lowered if "belirsiz süreli" in c["text"]]
        fixed_end_clauses = [
            c
            for c in lowered
            if any(
                k in c["text"]
                for k in [
                    "kendiliğinden sona erer",
                    "yıl sonunda sona erer",
                    "yıl sonunda kendiliğinden",
                    "belirli süreli",
                ]
            )
        ]
        if indef_clauses and fixed_end_clauses:
            c1 = indef_clauses[0]
            c2 = next((c for c in fixed_end_clauses if c["id"] != c1["id"]), fixed_end_clauses[0])
            contradictions.append(
                {
                    "rule_id": "CONFLICT_CONTRACT_TERM",
                    "title": "Sözleşme Süresi Türü Çelişkisi (Belirsiz vs. Belirli Süre)",
                    "level": "RED",
                    "law_reference": "4857 sayılı İş Kanunu m. 11 / TBK m. 19",
                    "clause_ids": sorted({c1["id"], c2["id"]}),
                    "clause_titles": list(dict.fromkeys([c1["title"], c2["title"]])),
                    "explanation": (
                        f"'{c1['title']}' maddesinde sözleşmenin belirsiz süreli olduğu belirtilirken, "
                        f"'{c2['title']}' maddesinde belirli süre sonunda kendiliğinden sona ereceği ifade edilmektedir."
                    ),
                    "suggestion": "Sözleşmenin belirsiz süreli mi yoksa objektif nedene dayalı belirli süreli mi olduğunu tüm maddelerde tek biçimli hale getirin.",
                }
            )

        # 2. Fazla mesai ücrete dahil vs. %50 zamlı / ayrı ödenir çelişkisi
        overtime_incl = [
            c
            for c in lowered
            if any(k in c["text"] for k in ["fazla çalışma", "fazla mesai", "bu çalışmalar"])
            and re.search(r"ücret(?:e|ine)\s+d[aâ]hil", c["text"])
        ]
        overtime_extra = [
            c
            for c in lowered
            if any(k in c["text"] for k in ["fazla çalışma", "fazla mesai"])
            and any(k in c["text"] for k in ["%50 zamlı", "yüzde elli zamlı", "ayrıca ödenir", "saatlik ücret"])
        ]
        if overtime_incl and overtime_extra:
            c1 = overtime_incl[0]
            c2 = next((c for c in overtime_extra if c["id"] != c1["id"]), overtime_extra[0])
            contradictions.append(
                {
                    "rule_id": "CONFLICT_OVERTIME_PAYMENT",
                    "title": "Fazla Mesai Ücretlendirme Çelişkisi",
                    "level": "RED",
                    "law_reference": "4857 sayılı İş Kanunu m. 41",
                    "clause_ids": sorted({c1["id"], c2["id"]}),
                    "clause_titles": list(dict.fromkeys([c1["title"], c2["title"]])),
                    "explanation": (
                        f"'{c1['title']}' maddesi fazla mesainin ücrete dahil olduğunu söylerken, "
                        f"'{c2['title']}' maddesi fazla mesainin ayrıca/zamlı ödeneceğini düzenlemektedir."
                    ),
                    "suggestion": "Fazla mesai ödeme yöntemini tek bir net kurala bağlayarak çelişen ifadeyi kaldırın.",
                }
            )

        # 3. Yetkili mahkeme şehir çelişkisi (örn. Ankara Mahkemeleri vs. İstanbul Mahkemeleri)
        court_mentions: list[tuple[str, dict[str, Any]]] = []
        for c in lowered:
            if any(k in c["text"] for k in ["mahkeme", "icra daire", "yetkilidir"]):
                for city_key, city_label in self.MAJOR_TR_CITIES.items():
                    if re.search(rf"\b{city_key}\b[^.\n]{{0,30}}(?:mahkeme|icra|yetkili)", c["text"]) or re.search(
                        rf"(?:yetkili\s+mahkeme)[^.\n]{{0,30}}\b{city_key}\b", c["text"]
                    ):
                        court_mentions.append((city_label, c))
                        break

        unique_cities = list(dict.fromkeys(city for city, _ in court_mentions))
        if len(unique_cities) >= 2:
            c1_city, c1 = court_mentions[0]
            c2_city, c2 = next((m for m in court_mentions[1:] if m[0] != c1_city), court_mentions[1])
            contradictions.append(
                {
                    "rule_id": "CONFLICT_JURISDICTION",
                    "title": f"Yetkili Mahkeme Çelişkisi ({c1_city} vs. {c2_city})",
                    "level": "RED",
                    "law_reference": "6100 sayılı HMK m. 17 (Yetki Sözleşmesinin Belirliliği)",
                    "clause_ids": sorted({c1["id"], c2["id"]}),
                    "clause_titles": list(dict.fromkeys([c1["title"], c2["title"]])),
                    "explanation": (
                        f"'{c1['title']}' maddesinde {c1_city} mahkemeleri yetkili kılınırken, "
                        f"'{c2['title']}' maddesinde {c2_city} mahkemeleri yetkili gösterilmektedir. "
                        f"Çelişen yetki şartları belirlilik ilkesine aykırı olup geçersiz sayılabilir."
                    ),
                    "suggestion": f"Tüm sözleşmede tek bir yetkili yargı çevresi ({c1_city} veya {c2_city}) belirleyerek diğer yetki ifadesini kaldırın.",
                }
            )

        # 4. Süresiz / Ömür Boyu yükümlülük vs. Belirli yıl sonunda kendiliğinden sona erme çelişkisi
        infinite_cl = [
            c for c in lowered if any(k in c["text"] for k in ["süresiz", "ömür boyu", "sonsuza kadar"])
        ]
        finite_end_cl = [
            c
            for c in lowered
            if re.search(r"\b\d+\s*yıl\b", c["text"])
            and any(k in c["text"] for k in ["sonunda kendiliğinden sona erer", "süreyle geçerli", "sona erer"])
        ]
        if infinite_cl and finite_end_cl:
            c1 = infinite_cl[0]
            c2 = next((c for c in finite_end_cl if c["id"] != c1["id"]), None)
            if c2 is not None:
                contradictions.append(
                    {
                        "rule_id": "CONFLICT_DURATION_INFINITY",
                        "title": "Yükümlülük Süresi Çelişkisi (Süresiz vs. Belirli Süreli)",
                        "level": "RED",
                        "law_reference": "6098 sayılı TBK m. 19 (Sözleşmenin Yorumu ve Belirlilik)",
                        "clause_ids": sorted({c1["id"], c2["id"]}),
                        "clause_titles": [c1["title"], c2["title"]],
                        "explanation": (
                            f"'{c1['title']}' maddesinde yükümlülüğün süresiz/ömür boyu devam edeceği belirtilirken, "
                            f"'{c2['title']}' maddesinde belirli bir yıl sonunda kendiliğinden sona ereceği düzenlenmiştir."
                        ),
                        "suggestion": "İki madde arasındaki süre çelişkisini gidererek tek ve net bir geçerlilik süresi (örn. 3 veya 5 yıl) tanımlayın.",
                    }
                )

        # 5. Ödeme yöntemi çelişkisi (Banka hesabı vs. elden/nakit)
        bank_cl = [c for c in lowered if "banka hesabına" in c["text"] and any(k in c["text"] for k in ["ücret", "maaş", "kira"])]
        cash_cl = [c for c in lowered if any(k in c["text"] for k in ["elden öden", "nakit olarak öden"]) and any(k in c["text"] for k in ["ücret", "maaş", "kira"])]
        if bank_cl and cash_cl and bank_cl[0]["id"] != cash_cl[0]["id"]:
            c1, c2 = bank_cl[0], cash_cl[0]
            contradictions.append(
                {
                    "rule_id": "CONFLICT_PAYMENT_METHOD",
                    "title": "Ödeme Yöntemi Çelişkisi (Banka vs. Elden)",
                    "level": "YELLOW",
                    "law_reference": "4857 m. 32 / TBK m. 314",
                    "clause_ids": sorted({c1["id"], c2["id"]}),
                    "clause_titles": [c1["title"], c2["title"]],
                    "explanation": f"'{c1['title']}' maddesinde banka kanalıyla ödeme öngörülürken '{c2['title']}' maddesinde elden/nakit ödeme yazılmıştır.",
                    "suggestion": "Tüm ödemelerin banka kanalıyla yapılacağını tek tip hale getirin.",
                }
            )

        # 6. İş Sözleşmesinde Maaş - Cezai Şart Çapraz Orantısızlık Denetimi
        if contract_type == "is":
            wage_clause = None
            wage_val = None
            penalty_clause = None
            penalty_val = None

            money_rx = re.compile(r"(\d{1,3}(?:\.\d{3})+|\d+)\s*tl\b")
            for c in lowered:
                if wage_val is None and any(k in c["text"] for k in ["aylık net ücret", "aylık brüt ücret", "aylık ücret", "maaş"]):
                    m = money_rx.search(c["text"])
                    if m:
                        wage_val = _parse_tr_number(m.group(1))
                        wage_clause = c
                if penalty_val is None and any(k in c["text"] for k in ["cezai şart", "ceza koşulu"]):
                    m = money_rx.search(c["text"])
                    if m:
                        penalty_val = _parse_tr_number(m.group(1))
                        penalty_clause = c

            if (
                wage_clause
                and penalty_clause
                and wage_val
                and penalty_val
                and wage_clause["id"] != penalty_clause["id"]
                and (penalty_val / wage_val) >= 12
            ):
                ratio = round(penalty_val / wage_val, 1)
                contradictions.append(
                    {
                        "rule_id": "CONFLICT_PENALTY_WAGE_RATIO",
                        "title": f"Ücret–Cezai Şart Aşırı Orantısızlığı ({ratio} Aylık Maaş)",
                        "level": "YELLOW",
                        "law_reference": "6098 sayılı TBK m. 182/3 ve Yargıtay İçtihatları",
                        "clause_ids": sorted({wage_clause["id"], penalty_clause["id"]}),
                        "clause_titles": [wage_clause["title"], penalty_clause["title"]],
                        "explanation": (
                            f"'{wage_clause['title']}' maddesinde belirlenen aylık ücret ({int(wage_val):,} TL) ile "
                            f"'{penalty_clause['title']}' maddesindeki cezai şart ({int(penalty_val):,} TL) arasında "
                            f"yaklaşık {ratio} aylık maaşa denk gelen aşırı orantısızlık tespit edilmiştir."
                        ).replace(",", "."),
                        "suggestion": "Cezai şart üst sınırını işçinin 3 ila 6 aylık ücreti bandına çekerek TBK m. 182/3 tenkis riskini azaltın.",
                    }
                )

        return contradictions

    # ------------------------------------------------------------------ #
    # EKSİK ZORUNLU BÖLÜM TESPİTİ                                        #
    # ------------------------------------------------------------------ #

    def _check_missing_clauses(
        self,
        clauses: list[dict[str, Any]],
        contract_type: str,
        full_text: str = "",
    ) -> list[dict[str, Any]]:
        required = self.REQUIRED_SECTIONS_BY_TYPE.get(
            contract_type, self.REQUIRED_SECTIONS_BY_TYPE["is"]
        )
        all_titles = [_tr_lower(c["title"]) for c in clauses]
        all_contents = [_tr_lower(c["content"]) for c in clauses]
        combined_content = "\n".join(all_contents)
        if full_text:
            combined_content = f"{_tr_lower(full_text)}\n{combined_content}"

        missing: list[dict[str, Any]] = []
        for section_name, cfg in required.items():
            title_matched = any(kw in title for title in all_titles for kw in cfg["title_keywords"])
            if cfg.get("require_all_content"):
                content_matched = all(kw in combined_content for kw in cfg["content_keywords"])
            else:
                content_matched = any(kw in combined_content for kw in cfg["content_keywords"])

            if not (title_matched or content_matched):
                missing.append(
                    {
                        "section": section_name,
                        "level": cfg["level"],
                        "law_reference": cfg["law_reference"],
                        "explanation": cfg["explanation"],
                        "suggestion": cfg["suggestion"],
                        "draft_clause": cfg.get("draft_clause", cfg["suggestion"]),
                    }
                )
        return missing

    # ------------------------------------------------------------------ #
    # REVİZE EDİLMİŞ YASAL MADDE METNİ ÜRETİMİ (.DOCX İNDİRME İÇİN)      #
    # ------------------------------------------------------------------ #

    def _build_revised_clause_text(
        self, original: str, findings: list[dict[str, Any]], contract_type: str
    ) -> str:
        """Riskli bir sözleşme maddesi için mevzuata uyumlu revize metin taslağı oluşturur."""
        revised = original
        rule_ids = {f["rule_id"] for f in findings}

        # İş Sözleşmesi otomatik revizyonları
        if "PROBATION_MAX_DURATION" in rule_ids:
            revised = re.sub(
                r"\b\d+\s*(?:\([^)]+\)\s*)?ay\b",
                "2 (iki) ay",
                revised,
                count=1,
                flags=re.IGNORECASE,
            )
        if "WEEKLY_HOURS_EXCEEDED" in rule_ids:
            revised = re.sub(
                r"(haftalık\s+(?:normal\s+)?çalışma\s+süresi\s*)\d+(?:[.,]\d+)?\s*saat",
                r"\g<1>45 saat",
                revised,
                flags=re.IGNORECASE,
            )
        if "OVERTIME_ANNUAL_LIMIT_EXCEEDED" in rule_ids:
            revised = re.sub(
                r"(yıllık\s+)\d+\s*(saat(?:e\s+kadar)?)",
                r"\g<1>270 \g<2>",
                revised,
                flags=re.IGNORECASE,
            )
        if "OVERTIME_INCLUDED_IN_WAGE" in rule_ids:
            revised = re.sub(
                r"bu\s+çalışmalar\s+aylık\s+ücrete\s+d[aâ]hildir\.?",
                "yıllık 270 saati aşmayan fazla çalışmalar işçinin yazılı onayı ile yapılır ve 4857 sayılı İş Kanunu m. 41 uyarınca %50 zamlı ödenir.",
                revised,
                flags=re.IGNORECASE,
            )
        if "NON_COMPETE_MAX_DURATION" in rule_ids:
            revised = re.sub(
                r"\b\d+\s*(?:\([^)]+\)\s*)?yıl\b",
                "1 (bir) yıl",
                revised,
                count=1,
                flags=re.IGNORECASE,
            )
        if "NON_COMPETE_OVERBROAD_GEOGRAPHY" in rule_ids:
            revised = re.sub(
                r"(?:türkiye\s+genelinde|tüm\s+türkiye(?:'de)?|yurt\s+genelinde|ülke\s+genelinde|dünya\s+genelinde)",
                "İşverenin fiilen faaliyet gösterdiği il sınırları içerisinde",
                revised,
                flags=re.IGNORECASE,
            )
        if "UNILATERAL_OR_EXCESSIVE_PENALTY" in rule_ids or "CONFLICT_PENALTY_WAGE_RATIO" in rule_ids:
            revised = re.sub(
                r"Aksi\s+halde\s+[\d\.]+\s*TL\s+cezai\s+şart\s+öder\.?",
                "İhlal halinde taraflar arasında karşılıklı ve işçinin en fazla 3 aylık net ücreti ile sınırlı orantılı tazminat sorumluluğu uygulanır (TBK m. 182/3).",
                revised,
                flags=re.IGNORECASE,
            )

        if "OUTDATED_LAW_5521" in rule_ids:
            revised = re.sub(
                r"5521\s+sayılı\s+İş\s+Mahkemeleri\s+Kanunu",
                "7036 sayılı İş Mahkemeleri Kanunu",
                revised,
                flags=re.IGNORECASE,
            )
            revised = re.sub(r"\b5521\s+sayılı\b", "7036 sayılı", revised, flags=re.IGNORECASE)
        if "OUTDATED_LAW_818" in rule_ids:
            revised = re.sub(
                r"818\s+sayılı\s+(?:Türk\s+)?Borçlar\s+Kanunu",
                "6098 sayılı Türk Borçlar Kanunu",
                revised,
                flags=re.IGNORECASE,
            )

        # Kira Sözleşmesi otomatik revizyonları
        if "RENT_INCREASE_OVER_TUFE" in rule_ids:
            revised = (
                "Yeni kira döneminde kira bedeli, 6098 sayılı Türk Borçlar Kanunu m. 344 uyarınca "
                "bir önceki kira yılında TÜFE'deki on iki aylık ortalamalara göre değişim oranını geçmemek üzere artırılacaktır."
            )
        if "DEPOSIT_MAX_3_MONTHS" in rule_ids or "DEPOSIT_CASH_NOT_BANK" in rule_ids:
            revised = (
                "Kiracı, 6098 sayılı TBK m. 342 uyarınca en fazla 3 (üç) aylık kira bedelini aşmamak kaydıyla "
                "belirlenen güvence bedelini, kiraya verenin onayı olmaksızın çekilmemek üzere vadeli tasarruf hesabına yatıracaktır."
            )
        if "RENT_ACCELERATION_INVALID" in rule_ids:
            revised = re.sub(
                r"Kira\s+bedelinin[^.]*muaccel[^.]*\.",
                "Kira bedelinin gecikmesi halinde 6098 sayılı TBK m. 315 ve m. 346 hükümleri uygulanır; muacceliyet şartı geçerli değildir.",
                revised,
                flags=re.IGNORECASE,
            )
        if "ARBITRARY_EVICTION_CLAUSE" in rule_ids:
            revised = re.sub(
                r"Kiraya\s+Veren[^.]*tahliyesini\s+talep\s+edebilir\.?",
                "Kiralananın tahliyesi yalnızca 6098 sayılı TBK m. 347-352 kapsamında kanunda öngörülen yasal sebepler ve usuller çerçevesinde talep edilebilir.",
                revised,
                flags=re.IGNORECASE,
            )

        # Gizlilik (NDA) otomatik revizyonları
        if "NDA_INDEFINITE_DURATION" in rule_ids or "NDA_NO_LEGAL_DISCLOSURE_EXCEPTION" in rule_ids:
            revised = (
                "Alan Taraf, kendisine aktarılan gizli bilgileri ticari sır niteliğindeki veriler hariç olmak üzere "
                "sözleşmenin sona ermesinden itibaren 5 (beş) yıl süreyle korumakla yükümlüdür. "
                "Kamuya açık hale gelen bilgiler ile kanuni zorunluluk veya mahkeme kararıyla açıklanması gereken bilgiler bu yükümlülüğün istisnasıdır."
            )
        if "NDA_UNILATERAL_HEAVY_PENALTY" in rule_ids:
            revised = (
                "Gizlilik yükümlülüğünün kusurlu ihlali halinde, ihlal eden taraf diğer tarafın ispatlanan "
                "doğrudan zararlarını ve taraflarca karşılıklı kararlaştırılan orantılı tazminatı ödemekle yükümlüdür (TBK m. 182/3)."
            )

        # Eğer doğrudan regex kalıbına oturmayan başka bir bulgu/çelişki varsa kısa revize notu ekle
        if revised == original:
            notes = "; ".join(dict.fromkeys(f["suggestion"] for f in findings))
            revised = f"{original}\n[HUKASIS Revize Notu: {notes}]"

        return revised


def analyze_contract_file(file_path: str, contract_type: str = "auto") -> dict[str, Any]:
    """Bir .pdf veya .docx sözleşme dosyasını okuyup kural motoruyla analiz eder."""
    full_text = parse_document(file_path)
    clauses = split_into_clauses(full_text)
    engine = ContractRuleEngine()
    return engine.analyze_clauses(clauses, contract_type=contract_type, full_text=full_text)


def _print_report(file_path: str, result: dict[str, Any]) -> None:
    level_labels = {
        "RED": "YÜKSEK RİSK [RED]",
        "YELLOW": "ORTA RİSK [YELLOW]",
        "GREEN": "GÜVENLİ [GREEN]",
    }
    summary = result["summary"]

    print("=" * 72)
    print(f"HUKASIS - KURAL TABANLI SÖZLEŞME ANALİZ RAPORU ({result['contract_type_label']})")
    print("=" * 72)
    print(f"Dosya               : {file_path}")
    print(f"Mevzuat             : {result['applicable_legislation']}")
    print(f"Genel Risk Skoru    : {result['overall_risk_score']} / 100 ({level_labels[result['overall_risk_level']]})")
    print(
        f"Madde Dağılımı      : Toplam {summary['total_clauses']} | "
        f"RED: {summary['red_count']} | YELLOW: {summary['yellow_count']} | GREEN: {summary['green_count']}"
    )
    print(
        f"Çelişki / Eksik     : {summary['contradiction_count']} Mantıksal Çelişki | "
        f"{summary['missing_count']} Eksik Zorunlu Bölüm"
    )
    print("=" * 72)

    if result["contradictions"]:
        print("\n--- MADDELER ARASI MANTIKSAL ÇELİŞKİLER ---")
        for idx, c in enumerate(result["contradictions"], start=1):
            print(f"  {idx}. [{c['level']}] {c['title']} ({' <-> '.join(c['clause_titles'])})")
            print(f"     Açıklama : {c['explanation']}")
            print(f"     Öneri    : {c['suggestion']}")

    print("\n--- MADDE BAZLI ANALİZ ---")
    for clause in result["clause_analyses"]:
        print(f"\n[{clause['risk_level']}] {clause['title']}")
        if not clause["findings"]:
            print("  -> Herhangi bir yasal ihlal tespit edilmedi.")
        else:
            for idx, f in enumerate(clause["findings"], start=1):
                print(f"  {idx}. [{f['level']}] {f['title']} ({f['law_reference']})")
                print(f"     Tespit   : {f['detected_value']} | Yasal Sınır: {f['legal_limit']}")
                print(f"     Öneri    : {f['suggestion']}")

    print("\n--- EKSİK ZORUNLU BÖLÜMLER ---")
    if not result["missing_clauses"]:
        print("  -> Eksik zorunlu bölüm tespit edilmedi.")
    else:
        for idx, m in enumerate(result["missing_clauses"], start=1):
            print(f"  {idx}. [{m['level']}] {m['section']} ({m['law_reference']})")
    print("\n" + "=" * 72)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    raw_args = sys.argv[1:]
    as_json = "--json" in raw_args
    ctype = "auto"
    filtered_args: list[str] = []
    i = 0
    while i < len(raw_args):
        if raw_args[i] == "--type" and i + 1 < len(raw_args):
            ctype = raw_args[i + 1]
            i += 2
        elif raw_args[i] == "--json":
            i += 1
        else:
            filtered_args.append(raw_args[i])
            i += 1

    target_file = filtered_args[0] if filtered_args else "data/raw/ornek_is_sozlesmesi.docx"

    try:
        analysis_result = analyze_contract_file(target_file, contract_type=ctype)
        if as_json:
            print(json.dumps(analysis_result, ensure_ascii=False, indent=2))
        else:
            _print_report(target_file, analysis_result)
    except Exception as exc:
        print(f"Hata: {exc}", file=sys.stderr)
        sys.exit(1)
