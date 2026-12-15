# HUKASIS — Hukukta Yapay Zeka: Sözleşme Analizi ve Risk Değerlendirme Otomasyonu

**HUKASIS**, karmaşık Türkçe hukuk metinlerini ve sözleşmeleri (`.pdf` ve `.docx`) otomatik olarak çözümleyerek **mevzuata aykırı riskli ifadeleri**, **maddeler arası mantıksal çelişkileri**, **eksik zorunlu hükümleri** ve **taraflar/tutarlar/tarihler gibi temel hukuki varlıkları** tespit eden hibrit bir dijital hukuk inceleme platformudur.

Kurumsal hukuk departmanları, avukatlar ve noterlik süreçlerinde sözleşme ön inceleme süresini önemli ölçüde azaltmayı ve operasyonel hataları en aza indirmeyi hedefler.

---

## 1. Sistem Mimarisi

HUKASIS, kural tabanlı mevzuat denetimi ile Türkçe derin öğrenme (BERT) modellerini birleştiren **4 katmanlı hibrit bir mimari** üzerine kuruludur:

```mermaid
flowchart LR
    A["Belge Yükleme<br/>(.pdf / .docx)"] --> B["Metin Çıkarımı & Madde Bölme<br/>PyMuPDF + python-docx<br/>(backend/parser.py)"]
    B --> C1["Kural & Çapraz Çelişki Motoru<br/>4857 / 6098 / 7036 / 6698<br/>(backend/rule_engine.py)"]
    B --> C2["Türkçe NLP Katmanı<br/>BERT NER + BERT QA + Regex<br/>(backend/nlp_analyzer.py)"]
    C1 --> D["Risk Skorlama (0-100)<br/>Eksik Madde & Revizyon Taslağı"]
    C2 --> D
    D --> E["FastAPI REST Servisi<br/>(backend/main.py)"]
    E --> F1["React + Vite Web Arayüzü<br/>Panel · Risk · Sözleşmeler · QA<br/>(frontend/src/)"]
    E --> F2["Raporlama & Çıktı<br/>UTF-8 PDF Raporu & Revize .docx<br/>(backend/exporter.py)"]
```

### Temel Yetenekler
- **Çok Formatlı Belge Ayrıştırma (`parser.py`):** PDF (`PyMuPDF`) ve Word (`python-docx`, paragraf + tablo desteği) belgelerinden metin çıkarır; `MADDE 1`, `Madde 1-`, `1. TARAFLAR`, `14. CEZAİ ŞART`, `1- Taraflar`, `2) Konu` gibi farklı madde numaralandırma stillerini otomatik olarak ayrıştırır.
- **Kural Tabanlı Mevzuat Denetimi & Çapraz Çelişki Tespiti (`rule_engine.py`):**
  - Sözleşme maddelerindeki kanuni üst/alt sınır ihlallerini **Yüksek Risk (`RED`)**, **Orta Risk (`YELLOW`)** ve **Uygun (`GREEN`)** olarak derecelendirir ve 0–100 arası genel risk skoru üretir.
  - Farklı maddeler arasındaki mantıksal tutarsızlıkları yakalar *(örn. belirsiz süreli ↔ kendiliğinden sona erme çelişkisi, fazla mesai ücrete dahil ↔ %50 zamlı ödeme çelişkisi, yetkili mahkeme şehir çelişkisi, süresiz ↔ belirli yıl çelişkisi, maaş–cezai şart aşırı orantısızlığı)*.
  - Mülga mevzuat atıflarını *(örn. 5521 sayılı İş Mahkemeleri Kanunu → 7036 sayılı İş Mahkemeleri Kanunu)* tespit edip güncel mevzuatla revize eder.
- **Hibrit Türkçe NLP — NER ve Soru-Cevap (`nlp_analyzer.py`):**
  - **NER:** HuggingFace `savasy/bert-base-turkish-ner-cased` modeli + hukuki kavram kara listesi + Türkçe regex katmanıyla tarafları (`ORG`/`PER`), tarihleri, parasal tutarları, süreleri ve görev unvanlarını çıkarır.
  - **QA:** `savasy/bert-base-turkish-squad` (`AutoModelForQuestionAnswering`) modeliyle sözleşme metnine sorulan doğal dil sorularına cevap, güven skoru ve **kaynak madde bağlantısı** üretir. Model indirilemediği durumlarda çökmeden güvenli regex fallback moduna geçer.
- **Gerçek PDF Risk Raporu & Revize Word Belgesi (`exporter.py`):**
  - `reportlab` (UTF-8 Türkçe TrueType font destekli) ile yönetici özeti, NER tablosu, mantıksal çelişkiler, madde bazlı bulgular ve eksik bölümleri içeren indirilebilir **PDF Raporu** üretir.
  - `python-docx` ile riskli maddeleri mevzuata uyumlu önerilen metinlerle güncelleyip eksik zorunlu bölümleri taslak olarak sona ekleyen **Revize Sözleşme (`.docx`)** indirir.
