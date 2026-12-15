from docx import Document 

doc = Document()

doc.add_heading("BELİRSİZ SÜRELİ İŞ SÖZLEŞMESİ",0)

clauses = [
    (
        "MADDE 1 - TARAFLAR",
        "İşbu sözleşme, bir tarafta 'ABC Teknoloji A.Ş.' (bundan böyle İŞVEREN olarak anılacaktır) ile diğer tarafta 'Ahmet Yılmaz' (bundan böyle İŞÇİ olarak anılacaktır) arasında akdedilmiştir.",
    ),
    (
        "MADDE 2 - SÖZLEŞMENİN KONUSU VE SÜRESİ",
        "İşbu sözleşme belirsiz süreli olarak 01.12.2026 tarihinde yürürlüğe girer. İşçi, Yazılım Geliştirme Uzmanı unvanı ile görev yapacaktır.",
    ),
    (
        "MADDE 3 - DENEME SÜRESİ",
        "Taraflar arasında deneme süresi 4 (dört) ay olarak kararlaştırılmıştır. Bu süre içinde taraflar iş sözleşmesini bildirim süresine gerek olmaksızın ve tazminatsız feshedebilir.",
    ),
    (
        "MADDE 4 - ÇALIŞMA SÜRELERİ VE FAZLA MESAİ",
        "Haftalık normal çalışma süresi 55 saattir. İşveren gerekli gördüğü hallerde işçiye yıllık 400 saate kadar fazla çalışma yaptırabilir ve bu çalışmalar aylık ücrete dahildir.",
    ),
    (
        "MADDE 5 - ÜCRET VE ÖDEME ŞEKLİ",
        "İşçinin aylık net ücreti 45.000 TL olup, her ayın en geç 5. iş gününde işçinin banka hesabına yatırılır.",
    ),
    (
        "MADDE 6 - GİZLİLİK VE REKABET YASAĞI",
        "İşçi, iş ilişkisinin sona ermesinden itibaren 5 yıl boyunca Türkiye genelinde benzer faaliyet gösteren hiçbir şirkette çalışamaz. Aksi halde 1.000.000 TL cezai şart öder.",
    ),
]

for title, content in clauses:
    doc.add_heading(title, level=2)
    doc.add_paragraph(content)

doc.save("data/raw/ornek_is_sozlesmesi.docx")
print("Örnek sözleşme başarıyla oluşturuldu: data/raw/ornek_is_sozlesmesi.docx")
