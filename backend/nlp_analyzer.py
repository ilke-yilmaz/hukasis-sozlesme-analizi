import logging
import re
import sys
from typing import Any

try:
    from backend.parser import parse_document, split_into_clauses
except ImportError:
    from parser import parse_document, split_into_clauses


logger = logging.getLogger(__name__)


def _tr_lower(text: str) -> str:
    """Türkçe büyük/küçük harf dönüşümünü (İ->i, I->ı) doğru şekilde yapar."""
    return text.replace("İ", "i").replace("I", "ı").lower()


def _normalize_compare_key(text: str) -> str:
    """Nokta ve boşluk farklarını ('A. Ş' vs 'A.Ş.') yok sayarak karşılaştırma anahtarı üretir."""
    return re.sub(r"[\s\.,;:'\"\-]+", "", _tr_lower(text))


class TurkishLegalNLPAnalyzer:
    """
    Türkçe hukuk metinleri için hibrit Doğal Dil İşleme (NER + Soru-Cevap) katmanı.

    - NER: `savasy/bert-base-turkish-ner-cased` (ORG / PER) + Türkçe hukuk regex katmanı
      (Tarihler, Parasal Tutarlar, Süre İfadeleri, Görev/Unvan).
    - QA : `savasy/bert-base-turkish-squad` (`AutoModelForQuestionAnswering` — Transformers v4 & v5 uyumlu)
      ile sözleşme metninden çıkarımsal soru-cevap ve güven skoru (`score`).
    - Fallback: Model indirme/bellek hatası durumunda uygulama çökmeden uyarı verir
      ve regex tabanlı hibrit katmanla çalışmaya devam eder.
    """

    NER_MODEL_NAME = "savasy/bert-base-turkish-ner-cased"
    QA_MODEL_NAME = "savasy/bert-base-turkish-squad"

    TURKISH_MONTHS = (
        "ocak|şubat|mart|nisan|mayıs|haziran|temmuz|ağustos|eylül|ekim|kasım|aralık"
    )

    NON_ENTITY_WORDS = {
        "işveren",
        "işçi",
        "taraflar",
        "madde",
        "türkiye",
        "uzmanı",
        "müdürü",
        "yetkilisi",
        "personel",
        "çalışan",
        "telafi",
        "tatil",
        "bayram",
        "genel",
        "özel",
        "hafta",
        "saat",
        "gün",
        "aylık",
        "yıllık",
    }

    # Hukuki kavram, kanun adı ve başlıkları "Taraf / Kurum" listesinden temizleyen kara liste
    LEGAL_BLACKLIST_SUBSTRINGS = (
        "kanun",
        "bayram",
        "tatil",
        "telafi",
        "madde",
        "sözleşme",
        "mahkeme",
        "icra daire",
        "yönetmeli",
        "mevzuat",
        "tebliğ",
        "tüzü",
        "kararname",
        "arabulucu",
        "resmi gazete",
        "türkiye cumhuriyeti",
        "sosyal güvenlik",
        "sgk",
        "tbk",
        "hmk",
        "kvkk",
        "işveren",
        "işçi",
        "kiracı",
        "kiraya veren",
        "taraflar",
        "fazla mesai",
        "fazla çalışma",
        "yıllık izin",
        "deneme süre",
        "cezai şart",
        "rekabet yasağ",
        "gizli bilgi",
        "çalışma süre",
        "diğer koşul",
        "genel hüküm",
        "ücret ve ödeme",
        "fesih",
        "ihbar",
        "kıdem",
        "tazminat",
        "sayılı",
    )

    COMPANY_INDICATORS = (
        "a.ş.",
        "a.ş",
        "ltd.",
        "şti.",
        "limited",
        "anonim",
        "holding",
        "san. tic",
        "sanayi",
        "ticaret",
        "koop",
        "bankası",
        "vakfı",
        "derneği",
        "teknoloji",
        "yazılım",
        "gayrimenkul",
        "yatırım",
        "savunma",
        "mühendislik",
        "danışmanlık",
        "inşaat",
        "grup",
    )

    def __init__(self, use_transformer: bool = True) -> None:
        self.use_transformer = use_transformer
        self._ner_pipeline = None
        self._qa_tokenizer = None
        self._qa_model = None
        self._torch = None
        self.engine_mode = "regex-fallback"
        self.load_warnings: list[str] = []

        if use_transformer:
            self._init_transformers()

    def _init_transformers(self) -> None:
        """HuggingFace Türkçe NER ve QA modellerini güvenli biçimde yükler."""
        try:
            import torch  # type: ignore
            from transformers import (  # type: ignore
                AutoModelForQuestionAnswering,
                AutoTokenizer,
                pipeline,
            )

            self._torch = torch
        except Exception as exc:
            msg = f"transformers/torch kütüphanesi yüklenemedi ({exc}). Regex fallback modunda devam ediliyor."
            self.load_warnings.append(msg)
            print(f"[UYARI] {msg}", file=sys.stderr)
            return

        # 1. Türkçe NER Modeli
        try:
            self._ner_pipeline = pipeline(
                "ner",
                model=self.NER_MODEL_NAME,
                tokenizer=self.NER_MODEL_NAME,
                aggregation_strategy="simple",
                device=-1,  # CPU
            )
        except Exception as exc:
            msg = f"Türkçe NER modeli ({self.NER_MODEL_NAME}) yüklenemedi: {exc}. Regex NER kullanılacak."
            self.load_warnings.append(msg)
            print(f"[UYARI] {msg}", file=sys.stderr)
            self._ner_pipeline = None

        # 2. Türkçe QA Modeli (Transformers v5 uyumlu doğrudan AutoModelForQuestionAnswering)
        try:
            self._qa_tokenizer = AutoTokenizer.from_pretrained(self.QA_MODEL_NAME)
            self._qa_model = AutoModelForQuestionAnswering.from_pretrained(self.QA_MODEL_NAME)
            self._qa_model.eval()
        except Exception as exc:
            msg = f"Türkçe QA modeli ({self.QA_MODEL_NAME}) yüklenemedi: {exc}. Kural tabanlı QA fallback kullanılacak."
            self.load_warnings.append(msg)
            print(f"[UYARI] {msg}", file=sys.stderr)
            self._qa_tokenizer = None
            self._qa_model = None

        if self._ner_pipeline is not None and self._qa_model is not None:
            self.engine_mode = "huggingface-bert-hybrid"
        elif self._ner_pipeline is not None or self._qa_model is not None:
            self.engine_mode = "partial-transformer-hybrid"
        else:
            self.engine_mode = "regex-fallback"

    # ------------------------------------------------------------------ #
    # 1. NAMED ENTITY RECOGNITION (HİBRİT: BERT NER + HUKUKİ REGEX)      #
    # ------------------------------------------------------------------ #

    def extract_entities(
        self, full_text: str, clauses: list[dict[str, Any]] | None = None
    ) -> dict[str, Any]:
        """
        Sözleşmeden tarafları (ORG/PER), tarihleri, parasal tutarları,
        süre ifadelerini ve görev unvanını temiz bir sözlük halinde döndürür.
        """
        job_title = self._extract_job_title(full_text)
        parties = self._extract_parties_regex(full_text)
        bert_entities = self._extract_ner_with_bert(full_text, job_title=job_title)
        self._merge_bert_entities_into_parties(bert_entities, parties)

        dates = self._extract_dates(full_text)
        amounts = self._extract_monetary_amounts(full_text)
        durations = self._extract_durations(full_text)

        organizations = [p["name"] for p in parties if p["entity_type"] == "ORG"]
        persons = [p["name"] for p in parties if p["entity_type"] == "PER"]

        # Web arayüzünde gösterilecek özet NER etiketleri
        ner_tags: list[dict[str, str]] = []
        for d in dates[:2]:
            ner_tags.append({"label": d["label"], "value": d["value"], "category": "DATE"})
        for p in parties[:10]:
            ner_tags.append({"label": p["role"], "value": p["name"], "category": p["entity_type"]})
        if job_title:
            ner_tags.append({"label": "Görev", "value": job_title, "category": "ROLE"})
        for m in amounts:
            ner_tags.append({"label": m["label"], "value": m["value"], "category": m["category"]})

        return {
            "engine_mode": self.engine_mode,
            "ner_model": self.NER_MODEL_NAME if self._ner_pipeline is not None else "regex-fallback",
            "qa_model": self.QA_MODEL_NAME if self._qa_model is not None else "regex-fallback",
            "warnings": list(self.load_warnings),
            "party_count": len(parties),
            "organizations": organizations,
            "persons": persons,
            "parties": parties,
            "dates": dates,
            "monetary_amounts": amounts,
            "durations": durations,
            "job_title": job_title,
            "bert_raw_entities": bert_entities,
            "ner_tags": ner_tags,
        }

    def _clean_entity_name(self, name: str) -> str:
        cleaned = name.replace("##", "")
        cleaned = re.sub(r"\s+([.,;:])", r"\1", cleaned)
        # BERT'in "A. Ş" şeklinde ayırdığı kısaltmaları düzelt
        cleaned = re.sub(r"\bA\.\s*Ş\.?", "A.Ş.", cleaned)
        cleaned = re.sub(r"\bLtd\.\s*Şti\.?", "Ltd. Şti.", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip(" '\"\t\n,;:-")
        if cleaned.endswith(".") and not cleaned.endswith(
            ("A.Ş.", "Şti.", "Ltd.", "Tic.", "San.")
        ):
            cleaned = cleaned[:-1].strip()
        return cleaned

    def _is_company_name(self, name: str) -> bool:
        low = _tr_lower(name)
        return any(ind in low for ind in self.COMPANY_INDICATORS)

    def _is_valid_party_entity(self, name: str, entity_type: str) -> bool:
        """
        Kanun adları, tatil/bayram/telafi gibi hukuki kavramlar, boş şablon çizgileri
        ve 2 karakterden kısa parçaları Taraf listesinden temizler.
        """
        cleaned = self._clean_entity_name(name)
        # 2 karakter ve altını ya da harf içermeyen şablon boşluklarını (...., ____) ele
        alpha_only = [ch for ch in cleaned if ch.isalpha()]
        if len(cleaned) <= 2 or len(alpha_only) <= 2:
            return False

        low = _tr_lower(cleaned)
        if low in self.NON_ENTITY_WORDS:
            return False

        # Kara liste alt metin kontrolü (Kanunu, Bayram, Tatil, Telafi, Madde, Sözleşme, Mahkeme vb.)
        if any(term in low for term in self.LEGAL_BLACKLIST_SUBSTRINGS):
            return False

        # Şirket göstergesi taşımayan TAMAMI BÜYÜK HARF hukuki başlık parçalarını ORG sayma
        if entity_type == "ORG":
            upper_ratio = sum(1 for ch in alpha_only if ch.isupper()) / len(alpha_only)
            if upper_ratio >= 0.85 and not self._is_company_name(cleaned):
                return False

        # Kişi (PER) varlığı en az ad + soyad (2 kelime) olmalı ve rakam içermemeli
        if entity_type == "PER":
            if len(cleaned.split()) < 2 or any(ch.isdigit() for ch in cleaned):
                return False

        return True

    def _extract_ner_with_bert(
        self, text: str, job_title: str | None = None
    ) -> list[dict[str, Any]]:
        """HuggingFace Türkçe BERT NER modeli ile ORG ve PER varlıklarını çıkarır."""
        if self._ner_pipeline is None:
            return []

        results: list[dict[str, Any]] = []
        job_title_low = _tr_lower(job_title) if job_title else ""

        try:
            chunks = [text[i : i + 1500] for i in range(0, len(text), 1500)]
            seen: set[tuple[str, str]] = set()

            for chunk in chunks:
                preds = self._ner_pipeline(chunk)
                for item in preds:
                    group = str(item.get("entity_group", "")).upper()
                    score = round(float(item.get("score", 0.0)), 4)
                    if group not in {"ORG", "PER"} or score < 0.72:
                        continue

                    word = self._clean_entity_name(str(item.get("word", "")))
                    word_low = _tr_lower(word)
                    if not self._is_valid_party_entity(word, group):
                        continue

                    # Görev unvanının bir parçasını yanlışlıkla kişi (PER) olarak etiketlemeyi engelle
                    if group == "PER" and job_title_low and word_low in job_title_low:
                        continue

                    key = (group, _normalize_compare_key(word))
                    if key not in seen:
                        seen.add(key)
                        results.append(
                            {
                                "entity_group": group,
                                "text": word,
                                "score": score,
                            }
                        )
        except Exception as exc:
            msg = f"BERT NER çıkarımı sırasında hata oluştu ({exc}). Regex sonuçları kullanılıyor."
            logger.warning(msg)
            print(f"[UYARI] {msg}", file=sys.stderr)

        return results

    def _merge_bert_entities_into_parties(
        self, bert_entities: list[dict[str, Any]], parties: list[dict[str, Any]]
    ) -> None:
        """
        BERT NER çıktılarındaki ORG/PER tespitlerini taraflar listesiyle tekilleştirerek
        birleştirir; gerçek şirket (A.Ş., Ltd. Şti.) ve kişi isimlerini önceliklendirir.
        """
        for ent in bert_entities:
            ent_name = ent["text"]
            ent_group = ent["entity_group"]
            if not self._is_valid_party_entity(ent_name, ent_group):
                continue

            ent_key = _normalize_compare_key(ent_name)
            ent_score = ent["score"]

            matched_existing = False
            for p in parties:
                p_key = _normalize_compare_key(p["name"])
                if ent_key == p_key or ent_key in p_key or p_key in ent_key:
                    p["source"] = "bert+regex"
                    p["score"] = max(float(p.get("score", 0.0)), ent_score)
                    matched_existing = True
                    break

            if not matched_existing:
                role = "Kurum / Taraf" if ent_group == "ORG" else "Kişi / Taraf"
                parties.append(
                    {
                        "role": role,
                        "name": ent_name,
                        "entity_type": ent_group,
                        "source": "bert-ner",
                        "score": ent_score,
                    }
                )

        # Öncelik sıralaması: Rolü belli gerçek şirket/kişiler en üstte
        def priority_key(p: dict[str, Any]) -> tuple[int, int, float]:
            has_specific_role = 0 if p["role"] not in {"Kurum / Taraf", "Kişi / Taraf", "Taraf"} else 1
            is_company_or_person = 0 if (self._is_company_name(p["name"]) or p["entity_type"] == "PER") else 1
            return (has_specific_role, is_company_or_person, -float(p.get("score", 0.0)))

        parties.sort(key=priority_key)

    def _extract_parties_regex(self, text: str) -> list[dict[str, Any]]:
        parties: list[dict[str, Any]] = []
        seen_keys: set[str] = set()

        def add_party(role: str, name: str, entity_type: str) -> None:
            cleaned = self._clean_entity_name(name)
            if not self._is_valid_party_entity(cleaned, entity_type):
                return
            key = _normalize_compare_key(cleaned)
            if key not in seen_keys:
                seen_keys.add(key)
                parties.append(
                    {
                        "role": role,
                        "name": cleaned,
                        "entity_type": entity_type,
                        "source": "regex",
                        "score": 0.90,
                    }
                )

        # 1. Tırnak içi ve parantezli rol kalıpları: 'ABC Teknoloji A.Ş.' (... İŞVEREN / KİRAYA VEREN / İFŞA EDEN ...)
        quoted_role_pattern = re.compile(
            r"['\"“”]([^'\"“”]{3,80})['\"“”]\s*\([^)]{0,65}?(İŞVEREN|İŞÇİ|İşveren|İşçi|KİRAYA VEREN|Kiraya Veren|KİRACI|Kiracı|İFŞA EDEN TARAF|İFŞA EDEN|İfşa Eden|ALAN TARAF|Alan Taraf|ALICI|SATICI)[^)]{0,40}?\)"
        )
        for m in quoted_role_pattern.finditer(text):
            raw_name = m.group(1)
            raw_role = _tr_lower(m.group(2))
            if "işveren" in raw_role:
                add_party("İşveren", raw_name, "ORG")
            elif "işçi" in raw_role:
                add_party("İşçi", raw_name, "PER")
            elif "kiraya veren" in raw_role:
                add_party("Kiraya Veren", raw_name, "ORG" if any(s in raw_name for s in ["A.Ş", "Ltd", "Şti", "Holding"]) else "PER")
            elif "kiracı" in raw_role:
                add_party("Kiracı", raw_name, "ORG" if any(s in raw_name for s in ["A.Ş", "Ltd", "Şti", "Holding"]) else "PER")
            elif "ifşa eden" in raw_role:
                add_party("İfşa Eden", raw_name, "ORG" if any(s in raw_name for s in ["A.Ş", "Ltd", "Şti", "Holding"]) else "PER")
            elif "alan taraf" in raw_role:
                add_party("Alan Taraf", raw_name, "ORG" if any(s in raw_name for s in ["A.Ş", "Ltd", "Şti", "Holding"]) else "PER")
            else:
                add_party("Taraf", raw_name, "ORG")

        # 2. Etiketli satır ve tablo kalıpları ('İşveren: ...', 'İşveren | ...', 'Unvanı: ...', 'Adı Soyadı: ...')
        labeled_patterns = [
            (r"(?im)^\s*(?:işveren|şirket|unvanı|ünvanı)\s*[:\-\|]\s*([^\n,;\|]{3,80})", "İşveren", "ORG"),
            (r"(?im)^\s*(?:işçi|çalışan|personel|adı\s+soyadı)\s*[:\-\|]\s*([^\n,;\|]{3,60})", "İşçi", "PER"),
            (r"(?im)^\s*kiraya\s+veren\s*[:\-\|]\s*([^\n,;\|]{3,80})", "Kiraya Veren", "ORG"),
            (r"(?im)^\s*kiracı\s*[:\-\|]\s*([^\n,;\|]{3,60})", "Kiracı", "PER"),
            (r"(?im)^\s*ifşa\s+eden(?:\s+taraf)?\s*[:\-\|]\s*([^\n,;\|]{3,80})", "İfşa Eden", "ORG"),
            (r"(?im)^\s*alan\s+taraf\s*[:\-\|]\s*([^\n,;\|]{3,60})", "Alan Taraf", "PER"),
        ]
        for pattern, role, etype in labeled_patterns:
            for m in re.finditer(pattern, text):
                add_party(role, m.group(1), etype)

        # 3. Şirket unvan kalıpları (fallback)
        if not any(p["entity_type"] == "ORG" for p in parties):
            company_pattern = re.compile(
                r"\b([A-ZÇĞİÖŞÜ][\wÇĞİÖŞÜçğıöşü&\-\.\s]{2,50}?(?:A\.Ş\.|Ltd\.?\s*Şti\.?|Limited\s+Şirketi|Anonim\s+Şirketi|Holding))"
            )
            for m in company_pattern.finditer(text):
                add_party("İşveren", m.group(1), "ORG")

        return parties

    def _extract_dates(self, text: str) -> list[dict[str, str]]:
        dates: list[dict[str, str]] = []
        seen: set[str] = set()

        numeric_date = re.compile(r"\b(\d{1,2}[./-]\d{1,2}[./-]\d{2,4})\b")
        for m in numeric_date.finditer(text):
            val = m.group(1)
            if val in seen:
                continue
            seen.add(val)
            ctx = _tr_lower(text[max(0, m.start() - 45) : min(len(text), m.end() + 45)])
            label = (
                "Yürürlük Tarihi"
                if any(k in ctx for k in ["yürürlüğ", "başlangıç", "başlar"])
                else "Tarih"
            )
            dates.append({"label": label, "value": val})

        textual_date = re.compile(
            rf"\b(\d{{1,2}}\s+(?:{self.TURKISH_MONTHS})\s+\d{{4}})\b",
            re.IGNORECASE,
        )
        for m in textual_date.finditer(text):
            val = m.group(1)
            if val in seen:
                continue
            seen.add(val)
            dates.append({"label": "Tarih", "value": val})

        return dates

    def _extract_monetary_amounts(self, text: str) -> list[dict[str, str]]:
        amounts: list[dict[str, str]] = []
        seen: set[str] = set()

        money_pattern = re.compile(
            r"(\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:,\d{1,2})?)\s*(TL|Türk\s+Lirası|USD|EUR|Dolar|Euro)\b",
            re.IGNORECASE,
        )
        for m in money_pattern.finditer(text):
            unit = m.group(2).upper() if len(m.group(2)) <= 3 else m.group(2)
            raw_val = f"{m.group(1)} {unit}"
            ctx = _tr_lower(text[max(0, m.start() - 60) : min(len(text), m.end() + 60)])

            if any(k in ctx for k in ["cezai şart", "ceza koşulu", "tazminat"]):
                label = "Cezai Şart"
                category = "PENALTY"
            elif any(k in ctx for k in ["depozito", "güvence"]):
                label = "Depozito"
                category = "MONEY"
            elif any(k in ctx for k in ["kira bedel", "aylık net kira", "aylık kira"]):
                label = "Aylık Kira"
                category = "MONEY"
            elif any(k in ctx for k in ["ücret", "maaş", "net", "brüt"]):
                label = "Aylık Ücret"
                category = "MONEY"
            else:
                label = "Tutar"
                category = "MONEY"

            key = f"{label}:{raw_val}"
            if key not in seen:
                seen.add(key)
                amounts.append({"label": label, "value": raw_val, "category": category})

        return amounts

    def _extract_durations(self, text: str) -> list[dict[str, str]]:
        durations: list[dict[str, str]] = []
        seen: set[str] = set()

        # Türkçe ekleri ('55 saattir', '400 saate', '4 (dört) ay') yakalayacak şekilde
        dur_pattern = re.compile(
            r"\b(\d+(?:[.,]\d+)?)\s*(?:\([^)]+\)\s*)?(yıl|ay|hafta|gün|saat)(?:[a-zçğıöşü]*)\b",
            re.IGNORECASE,
        )
        for m in dur_pattern.finditer(text):
            val = f"{m.group(1)} {m.group(2).lower()}"
            ctx = _tr_lower(text[max(0, m.start() - 95) : min(len(text), m.end() + 75)])

            if "iş gününde" in ctx or ("en geç" in ctx and "gün" in m.group(2).lower()):
                continue

            near_ctx = _tr_lower(text[max(0, m.start() - 35) : min(len(text), m.end() + 45)])
            if "deneme" in ctx:
                label = "Deneme Süresi"
            elif ("fazla çalışma" in near_ctx or "fazla mesai" in near_ctx or "yıllık" in near_ctx) and "saat" in m.group(2).lower():
                label = "Yıllık Fazla Mesai"
            elif "haftalık" in near_ctx and "saat" in m.group(2).lower():
                label = "Haftalık Çalışma Süresi"
            elif "rekabet" in ctx or "çalışamaz" in ctx:
                label = "Rekabet Yasağı Süresi"
            elif "izin" in ctx:
                label = "İzin Süresi"
            else:
                label = "Süre"

            key = f"{label}:{val}"
            if key not in seen:
                seen.add(key)
                durations.append({"label": label, "value": val})

        return durations

    def _extract_job_title(self, text: str) -> str | None:
        m = re.search(
            r"(?:[İi]şçi|[Çç]alışan)[^.\n]{0,20}?,\s*([A-ZÇĞİÖŞÜ][\wÇĞİÖŞÜçğıöşü\s/\-]{2,50}?)\s+unvanı\s+ile",
            text,
        )
        if m:
            return m.group(1).strip()
        m2 = re.search(r"(?im)^(?:görev|unvan|pozisyon)\s*[:\-]\s*([^\n.;]{3,50})", text)
        if m2:
            return m2.group(1).strip()
        return None

    # ------------------------------------------------------------------ #
    # 2. QUESTION ANSWERING (BERT QA + EKSİK MADDE / REGEX FALLBACK)     #
    # ------------------------------------------------------------------ #

    def answer_question(
        self,
        question: str,
        full_text: str,
        clauses: list[dict[str, Any]] | None = None,
        rule_report: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Türkçe BERT QA modeli (`savasy/bert-base-turkish-squad`) ile sözleşme
        metninden soruya yanıt ve güven skoru (`score`) üretir.
        """
        clauses = clauses if clauses is not None else split_into_clauses(full_text)
        q_clean = question.strip()
        q_lower = _tr_lower(q_clean)

        if not q_lower:
            return {
                "question": question,
                "answer": "Lütfen sözleşme hakkında bir soru yazın.",
                "score": 0.0,
                "confidence": 0.0,
                "badge_mode": "CONFIDENCE",
                "source_clause": None,
                "source_clause_id": None,
                "engine": self.engine_mode,
            }

        # 0. Analitik Rapor Sorgu Katmanı (BERT QA'dan önce rule_report verisini sorgular)
        if rule_report:
            analytics_answer = self._answer_report_analytics_question(
                q_clean, q_lower, rule_report
            )
            if analytics_answer is not None:
                return analytics_answer

        missing_answer = self._check_missing_topic_question(q_clean, q_lower, clauses)

        # 1. Öncelikli Motor: HuggingFace Türkçe BERT QA (`AutoModelForQuestionAnswering`)
        if self._qa_model is not None and self._qa_tokenizer is not None:
            bert_res = self._run_bert_qa(q_clean, full_text, clauses)
            if bert_res is not None:
                if missing_answer and bert_res["score"] < 0.45:
                    return missing_answer

                # "Tek taraflı mı?" gibi evet/hayır yorum sorusunda hukuki analizle yanıtla
                if "tek taraflı" in q_lower and any(k in q_lower for k in ["cezai şart", "ceza"]):
                    return self._fallback_qa(q_clean, q_lower, full_text, clauses)

                # Yalnızca yüksek güvenilirlikli (>= 0.35) BERT QA cevaplarını kabul et
                if bert_res["score"] >= 0.35:
                    return bert_res

        if missing_answer:
            return missing_answer

        # 2. Fallback: Yalnızca kesin hukuki konu eşleşmeleri; aksi halde net rehber mesajı
        return self._fallback_qa(q_clean, q_lower, full_text, clauses, rule_report=rule_report)

    def _compute_clause_risk_score(self, clause: dict[str, Any]) -> tuple[int, str]:
        """Tek bir maddenin bulgularına göre 0-100 arası risk puanı ve risk seviyesini hesaplar."""
        findings = clause.get("findings", [])
        if not findings:
            return 0, "GREEN"
        red_f = sum(1 for f in findings if f.get("level") == "RED")
        yellow_f = sum(1 for f in findings if f.get("level") == "YELLOW")
        if red_f > 0:
            return min(98, 79 + 6 * red_f + 2 * yellow_f), "RED"
        return min(55, 25 + 10 * yellow_f), "YELLOW"

    def _build_overall_risk_summary_answer(
        self, q_clean: str, rule_report: dict[str, Any]
    ) -> dict[str, Any]:
        """Genel mevzuat risk skoru ve madde dağılımı özet yanıtı üretir."""
        level_labels = {"RED": "Yüksek Risk", "YELLOW": "Orta Risk", "GREEN": "Uygun"}
        clause_analyses: list[dict[str, Any]] = rule_report.get("clause_analyses", [])
        summary: dict[str, Any] = rule_report.get("summary", {})
        missing_clauses: list[dict[str, Any]] = rule_report.get("missing_clauses", [])
        contradictions: list[dict[str, Any]] = rule_report.get("contradictions", [])

        score_val = int(rule_report.get("overall_risk_score", 0))
        lvl = str(rule_report.get("overall_risk_level", "GREEN"))
        red_c = summary.get("red_count", 0)
        yel_c = summary.get("yellow_count", 0)
        grn_c = summary.get("green_count", 0)
        miss_c = summary.get("missing_count", len(missing_clauses))
        conf_c = summary.get("contradiction_count", len(contradictions))
        total_c = summary.get("total_clauses", len(clause_analyses))

        top_red = next((c for c in clause_analyses if c.get("risk_level") == "RED"), None)
        return {
            "question": q_clean,
            "answer": (
                f"Genel mevzuat risk skoru {score_val}/100 ({level_labels.get(lvl, lvl)}). "
                f"İncelenen {total_c} maddeden {red_c} tanesi Yüksek Riskli, {yel_c} tanesi Orta Riskli, "
                f"{grn_c} tanesi Uygundur. Ayrıca {miss_c} eksik zorunlu bölüm ve {conf_c} maddeler arası çelişki tespit edilmiştir."
            ),
            "score": 0.99,
            "confidence": 0.99,
            "badge_mode": "RISK",
            "risk_score": score_val,
            "risk_level": lvl,
            "source_clause": top_red["title"] if top_red else "Genel Risk Özeti",
            "source_clause_id": int(top_red["clause_id"]) if top_red else None,
            "engine": "rule-analytics-qa",
        }

    def _answer_report_analytics_question(
        self, q_clean: str, q_lower: str, rule_report: dict[str, Any]
    ) -> dict[str, Any] | None:
        """
        Analitik Niyet Yönlendirici (Kesin Öncelik Sırası):
        1. Sıra — Sıralama / Listeleme
        2. Sıra — En Riskli / Değiştirilmesi Gereken Madde
        3. Sıra — En Güvenli / Düşük Riskli Madde
        4. Sıra — Genel Risk Skoru, Eksik Maddeler, Çelişkiler (ve Orta Risk)
        """
        clause_analyses: list[dict[str, Any]] = rule_report.get("clause_analyses", [])
        missing_clauses: list[dict[str, Any]] = rule_report.get("missing_clauses", [])
        contradictions: list[dict[str, Any]] = rule_report.get("contradictions", [])

        sort_keywords = (
            "sırala",
            "listele",
            "en riskliden",
            "en güvenliden",
            "büyükten küçüğe",
            "küçükten büyüğe",
            "azdan çoka",
            "çoktan aza",
        )

        # 1. SIRA — SIRALAMA / LİSTELEME
        if any(k in q_lower for k in sort_keywords):
            only_risky = "sadece riskli" in q_lower or (
                any(k in q_lower for k in ["riskli maddeler", "hangi maddeler riskli"])
                and "tüm maddeler" not in q_lower
            )

            pool = [
                cl
                for cl in clause_analyses
                if (not only_risky) or cl.get("risk_level") in {"RED", "YELLOW"}
            ]

            if not pool:
                return {
                    "question": q_clean,
                    "answer": "Sözleşmede listelenecek yüksek veya orta riskli madde bulunmamaktadır; tüm maddeler mevzuata uygundur.",
                    "score": 0.96,
                    "confidence": 0.96,
                    "badge_mode": "RISK",
                    "risk_score": 0,
                    "risk_level": "GREEN",
                    "source_clause": "Genel Risk Özeti",
                    "source_clause_id": None,
                    "engine": "rule-analytics-qa",
                }

            def rank_tuple(cl: dict[str, Any]) -> tuple[int, int, int]:
                c_score, c_lvl = self._compute_clause_risk_score(cl)
                lvl_rank = 2 if c_lvl == "RED" else (1 if c_lvl == "YELLOW" else 0)
                return (lvl_rank, c_score, len(cl.get("findings", [])))

            is_ascending = any(
                k in q_lower
                for k in ["en güvenliden", "küçükten büyüğe", "azdan çoka", "düşükten yükseğe"]
            )
            ordered = sorted(pool, key=rank_tuple, reverse=not is_ascending)

            first_item = ordered[0]
            first_score, first_level = self._compute_clause_risk_score(first_item)

            lines = []
            for idx, cl in enumerate(ordered, start=1):
                c_score, _ = self._compute_clause_risk_score(cl)
                f_count = len(cl.get("findings", []))
                status_txt = f"{f_count} bulgu" if f_count > 0 else "Uygun"
                lines.append(f"{idx}. {cl['title']} (%{c_score} Risk - {status_txt})")

            if only_risky and is_ascending:
                header = f"Yalnızca riskli maddeler ({len(ordered)} madde, düşükten yükseğe):"
            elif only_risky:
                header = f"Yalnızca riskli maddeler ({len(ordered)} madde, en riskliden en güvenliye):"
            elif is_ascending:
                header = "Maddelerin risk sıralaması (en güvenliden en riskliye):"
            else:
                header = "Maddelerin risk sıralaması (en riskliden en güvenliye):"

            return {
                "question": q_clean,
                "answer": header + "\n" + "\n".join(lines),
                "score": 0.98,
                "confidence": 0.98,
                "badge_mode": "RISK",
                "risk_score": first_score,
                "risk_level": first_level,
                "source_clause": first_item["title"],
                "source_clause_id": int(first_item["clause_id"]),
                "engine": "rule-analytics-qa",
            }

        # 2. SIRA — EN RİSKLİ / DEĞİŞTİRİLMESİ GEREKEN MADDE
        if any(
            k in q_lower
            for k in [
                "en yüksek risk",
                "en riskli",
                "en kritik",
                "en önemli",
                "değiştirilmesi gereken",
                "revize edilmesi gereken",
                "düzeltilmesi gereken",
                "öncelikli",
                "en tehlikeli",
                "en sorunlu",
                "kırmızı madde",
                "yüksek riskli madde",
                "hangi madde riskli",
                "riskli maddeler",
            ]
        ):
            risky_pool = [c for c in clause_analyses if c.get("risk_level") in {"RED", "YELLOW"}]
            if not risky_pool:
                return {
                    "question": q_clean,
                    "answer": "Sözleşmede değiştirilmesi gereken yüksek veya orta riskli bir madde tespit edilmedi; tüm maddeler mevzuata uygundur.",
                    "score": 0.95,
                    "confidence": 0.95,
                    "badge_mode": "RISK",
                    "risk_score": 0,
                    "risk_level": "GREEN",
                    "source_clause": "Genel Risk Özeti",
                    "source_clause_id": None,
                    "engine": "rule-analytics-qa",
                }

            def clause_priority_key(cl: dict[str, Any]) -> tuple[int, int, int]:
                lvl_rank = 2 if cl.get("risk_level") == "RED" else (1 if cl.get("risk_level") == "YELLOW" else 0)
                findings = cl.get("findings", [])
                red_f = sum(1 for f in findings if f.get("level") == "RED")
                return (lvl_rank, len(findings), red_f)

            ranked = sorted(risky_pool, key=clause_priority_key, reverse=True)
            top = ranked[0]
            top_findings = top.get("findings", [])
            top_risk_score, top_risk_level = self._compute_clause_risk_score(top)
            law_refs = list(
                dict.fromkeys(f.get("law_reference", "") for f in top_findings if f.get("law_reference"))
            )
            reasons = "; ".join(
                f"{f.get('title', '')} ({f.get('detected_value', '')})"
                for f in top_findings
            )
            suggestions = "; ".join(
                dict.fromkeys(f.get("suggestion", "") for f in top_findings if f.get("suggestion"))
            )
            revise_note = f" Revizyon önerisi: {suggestions}" if suggestions else ""

            other_red = [c["title"] for c in ranked[1:] if c.get("risk_level") == "RED"]
            others_note = (
                f" Diğer yüksek riskli maddeler: {', '.join(other_red)}."
                if other_red
                else ""
            )

            return {
                "question": q_clean,
                "answer": (
                    f"Öncelikli olarak değiştirilmesi gereken en yüksek riskli madde '{top['title']}' ({len(top_findings)} bulgu). "
                    f"Gerekçe: {reasons}. "
                    f"Kanun dayanakları: {', '.join(law_refs)}.{revise_note}{others_note}"
                ),
                "score": 0.98,
                "confidence": 0.98,
                "badge_mode": "RISK",
                "risk_score": top_risk_score,
                "risk_level": top_risk_level,
                "source_clause": top["title"],
                "source_clause_id": int(top["clause_id"]),
                "engine": "rule-analytics-qa",
            }

        # 3. SIRA — EN GÜVENLİ / DÜŞÜK RİSKLİ MADDE
        if any(
            k in q_lower
            for k in [
                "en az risk",
                "riski en az",
                "en düşük risk",
                "riski en düşük",
                "en güvenli",
                "risksiz",
                "sorunsuz",
                "yeşil madde",
                "güvenli madde",
                "uygun madde",
            ]
        ):
            green_clauses = [c for c in clause_analyses if c.get("risk_level") == "GREEN"]
            if green_clauses:
                first_g = green_clauses[0]
                others = [c["title"] for c in green_clauses[1:]]
                others_txt = (
                    f" Diğer mevzuata uygun (güvenli) maddeler: {', '.join(others)}."
                    if others
                    else ""
                )
                return {
                    "question": q_clean,
                    "answer": (
                        f"En düşük riskli (mevzuata uygun) madde '{first_g['title']}' olup herhangi bir yasal ihlal "
                        f"veya çelişki tespit edilmemiştir.{others_txt}"
                    ),
                    "score": 0.98,
                    "confidence": 0.98,
                    "badge_mode": "RISK",
                    "risk_score": 0,
                    "risk_level": "GREEN",
                    "source_clause": first_g["title"],
                    "source_clause_id": int(first_g["clause_id"]),
                    "engine": "rule-analytics-qa",
                }

            if clause_analyses:
                safest = min(
                    clause_analyses,
                    key=lambda cl: (
                        0 if cl.get("risk_level") == "GREEN" else (1 if cl.get("risk_level") == "YELLOW" else 2),
                        len(cl.get("findings", [])),
                    ),
                )
                s_score, s_level = self._compute_clause_risk_score(safest)
                return {
                    "question": q_clean,
                    "answer": (
                        f"Sözleşmede tamamen risksiz madde bulunmamaktadır; en az bulguya sahip madde "
                        f"'{safest['title']}' ({len(safest.get('findings', []))} bulgu)."
                    ),
                    "score": 0.95,
                    "confidence": 0.95,
                    "badge_mode": "RISK",
                    "risk_score": s_score,
                    "risk_level": s_level,
                    "source_clause": safest["title"],
                    "source_clause_id": int(safest["clause_id"]),
                    "engine": "rule-analytics-qa",
                }
            return None

        # 4. SIRA — GENEL RİSK SKORU, EKSİK MADDELER, ÇELİŞKİLER VE ORTA RİSK
        if any(k in q_lower for k in ["çelişki", "çelişen", "tutarsız", "uyumsuz", "çakışan", "çakışma"]):
            if not contradictions:
                return {
                    "question": q_clean,
                    "answer": "İncelenen sözleşmede maddeler arasında çapraz mantıksal çelişki tespit edilmedi.",
                    "score": 0.96,
                    "confidence": 0.96,
                    "badge_mode": "RISK",
                    "risk_score": 0,
                    "risk_level": "GREEN",
                    "source_clause": "Çapraz Çelişki Denetimi",
                    "source_clause_id": None,
                    "engine": "rule-analytics-qa",
                }

            lines = []
            for idx, cf in enumerate(contradictions, start=1):
                pair = " ↔ ".join(cf.get("clause_titles", []))
                lines.append(
                    f"{idx}. {cf['title']} ({pair} — {cf['law_reference']}): {cf['explanation']}"
                )
            first_cf = contradictions[0]
            first_cid = (first_cf.get("clause_ids") or [None])[0]
            first_ctitle = (first_cf.get("clause_titles") or ["Çapraz Çelişki Denetimi"])[0]
            has_red_cf = any(cf.get("level") == "RED" for cf in contradictions)
            cf_level = "RED" if has_red_cf else "YELLOW"
            cf_risk_score = (
                min(98, 70 + 15 * len(contradictions))
                if has_red_cf
                else min(55, 30 + 10 * len(contradictions))
            )
            return {
                "question": q_clean,
                "answer": f"Sözleşmede {len(contradictions)} adet maddeler arası çelişki tespit edildi:\n"
                + "\n".join(lines),
                "score": 0.98,
                "confidence": 0.98,
                "badge_mode": "RISK",
                "risk_score": cf_risk_score,
                "risk_level": cf_level,
                "source_clause": first_ctitle,
                "source_clause_id": int(first_cid) if first_cid is not None else None,
                "engine": "rule-analytics-qa",
            }

        if any(
            k in q_lower
            for k in ["eksik", "bulunmayan", "yer almayan", "eklenmesi gereken", "olmayan madde"]
        ):
            if not missing_clauses:
                return {
                    "question": q_clean,
                    "answer": "Sözleşmede zorunlu temel bölümlerin tamamı mevcuttur; eksik zorunlu madde tespit edilmedi.",
                    "score": 0.96,
                    "confidence": 0.96,
                    "badge_mode": "RISK",
                    "risk_score": 0,
                    "risk_level": "GREEN",
                    "source_clause": "Eksik Madde Denetimi",
                    "source_clause_id": None,
                    "engine": "rule-analytics-qa",
                }

            lines = [
                f"{idx}. {m['section']} ({m['law_reference']})"
                for idx, m in enumerate(missing_clauses, start=1)
            ]
            has_red_missing = any(m.get("level") == "RED" for m in missing_clauses)
            miss_level = "RED" if has_red_missing else "YELLOW"
            miss_risk_score = (
                min(95, 55 + 12 * len(missing_clauses))
                if has_red_missing
                else min(55, 20 + 8 * len(missing_clauses))
            )
            return {
                "question": q_clean,
                "answer": f"Sözleşmede {len(missing_clauses)} adet eksik zorunlu bölüm tespit edildi:\n"
                + "\n".join(lines),
                "score": 0.98,
                "confidence": 0.98,
                "badge_mode": "RISK",
                "risk_score": miss_risk_score,
                "risk_level": miss_level,
                "source_clause": "Eksik Madde Denetimi",
                "source_clause_id": None,
                "engine": "rule-analytics-qa",
            }

        if any(
            k in q_lower
            for k in [
                "risk skoru",
                "risk puanı",
                "kaç puan",
                "genel risk",
                "ne kadar riskli",
                "risk durumu",
                "sözleşme güvenli mi",
                "genel durum",
                "genel değerlendirme",
                "özet",
            ]
        ):
            return self._build_overall_risk_summary_answer(q_clean, rule_report)

        if any(k in q_lower for k in ["orta risk", "sarı madde", "uyarı veren madde"]):
            yellow_clauses = [
                c
                for c in clause_analyses
                if c.get("risk_level") == "YELLOW"
                or any(f.get("level") == "YELLOW" for f in c.get("findings", []))
            ]
            if not yellow_clauses:
                return {
                    "question": q_clean,
                    "answer": "Sözleşmede orta riskli (uyarı seviyesinde) madde bulunmamaktadır.",
                    "score": 0.95,
                    "confidence": 0.95,
                    "badge_mode": "RISK",
                    "risk_score": 0,
                    "risk_level": "GREEN",
                    "source_clause": "Genel Risk Özeti",
                    "source_clause_id": None,
                    "engine": "rule-analytics-qa",
                }
            first_y = yellow_clauses[0]
            items = ", ".join(c["title"] for c in yellow_clauses)
            y_score = min(55, 25 + 8 * len(yellow_clauses))
            return {
                "question": q_clean,
                "answer": f"Orta risk / uyarı bulgusu içeren maddeler ({len(yellow_clauses)} adet): {items}.",
                "score": 0.96,
                "confidence": 0.96,
                "badge_mode": "RISK",
                "risk_score": y_score,
                "risk_level": "YELLOW",
                "source_clause": first_y["title"],
                "source_clause_id": int(first_y["clause_id"]),
                "engine": "rule-analytics-qa",
            }

        return None

    def _predict_qa_span(self, question: str, context: str) -> tuple[str, float]:
        """Tek bir bağlam parçası üzerinde BERT QA çıkarımı yapar ve (cevap, skor) döndürür."""
        assert self._qa_tokenizer is not None and self._qa_model is not None and self._torch is not None
        torch = self._torch

        encoded = self._qa_tokenizer(
            question,
            context,
            return_tensors="pt",
            truncation="only_second",
            max_length=512,
            return_offsets_mapping=True,
        )
        offset_mapping = encoded.pop("offset_mapping")[0].tolist()
        sequence_ids = encoded.sequence_ids(0)

        with torch.no_grad():
            outputs = self._qa_model(**encoded)

        start_logits = outputs.start_logits[0].clone()
        end_logits = outputs.end_logits[0].clone()

        # Yalnızca context token'larını (sequence_id == 1) aday olarak değerlendir
        context_mask = [sid == 1 for sid in sequence_ids]
        for idx, is_ctx in enumerate(context_mask):
            if not is_ctx:
                start_logits[idx] = -1e9
                end_logits[idx] = -1e9

        start_probs = torch.softmax(start_logits, dim=-1)
        end_probs = torch.softmax(end_logits, dim=-1)

        best_score = 0.0
        best_span = (0, 0)
        max_answer_tokens = 30
        top_k = min(15, len(context_mask))

        top_starts = torch.topk(start_probs, k=top_k).indices.tolist()
        top_ends = torch.topk(end_probs, k=top_k).indices.tolist()

        for s_idx in top_starts:
            if not context_mask[s_idx]:
                continue
            for e_idx in top_ends:
                if not context_mask[e_idx]:
                    continue
                if e_idx < s_idx or (e_idx - s_idx + 1) > max_answer_tokens:
                    continue
                score = float(start_probs[s_idx].item() * end_probs[e_idx].item())
                if score > best_score:
                    best_score = score
                    best_span = (s_idx, e_idx)

        char_start = offset_mapping[best_span[0]][0]
        char_end = offset_mapping[best_span[1]][1]
        answer = context[char_start:char_end].strip(" .,:;\"'")
        return answer, round(best_score, 4)

    def _run_bert_qa(
        self, question: str, full_text: str, clauses: list[dict[str, Any]]
    ) -> dict[str, Any] | None:
        if self._qa_model is None or self._qa_tokenizer is None:
            return None

        try:
            if len(full_text) <= 2200:
                best_answer, best_score = self._predict_qa_span(question, full_text)
            else:
                best_answer = ""
                best_score = 0.0
                for c in clauses:
                    ctx = f"{c['title']}\n{c['content']}"
                    if len(ctx.strip()) < 15:
                        continue
                    ans, sc = self._predict_qa_span(question, ctx)
                    if sc > best_score and ans:
                        best_score = sc
                        best_answer = ans

            if not best_answer:
                return None

            source_clause, source_clause_id = self._locate_source_clause(best_answer, clauses)
            return {
                "question": question,
                "answer": best_answer,
                "score": best_score,
                "confidence": best_score,
                "badge_mode": "CONFIDENCE",
                "source_clause": source_clause,
                "source_clause_id": source_clause_id,
                "engine": self.QA_MODEL_NAME,
            }
        except Exception as exc:
            msg = f"BERT QA çalıştırılırken hata oluştu ({exc}). Fallback QA kullanılıyor."
            logger.warning(msg)
            print(f"[UYARI] {msg}", file=sys.stderr)
            return None

    def _locate_source_clause(
        self, answer_text: str, clauses: list[dict[str, Any]]
    ) -> tuple[str | None, int | None]:
        ans_low = _tr_lower(answer_text)
        for c in clauses:
            if ans_low in _tr_lower(f"{c['title']} {c['content']}"):
                return c["title"], int(c["clause_id"])
        return None, None

    def _check_missing_topic_question(
        self, q_clean: str, q_lower: str, clauses: list[dict[str, Any]]
    ) -> dict[str, Any] | None:
        if any(k in q_lower for k in ["fesih", "ihbar", "bildirim süre"]):
            clause = self._find_clause_by_keywords(
                clauses, ["ihbar süresi", "fesih bildirimi", "sözleşmenin feshi"]
            )
            if not clause:
                return {
                    "question": q_clean,
                    "answer": (
                        "Sözleşmede genel fesih ve ihbar bildirim süreleri maddesi yer almamaktadır (eksik madde). "
                        "4857 sayılı İş Kanunu m. 17 uyarınca kıdeme göre 2, 4, 6 ve 8 haftalık yasal bildirim süreleri uygulanır."
                    ),
                    "score": 0.92,
                    "confidence": 0.92,
                    "badge_mode": "CONFIDENCE",
                    "source_clause": "Eksik Madde Tespiti",
                    "source_clause_id": None,
                    "engine": "rule-assisted-qa",
                }

        if "yıllık izin" in q_lower or "izin kaç gün" in q_lower:
            clause = self._find_clause_by_keywords(clauses, ["yıllık izin", "ücretli izin"])
            if not clause:
                return {
                    "question": q_clean,
                    "answer": (
                        "Sözleşmede yıllık ücretli izin maddesi bulunmamaktadır (eksik madde). "
                        "4857 sayılı İş Kanunu m. 53 gereğince 1-5 yıl kıdemde en az 14 gün yıllık ücretli izin hakkı doğar."
                    ),
                    "score": 0.92,
                    "confidence": 0.92,
                    "badge_mode": "CONFIDENCE",
                    "source_clause": "Eksik Madde Tespiti",
                    "source_clause_id": None,
                    "engine": "rule-assisted-qa",
                }
        return None

    def _fallback_qa(
        self,
        question: str,
        q_lower: str,
        full_text: str,
        clauses: list[dict[str, Any]],
        rule_report: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Model kullanılamadığında veya hukuki yorum sorusu geldiğinde çalışan kural tabanlı QA."""
        entities = self.extract_entities(full_text, clauses)

        if any(k in q_lower for k in ["cezai şart", "ceza koşul"]):
            clause = self._find_clause_by_keywords(clauses, ["cezai şart", "ceza koşul"])
            if clause:
                penalties = [
                    m["value"] for m in entities["monetary_amounts"] if m["category"] == "PENALTY"
                ]
                amount_txt = f" ({', '.join(penalties)})" if penalties else ""
                c_low = _tr_lower(clause["content"])
                is_reciprocal = any(
                    k in c_low for k in ["karşılıklı", "her iki taraf", "işveren de"]
                )
                if "tek taraflı" in q_lower:
                    ans = (
                        f"Evet, cezai şart hükmü yalnızca işçi aleyhine tek taraflı düzenlenmiş görünmektedir{amount_txt}. "
                        "6098 sayılı TBK m. 420 uyarınca tek taraflı cezai şartlar geçersizlik riski taşır."
                        if not is_reciprocal
                        else f"Cezai şart maddesinde karşılıklılık ifadesi yer almaktadır{amount_txt}."
                    )
                else:
                    ans = penalties[0] if penalties else clause["content"]
                return {
                    "question": question,
                    "answer": ans,
                    "score": 0.90,
                    "confidence": 0.90,
                    "badge_mode": "CONFIDENCE",
                    "source_clause": clause["title"],
                    "source_clause_id": int(clause["clause_id"]),
                    "engine": "regex-fallback",
                }

        if any(k in q_lower for k in ["ücret", "maaş"]):
            wages = [m["value"] for m in entities["monetary_amounts"] if m["category"] == "MONEY"]
            clause = self._find_clause_by_keywords(clauses, ["net ücret", "brüt ücret", "maaş", "banka hesabına"])
            if wages or clause:
                return {
                    "question": question,
                    "answer": wages[0] if wages else clause["content"],
                    "score": 0.88,
                    "confidence": 0.88,
                    "badge_mode": "CONFIDENCE",
                    "source_clause": clause["title"] if clause else None,
                    "source_clause_id": int(clause["clause_id"]) if clause else None,
                    "engine": "regex-fallback",
                }

        if any(k in q_lower for k in ["tarih", "yürürlüğe"]):
            if entities["dates"]:
                clause = self._find_clause_by_keywords(
                    clauses, ["yürürlüğe", entities["dates"][0]["value"]]
                )
                return {
                    "question": question,
                    "answer": entities["dates"][0]["value"],
                    "score": 0.88,
                    "confidence": 0.88,
                    "badge_mode": "CONFIDENCE",
                    "source_clause": clause["title"] if clause else None,
                    "source_clause_id": int(clause["clause_id"]) if clause else None,
                    "engine": "regex-fallback",
                }

        if any(k in q_lower for k in ["taraf", "işveren", "işçi", "kiracı", "kiraya veren", "kimler"]):
            if entities["parties"]:
                summary = ", ".join(f"{p['role']}: {p['name']}" for p in entities["parties"])
                clause = clauses[0] if clauses else None
                return {
                    "question": question,
                    "answer": f"Tespit edilen sözleşme tarafları: {summary}.",
                    "score": 0.92,
                    "confidence": 0.92,
                    "badge_mode": "CONFIDENCE",
                    "source_clause": clause["title"] if clause else None,
                    "source_clause_id": int(clause["clause_id"]) if clause else None,
                    "engine": "regex-fallback",
                }

        if "deneme" in q_lower:
            clause = self._find_clause_by_keywords(clauses, ["deneme"])
            if clause:
                return {
                    "question": question,
                    "answer": clause["content"],
                    "score": 0.88,
                    "confidence": 0.88,
                    "badge_mode": "CONFIDENCE",
                    "source_clause": clause["title"],
                    "source_clause_id": int(clause["clause_id"]),
                    "engine": "regex-fallback",
                }

        if any(k in q_lower for k in ["çalışma süre", "kaç saat", "mesai"]):
            clause = self._find_clause_by_keywords(clauses, ["haftalık", "çalışma süre", "fazla çalışma", "fazla mesai"])
            if clause:
                return {
                    "question": question,
                    "answer": clause["content"],
                    "score": 0.88,
                    "confidence": 0.88,
                    "badge_mode": "CONFIDENCE",
                    "source_clause": clause["title"],
                    "source_clause_id": int(clause["clause_id"]),
                    "engine": "regex-fallback",
                }

        # Alakasız madde eşleştirmesi (%55 MADDE 1 tuzağı) yerine net rehber mesajı döndür
        return {
            "question": question,
            "answer": (
                "Bu soru sözleşme metninde doğrudan yer alan bir hükümle eşleşmedi. "
                "Ücret, deneme süresi, çalışma saatleri, taraflar veya risk/çelişki analizi hakkında soru sorabilirsiniz."
            ),
            "score": 0.0,
            "confidence": 0.0,
            "badge_mode": "CONFIDENCE",
            "source_clause": None,
            "source_clause_id": None,
            "engine": "guide-fallback",
        }

    def _find_clause_by_keywords(
        self, clauses: list[dict[str, Any]], keywords: list[str]
    ) -> dict[str, Any] | None:
        for clause in clauses:
            combined = _tr_lower(f"{clause['title']} {clause['content']}")
            if any(kw in combined for kw in keywords):
                return clause
        return None


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    sample_path = sys.argv[1] if len(sys.argv) > 1 else "data/raw/ornek_is_sozlesmesi.docx"
    print("=" * 72)
    print("HUKUKTA YZ - TÜRKÇE NLP KATMANI (NER + QA) TESTİ")
    print("=" * 72)
    print(f"Belge: {sample_path}")
    print("HuggingFace Türkçe BERT modelleri yükleniyor...\n")

    full_text = parse_document(sample_path)
    clauses = split_into_clauses(full_text)

    analyzer = TurkishLegalNLPAnalyzer(use_transformer=True)
    entities = analyzer.extract_entities(full_text, clauses)

    print(f"Aktif Motor : {entities['engine_mode']}")
    print(f"NER Modeli  : {entities['ner_model']}")
    print(f"QA Modeli   : {entities['qa_model']}")

    print("\n--- 1. VARLIK İSMİ TANIMA (NER) SONUÇLARI ---")
    print("Taraflar:")
    for p in entities["parties"]:
        print(
            f"  - [{p['entity_type']}] {p['role']}: {p['name']} "
            f"(kaynak: {p['source']}, skor: {p['score']})"
        )

    if entities["job_title"]:
        print(f"Görev/Unvan : {entities['job_title']}")

    print("Tarihler:")
    for d in entities["dates"]:
        print(f"  - {d['label']}: {d['value']}")

    print("Parasal Tutarlar:")
    for m in entities["monetary_amounts"]:
        print(f"  - {m['label']}: {m['value']}")

    print("Süre İfadeleri:")
    for dur in entities["durations"]:
        print(f"  - {dur['label']}: {dur['value']}")

    if entities["bert_raw_entities"]:
        print("Ham BERT NER Tespitleri (ORG/PER):")
        for raw in entities["bert_raw_entities"]:
            print(f"  - [{raw['entity_group']}] {raw['text']} (skor: {raw['score']})")

    print("\n--- 2. TÜRKÇE SORU-CEVAP (QA) TESTLERİ ---")
    sample_questions = [
        "İşçinin aylık net ücreti ne kadardır?",
        "Cezai şart bedeli ne kadardır?",
        "Sözleşme hangi tarihte yürürlüğe girer?",
    ]
    for idx, q in enumerate(sample_questions, start=1):
        qa_res = analyzer.answer_question(q, full_text, clauses)
        print(f"\n  Soru {idx}: {qa_res['question']}")
        print(f"  Cevap : {qa_res['answer']}")
        print(
            f"  Skor  : {qa_res['score']} | Kaynak: {qa_res['source_clause']} | Motor: {qa_res['engine']}"
        )

    print("\n" + "=" * 72)