- **Editöryal LegalTech Web Arayüzü (`frontend/`):**
  - Aydınlık (arşiv kağıdı `#F9F8F6` + antrasit `#18181B`) ve Karanlık mod desteği, `Newsreader` (serif) + `Inter` (sans-serif) tipografi, bağımsız kaydırılabilen sol/sağ çalışma panelleri, **Yüksek Risk / Orta Risk / Seçili Madde** görünüm kutucukları ve etkileşimli kaynak maddeye odaklanma (`↗ Maddeye Git`).

---

## 2. Desteklenen Mevzuat ve Sözleşme Türleri

| Sözleşme Türü | Kapsanan Mevzuat | Başlıca Denetimler |
|---|---|---|
| **İş Sözleşmesi** | 4857 sayılı İş Kanunu, 6098 sayılı TBK, 7036 sayılı İş Mahkemeleri K., 6698 sayılı KVKK | Deneme süresi (max 2 ay, m. 15), haftalık çalışma (max 45 saat, m. 63), günlük/gece limitleri (11 / 7,5 saat), yıllık fazla mesai (max 270 saat, m. 41), fazla mesainin ücrete dahil edilmesi, rekabet yasağı süresi (max 2 yıl) & coğrafi sınırı (TBK m. 445), tek taraflı/fahiş cezai şart (TBK m. 420, m. 182/3), yıllık izin alt sınırı (min 14 gün, m. 53), mülga 5521 kanun atfı, KVKK açık rıza ve veri aktarımı, eksik zorunlu bölümler |
| **Kira Sözleşmesi** | 6098 sayılı TBK (Konut ve Çatılı İşyeri Kiraları), 6325 sayılı Arabuluculuk K. | Kira artış sınırı (TÜFE 12 aylık ortalama, TBK m. 344), depozito üst sınırı (max 3 kira bedeli & vadeli banka hesabı, TBK m. 342), muacceliyet/ceza koşulu yasağı (TBK m. 346), keyfi tahliye yasağı (TBK m. 347-352), yetkili mahkeme çelişkisi, eksik demirbaş/gider paylaşımı |
| **Gizlilik Sözleşmesi (NDA)** | 6098 sayılı TBK, 6102 sayılı TTK, 6698 sayılı KVKK | Süresiz/ömür boyu gizlilik yükümlülüğü riski, tek taraflı ağır cezai şart (TBK m. 182/3), yasal ifşa istisnasının dışlanması, süre çelişkileri, eksik *Gizli Bilginin İstisnaları* ve *İade/İmha* maddeleri |

---

## 3. Kurulum ve Çalıştırma

### Ön Koşullar
- Python **3.10+** (önerilen: Python 3.11)
- Node.js **18+** ve npm *(React + Vite arayüzünü derlemek veya geliştirme modunda çalıştırmak için)*
- İnternet bağlantısı *(yalnızca ilk çalıştırmada HuggingFace Türkçe BERT modellerini önbelleğe almak için)*

### 1) Backend Kurulumu (Python Sanal Ortam)
Proje kök dizininde PowerShell (Windows) üzerinden:

```powershell
# Sanal ortamı oluştur
python -m venv venv

# Sanal ortamı aktif et (Windows PowerShell)
.\venv\Scripts\Activate.ps1

# Tüm Python paketlerini tek komutla kur
pip install -r requirements.txt
```

> **macOS / Linux için sanal ortam aktivasyonu:** `source venv/bin/activate`

### 2) Frontend Kurulumu ve Derleme (React + Vite)

```powershell
cd frontend
npm install
npm run build
cd ..
```

### 3) Uygulamayı Başlatma

**Tek Sunucuda (Önerilen — FastAPI + Derlenmiş React):**
```powershell
.\venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```
- **Web Arayüzü:** `http://127.0.0.1:8000`
- **Swagger API Dokümantasyonu:** `http://127.0.0.1:8000/docs`

**Geliştirme Modu (Hot Reload ile React Vite Dev Server):**
Backend yukarıdaki gibi `8000` portunda çalışırken ikinci bir terminalde:
```powershell
cd frontend
npm run dev
```
- Vite geliştirme sunucusu `http://localhost:5173` üzerinde açılır ve `/api` ile `/export` isteklerini otomatik olarak `http://127.0.0.1:8000` adresine yönlendirir.

### 3) Komut Satırı Modül Testleri ve Birim Testler (`pytest`)

```powershell
# Tüm otomatik birim testlerini çalıştır
pytest -v

# Kural motorunu tekil dosya üzerinde test et
python backend/rule_engine.py data/raw/ornek_is_sozlesmesi.docx --type is
python backend/rule_engine.py data/raw/ornek_kira_sozlesmesi.docx --type kira
python backend/rule_engine.py data/raw/ornek_gizlilik_sozlesmesi.docx --type nda

# Türkçe BERT NER + QA modülünü doğrudan test et
python backend/nlp_analyzer.py data/raw/ornek_is_sozlesmesi.docx
```

