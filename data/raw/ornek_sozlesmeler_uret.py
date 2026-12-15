from docx import Document


def create_docx(path: str, heading: str, clauses: list[tuple[str, str]]) -> None:
    doc = Document()
    doc.add_heading(heading, 0)
    for title, content in clauses:
        doc.add_heading(title, level=2)
        doc.add_paragraph(content)
    doc.save(path)
    print(f"Oluşturuldu: {path}")


if __name__ == "__main__":
    # 1. Örnek Kira Sözleşmesi (Kasıtlı TBK ihlalleri + maddeler arası çelişki + eksik bölüm)
    kira_clauses = [
        (
            "MADDE 1 - TARAFLAR VE KİRALANAN",
            "İşbu kira sözleşmesi, bir tarafta 'Anadolu Gayrimenkul Yatırım A.Ş.' (bundan böyle KİRAYA VEREN olarak anılacaktır) ile diğer tarafta 'Mehmet Kaya' (bundan böyle KİRACI olarak anılacaktır) arasında Kadıköy / İstanbul adresindeki konutun kiralanması amacıyla 01.01.2027 tarihinde akdedilmiştir.",
        ),
        (
            "MADDE 2 - KİRA BEDELİ VE ÖDEME ŞEKLİ",
            "Aylık net kira bedeli 30.000 TL olup her ayın en geç 5. gününe kadar Kiraya Veren'in banka hesabına yatırılacaktır. Kira bedelinin bir ay gecikmesi halinde dönem sonuna kadar tüm kira bedelleri muaccel hale gelir.",
        ),
        (
            "MADDE 3 - KİRA ARTIŞ ORANI",
            "Yeni kira döneminde kira bedeli, yasal TÜFE oranına bakılmaksızın her yıl sabit %65 oranında artırılacaktır.",
        ),
        (
            "MADDE 4 - DEPOZİTO (GÜVENCE BEDELİ)",
            "Kiracı, sözleşme imzalanırken 5 (beş) aylık kira bedeline karşılık gelen 150.000 TL depozitoyu Kiraya Veren'e elden nakit olarak teslim edecektir.",
        ),
        (
            "MADDE 5 - TAHLİYE VE YETKİLİ MAHKEME",
            "Kiraya Veren, hiçbir gerekçe göstermeksizin dilediği zaman 15 gün önceden bildirim yaparak kiralananın tahliyesini talep edebilir. İşbu sözleşmeden doğacak uyuşmazlıklarda Ankara Mahkemeleri ve İcra Daireleri yetkilidir.",
        ),
        (
            "MADDE 6 - UYUŞMAZLIK ÇÖZÜMÜ VE YÜRÜRLÜK",
            "Sözleşmenin uygulanmasından kaynaklanan her türlü ihtilafta İstanbul Mahkemeleri yetkilidir. Sözleşme 01.01.2027 tarihinde yürürlüğe girer.",
        ),
    ]
    create_docx(
        "data/raw/ornek_kira_sozlesmesi.docx",
        "KONUT KİRA SÖZLEŞMESİ",
        kira_clauses,
    )

    # 2. Örnek Gizlilik Sözleşmesi / NDA (Kasıtlı ihlaller + süre çelişkisi + eksik istisnalar/iade)
    nda_clauses = [
        (
            "MADDE 1 - TARAFLAR VE AMAÇ",
            "İşbu Gizlilik Sözleşmesi (NDA), bir tarafta 'Vega Savunma Yazılım A.Ş.' (bundan böyle İFŞA EDEN TARAF olarak anılacaktır) ile diğer tarafta 'Zeynep Demir' (bundan böyle ALAN TARAF olarak anılacaktır) arasında 15.01.2027 tarihinde yürürlüğe girmek üzere akdedilmiştir.",
        ),
        (
            "MADDE 2 - GİZLİ BİLGİNİN TANIMI",
            "İfşa Eden Tarafça yazılı, sözlü veya elektronik ortamda paylaşılan her türlü kaynak kodu, müşteri listesi, fiyatlandırma, ticari sır ve teknik doküman Gizli Bilgi sayılır.",
        ),
        (
            "MADDE 3 - GİZLİLİK YÜKÜMLÜLÜĞÜ VE SÜRESİ",
            "Alan Taraf, kendisine aktarılan tüm gizli bilgileri sözleşmenin sona ermesinden sonra da süresiz ve ömür boyu korumakla yükümlüdür; hiçbir koşulda üçüncü kişilerle paylaşamaz.",
        ),
        (
            "MADDE 4 - SÖZLEŞME SÜRESİ VE SONA ERME",
            "İşbu sözleşme imza tarihinden itibaren 3 yıl süreyle geçerli olup gizlilik yükümlülüğü bu sürenin sonunda kendiliğinden sona erer.",
        ),
        (
            "MADDE 5 - CEZAİ ŞART VE SORUMLULUK",
            "Gizlilik yükümlülüğünün herhangi bir şekilde ihlali halinde yalnızca Alan Taraf, herhangi bir zarar ispatına gerek olmaksızın 2.500.000 TL tutarında tek taraflı cezai şart ödemeyi kabul eder.",
        ),
        (
            "MADDE 6 - YETKİLİ MAHKEME",
            "İşbu sözleşmeden doğan uyuşmazlıklarda İstanbul Çağlayan Mahkemeleri ve İcra Daireleri yetkilidir.",
        ),
    ]
    create_docx(
        "data/raw/ornek_gizlilik_sozlesmesi.docx",
        "GİZLİLİK VE BİLGİ KORUMA SÖZLEŞMESİ (NDA)",
        nda_clauses,
    )