---

## 4. API Uç Noktaları

| Metot | Uç Nokta | Açıklama |
|---|---|---|
| `GET` | `/api/health` | Servis sağlık durumu ve aktif NLP motor bilgisi |
| `GET` | `/api/analyze-sample?contract_type=is\|kira\|nda` | Hazır örnek sözleşmelerden birini analiz eder |
| `POST` | `/api/analyze` *(ve `/analyze`)* | Yüklenen `.pdf` veya `.docx` sözleşmesini analiz eder (`multipart/form-data`) |
| `POST` | `/api/ask` | Aktif analiz oturumu üzerinde Türkçe soru-cevap çalıştırır |
| `GET` | `/export/pdf/{analysis_id}` | UTF-8 Türkçe karakter destekli PDF risk raporu indirir |
| `GET` | `/export/docx/{analysis_id}` | Riskli maddeleri güncellenmiş revize Word (`.docx`) belgesi indirir |
| `GET` | `/api/history` | Oturum içinde incelenen belgelerin özet listesini döndürür |

---

## 5. Proje Klasör Yapısı

```text
hukuk-yz-sozlesme-analizi/
├── backend/
│   ├── parser.py                  # PDF (PyMuPDF) ve Word (python-docx) metin çıkarıcı & madde bölücü
│   ├── rule_engine.py             # İş, Kira, NDA kural motoru, çapraz çelişki & revize metin üretici
│   ├── nlp_analyzer.py            # Türkçe BERT NER + QA + hukuki regex hibrit NLP katmanı
│   ├── exporter.py                # UTF-8 PDF risk raporu (ReportLab) ve revize .docx üreticisi
│   └── main.py                    # FastAPI REST API ve statik arayüz sunucusu
├── frontend/
│   ├── index.html                 # Vite HTML giriş noktası (Newsreader + Inter + tema önyükleme)
│   ├── package.json               # React 19 + Vite 6 bağımlılıkları
│   ├── vite.config.js             # /api ve /export FastAPI proxy yapılandırması
│   ├── public/
│   │   └── gemini-svg.svg         # Favicon & marka logosu
│   └── src/
│       ├── main.jsx               # React kök başlatıcı
│       ├── App.jsx                # Merkezi durum yönetimi ve sekme orkestrasyonu
│       ├── styles.css             # Kurumsal LegalTech editöryal stil sistemi (Light & Dark Mode)
│       ├── api/
│       │   └── client.js          # REST API istemcisi ve dosya indirme yardımcıları
│       └── components/
│           ├── Sidebar.jsx        # Sol menü ve aktif mevzuat listesi
│           ├── Topbar.jsx         # Üst bar, Dark/Light buton, tür seçici ve rapor butonları
│           ├── KpiStrip.jsx       # 4 mimari KPI göstergesi ve SVG risk halkası
│           ├── ClausesPanel.jsx   # Sol panel: arama, filtre, yazı boyutu ve madde listesi
│           ├── FindingsPanel.jsx  # Sağ panel: Yüksek/Orta/Seçili kutucukları, çelişkiler, NER, QA
│           ├── RiskReportView.jsx # Mevzuat Uyum Raporu görünümü
│           ├── ContractsView.jsx  # Sürükle-bırak yükleme ve oturum geçmişi
│           ├── QaView.jsx         # Sözleşme içi hukuki sorgulama ekranı
│           └── UploadModal.jsx    # Yeni belge yükleme modalı
├── data/
│   └── raw/
│       ├── ornek_is_sozlesmesi.docx         # Kasıtlı ihlaller içeren örnek İş Sözleşmesi
│       ├── ornek_kira_sozlesmesi.docx       # Kasıtlı ihlaller ve çelişki içeren örnek Kira Sözleşmesi
│       ├── ornek_gizlilik_sozlesmesi.docx   # Kasıtlı ihlaller ve çelişki içeren örnek NDA
│       ├── ornek_uret.py                    # İş sözleşmesi test belgesi üretim betiği
│       └── ornek_sozlesmeler_uret.py        # Kira ve NDA test belgeleri üretim betiği
├── tests/
│   └── test_hukasis.py            # Parser, kural motoru, çapraz çelişki, NER/QA ve exporter pytest paketi
├── .gitignore                     # Sanal ortam, önbellek ve geçici çıktı dışlamaları
├── requirements.txt               # Tek komutla kurulum için sabitlenmiş Python bağımlılıkları
└── README.md                      # Proje dokümantasyonu
```

---

> **Yasal Uyarı:** HUKASIS, sözleşme ön inceleme süreçlerini hızlandırmak için geliştirilmiş akademik bir karar destek sistemidir; üretilen analiz ve taslak revizyonlar nihai hukuki mütalaa yerine geçmez.
