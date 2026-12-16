from pathlib import Path
import sys

import pytest

# Proje kök dizinini import yoluna ekle
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.exporter import generate_pdf_report, generate_revised_docx
from backend.nlp_analyzer import TurkishLegalNLPAnalyzer
from backend.parser import parse_document, split_into_clauses
from backend.rule_engine import ContractRuleEngine, analyze_contract_file


RAW_DIR = ROOT_DIR / "data" / "raw"
SAMPLE_IS = RAW_DIR / "ornek_is_sozlesmesi.docx"
SAMPLE_KIRA = RAW_DIR / "ornek_kira_sozlesmesi.docx"
SAMPLE_NDA = RAW_DIR / "ornek_gizlilik_sozlesmesi.docx"


def test_parser_reads_all_three_sample_contracts():
    for sample in (SAMPLE_IS, SAMPLE_KIRA, SAMPLE_NDA):
        assert sample.exists(), f"Örnek sözleşme bulunamadı: {sample}"
        text = parse_document(str(sample))
        clauses = split_into_clauses(text)
        assert len(clauses) == 6
        assert all(c["title"] and c["content"] for c in clauses)


def test_parser_handles_numbered_and_dashed_clause_formats():
    raw_text = """BELİRSİZ SÜRELİ İŞ SÖZLEŞMESİ
1. TARAFLAR
İşveren: Test A.Ş.
2- SÖZLEŞMENİN KONUSU
Yazılım geliştirme görevi.
3) DENEME SÜRESİ
Deneme süresi 2 aydır.
Madde 4- ÇALIŞMA SÜRESİ
Haftalık 45 saattir.
14. CEZAİ ŞART
Cezai şart 50.000 TL olarak belirlenmiştir.
15. DİĞER KOŞULLAR
7036 sayılı İş Mahkemeleri Kanunu uygulanır."""
    clauses = split_into_clauses(raw_text)
    assert len(clauses) == 6
    assert clauses[0]["title"] == "1. TARAFLAR"
    assert clauses[4]["title"] == "14. CEZAİ ŞART"
    assert clauses[5]["title"] == "15. DİĞER KOŞULLAR"


def test_rule_engine_employment_violations_and_missing():
    result = analyze_contract_file(str(SAMPLE_IS), contract_type="is")
    assert result["contract_type"] == "is"
    assert result["overall_risk_level"] == "RED"
    assert result["overall_risk_score"] >= 80

    all_rule_ids = {
        f["rule_id"]
        for cl in result["clause_analyses"]
        for f in cl["findings"]
    }
    assert "PROBATION_MAX_DURATION" in all_rule_ids
    assert "WEEKLY_HOURS_EXCEEDED" in all_rule_ids
    assert "OVERTIME_ANNUAL_LIMIT_EXCEEDED" in all_rule_ids
    assert "NON_COMPETE_MAX_DURATION" in all_rule_ids
    assert "NON_COMPETE_OVERBROAD_GEOGRAPHY" in all_rule_ids

    missing_sections = {m["section"] for m in result["missing_clauses"]}
    assert "YILLIK ÜCRETLİ İZİN" in missing_sections
    assert "FESİH VE BİLDİRİM SÜRELERİ" in missing_sections
    assert "YETKİLİ MAHKEME VE UYUŞMAZLIK" in missing_sections
    assert "KİŞİSEL VERİLERİN KORUNMASI (KVKK)" in missing_sections


def test_rule_engine_kira_violations_and_jurisdiction_contradiction():
    result = analyze_contract_file(str(SAMPLE_KIRA), contract_type="kira")
    assert result["contract_type"] == "kira"
    assert result["overall_risk_level"] == "RED"

    all_rule_ids = {
        f["rule_id"]
        for cl in result["clause_analyses"]
        for f in cl["findings"]
    }
    assert "RENT_INCREASE_OVER_TUFE" in all_rule_ids
    assert "DEPOSIT_MAX_3_MONTHS" in all_rule_ids
    assert "ARBITRARY_EVICTION_CLAUSE" in all_rule_ids
    assert "RENT_ACCELERATION_INVALID" in all_rule_ids

    conflict_ids = {c["rule_id"] for c in result["contradictions"]}
    assert "CONFLICT_JURISDICTION" in conflict_ids


def test_rule_engine_nda_violations_and_duration_contradiction():
    result = analyze_contract_file(str(SAMPLE_NDA), contract_type="nda")
    assert result["contract_type"] == "nda"
    assert result["overall_risk_level"] == "RED"

    all_rule_ids = {
        f["rule_id"]
        for cl in result["clause_analyses"]
        for f in cl["findings"]
    }
    assert "NDA_INDEFINITE_DURATION" in all_rule_ids
    assert "NDA_UNILATERAL_HEAVY_PENALTY" in all_rule_ids

    conflict_ids = {c["rule_id"] for c in result["contradictions"]}
    assert "CONFLICT_DURATION_INFINITY" in conflict_ids

    missing_sections = {m["section"] for m in result["missing_clauses"]}
    assert "GİZLİ BİLGİNİN İSTİSNALARI" in missing_sections


def test_rule_engine_cross_clause_term_and_overtime_contradictions():
    engine = ContractRuleEngine()
    clauses = [
        {"clause_id": 1, "title": "MADDE 1 - SÜRE", "content": "İşbu sözleşme belirsiz süreli olarak düzenlenmiştir."},
        {"clause_id": 2, "title": "MADDE 2 - SONA ERME", "content": "Sözleşme 1 yıl sonunda kendiliğinden sona erer."},
        {"clause_id": 3, "title": "MADDE 3 - MESAİ", "content": "Fazla çalışma bedelleri aylık ücrete dahildir."},
        {"clause_id": 4, "title": "MADDE 4 - EK ÖDEME", "content": "Fazla mesai saatlik %50 zamlı ödenir."},
        {"clause_id": 5, "title": "MADDE 5 - YETKİ", "content": "5521 sayılı İş Mahkemeleri Kanunu uygulanır."},
    ]
    res = engine.analyze_clauses(clauses, contract_type="is")
    conflict_ids = {c["rule_id"] for c in res["contradictions"]}
    assert "CONFLICT_CONTRACT_TERM" in conflict_ids
    assert "CONFLICT_OVERTIME_PAYMENT" in conflict_ids

    m5_findings = {f["rule_id"] for f in res["clause_analyses"][4]["findings"]}
    assert "OUTDATED_LAW_5521" in m5_findings
    assert "7036 sayılı İş Mahkemeleri Kanunu" in res["clause_analyses"][4]["revised_content"]


def test_rule_engine_kvkk_sensitive_data_check():
    engine = ContractRuleEngine()
    clauses = [
        {
            "clause_id": 1,
            "title": "MADDE 1 - VERİ İŞLEME",
            "content": "İşçinin parmak izi ve sağlık verisi toplanır, kişisel veriler sınırsız paylaşılabilir.",
        }
    ]
    res = engine.analyze_clauses(clauses, contract_type="is")
    rule_ids = {f["rule_id"] for f in res["clause_analyses"][0]["findings"]}
    assert "KVKK_UNRESTRICTED_DATA_TRANSFER" in rule_ids
    assert "KVKK_SENSITIVE_DATA_NO_CONSENT" in rule_ids


def test_nlp_ner_extraction_and_legal_blacklist():
    nlp = TurkishLegalNLPAnalyzer(use_transformer=False)
    text = parse_document(str(SAMPLE_IS))
    clauses = split_into_clauses(text)
    entities = nlp.extract_entities(text, clauses)

    party_names = [p["name"] for p in entities["parties"]]
    assert "ABC Teknoloji A.Ş." in party_names
    assert "Ahmet Yılmaz" in party_names
    assert entities["job_title"] == "Yazılım Geliştirme Uzmanı"

    # Kara liste doğrulaması: kanun, yönetmelik, bayram, telafi gibi ifadeler taraf olamaz
    for forbidden in (
        "ULUSAL BAYRAM",
        "TELAFİ",
        "GENEL TATİL",
        "İŞ KANUNU",
        "5521 sayılı İş Mahkemeleri Kanunu",
        "Yıllık Ücretli İzin Yönetmeliği",
        "hafta",
    ):
        assert not nlp._is_valid_party_entity(forbidden, "ORG")


def test_nlp_qa_returns_answer_and_source_clause_id():
    nlp = TurkishLegalNLPAnalyzer(use_transformer=False)
    text = parse_document(str(SAMPLE_IS))
    clauses = split_into_clauses(text)

    qa_wage = nlp.answer_question("İşçinin aylık net ücreti ne kadardır?", text, clauses)
    assert "45.000 TL" in qa_wage["answer"]
    assert qa_wage["source_clause_id"] == 5
    assert qa_wage["badge_mode"] == "CONFIDENCE"

    qa_penalty = nlp.answer_question("Cezai şart tek taraflı mı?", text, clauses)
    assert "tek taraflı" in qa_penalty["answer"].lower()
    assert qa_penalty["source_clause_id"] == 6
    assert qa_penalty["badge_mode"] == "CONFIDENCE"


def test_nlp_qa_analytics_questions_use_rule_report():
    nlp = TurkishLegalNLPAnalyzer(use_transformer=False)
    text = parse_document(str(SAMPLE_IS))
    clauses = split_into_clauses(text)
    rule_res = ContractRuleEngine().analyze_clauses(clauses, contract_type="is")

    q_top = nlp.answer_question("en yüksek riskli madde hangisi", text, clauses, rule_report=rule_res)
    assert q_top["source_clause_id"] == 6
    assert q_top["badge_mode"] == "RISK"
    assert q_top["risk_level"] == "RED"
    assert q_top["risk_score"] == 95
    assert "4857" in q_top["answer"] or "6098" in q_top["answer"]

    q_score = nlp.answer_question("risk skoru kaç", text, clauses, rule_report=rule_res)
    assert f"{rule_res['overall_risk_score']}/100" in q_score["answer"]
    assert q_score["badge_mode"] == "RISK"
    assert q_score["risk_score"] == rule_res["overall_risk_score"]
    assert q_score["risk_level"] == rule_res["overall_risk_level"]

    q_missing = nlp.answer_question("eksik maddeler hangileri", text, clauses, rule_report=rule_res)
    assert "YILLIK ÜCRETLİ İZİN" in q_missing["answer"]
    assert q_missing["badge_mode"] == "RISK"

    q_conflict = nlp.answer_question("çelişki var mı", text, clauses, rule_report=rule_res)
    assert "orantısız" in q_conflict["answer"].lower() or "çelişki" in q_conflict["answer"].lower()
    assert q_conflict["source_clause_id"] is not None
    assert q_conflict["badge_mode"] == "RISK"

    # En düşük riskli / güvenli madde niyeti
    q_safe = nlp.answer_question("riski en az olan madde hangisi", text, clauses, rule_report=rule_res)
    assert q_safe["badge_mode"] == "RISK"
    assert q_safe["risk_level"] == "GREEN"
    assert q_safe["risk_score"] == 0
    assert q_safe["source_clause_id"] in {1, 2}

    # Değiştirilmesi gereken öncelikli madde niyeti
    q_revise = nlp.answer_question("öncelikli değiştirilmesi gereken madde hangisi", text, clauses, rule_report=rule_res)
    assert q_revise["badge_mode"] == "RISK"
    assert q_revise["risk_level"] == "RED"
    assert 85 <= q_revise["risk_score"] <= 98
    assert q_revise["source_clause_id"] == 6
    assert "Revizyon önerisi" in q_revise["answer"]

    # Alakasız soru asla %55 Güven MADDE 1 fallback'ine düşmemeli, rehber mesajı döndürmeli
    q_irrelevant = nlp.answer_question("bu belgede hava durumu nasıl", text, clauses, rule_report=rule_res)
    assert q_irrelevant["badge_mode"] == "CONFIDENCE"
    assert q_irrelevant["source_clause"] is None
    assert q_irrelevant["confidence"] == 0.0
    assert "doğrudan yer alan bir hükümle eşleşmedi" in q_irrelevant["answer"]

    # Sıralama: en riskliden en güvenliye (tüm maddeler azalan)
    q_sort_desc = nlp.answer_question("maddeleri en riskliden en güvenliye sırala", text, clauses, rule_report=rule_res)
    assert q_sort_desc["badge_mode"] == "RISK"
    assert q_sort_desc["risk_level"] == "RED"
    assert q_sort_desc["source_clause_id"] == 6
    lines_desc = q_sort_desc["answer"].splitlines()
    assert lines_desc[1].startswith("1. MADDE 6")
    assert len(lines_desc) == 7  # 1 başlık + 6 madde

    # Sıralama: en güvenliden en riskliye (artan -> ilk sıradaki madde GREEN)
    q_sort_asc = nlp.answer_question("en güvenliden en riskliye sırala", text, clauses, rule_report=rule_res)
    assert q_sort_asc["badge_mode"] == "RISK"
    assert q_sort_asc["risk_level"] == "GREEN"
    assert q_sort_asc["source_clause_id"] in {1, 2}
    lines_asc = q_sort_asc["answer"].splitlines()
    assert "%0 Risk" in lines_asc[1]

    # Sadece riskli maddeleri en riskliden en güvenliye sırala (GREEN hariç!)
    q_only_risky = nlp.answer_question(
        "Sadece riskli maddeleri en riskliden en güvenliye sırala.",
        text,
        clauses,
        rule_report=rule_res,
    )
    assert q_only_risky["badge_mode"] == "RISK"
    assert q_only_risky["risk_level"] == "RED"
    assert q_only_risky["source_clause_id"] == 6
    assert "MADDE 1 - TARAFLAR" not in q_only_risky["answer"]
    assert "MADDE 2" not in q_only_risky["answer"]
    assert "MADDE 6" in q_only_risky["answer"]


def test_exporters_produce_valid_pdf_and_revised_docx():
    text = parse_document(str(SAMPLE_IS))
    clauses = split_into_clauses(text)
    rule_res = ContractRuleEngine().analyze_clauses(clauses, contract_type="is")
    nlp_res = TurkishLegalNLPAnalyzer(use_transformer=False).extract_entities(text, clauses)

    report = {
        "analysis_id": "test0001",
        "file_name": SAMPLE_IS.name,
        "document_title": "BELİRSİZ SÜRELİ İŞ SÖZLEŞMESİ",
        "analyzed_at": "07.12.2026 18:00",
        **rule_res,
        "summary": {**rule_res["summary"], "party_count": nlp_res["party_count"]},
        "nlp_entities": nlp_res,
    }

    pdf_bytes = generate_pdf_report(report)
    assert pdf_bytes[:4] == b"%PDF"
    assert len(pdf_bytes) > 5000

    docx_bytes = generate_revised_docx(report)
    assert docx_bytes[:2] == b"PK"
    assert len(docx_bytes) > 5000


def test_domain_validation_rejects_non_contract_documents():
    engine = ContractRuleEngine()

    recipe_clauses = [
        {
            "clause_id": 1,
            "title": "Genel Metin",
            "content": "2 su bardağı un, 1 su bardağı süt ve 2 yumurtayı çırpın. 180 derece fırında 25 dakika pişirin.",
        }
    ]
    with pytest.raises(ValueError, match="geçerli bir hukuki sözleşme"):
        engine.analyze_clauses(recipe_clauses, contract_type="is")

    handbook_clauses = [
        {
            "clause_id": 1,
            "title": "1. YAZILIM KONULARI",
            "content": "Madde gereğince fakülte staj defteri bölüm başkanlığına teslim edilir ve imza alınır.",
        }
    ]
    with pytest.raises(ValueError, match="geçerli bir hukuki sözleşme"):
        engine.analyze_clauses(handbook_clauses, contract_type="auto")


def test_first_page_header_auto_detects_kira_and_satis():
    engine = ContractRuleEngine()

    kira_full_text = """KİRA SÖZLEŞMESİ
Kiralayan: Mehmet Demir
Kiracı: Ayşe Kaya
Kiralanan: Ankara Çankaya mesken dairesi
1. KİRA BEDELİ
Kira bedelleri her ayın beşinci günü akşamına kadar kiralayanın banka hesabına ödenir.
2. ÖZEL KOŞULLAR
Kiralanan alt kiraya verilemez. İşbu kira sözleşmesinde yer almayan hususlarda 6098 sayılı Borçlar Kanunu hükümleri geçerlidir."""
    kira_clauses = split_into_clauses(kira_full_text)

    # Hem 'auto' ile hem yanlışlıkla 'is' gönderilse bile ilk sayfa başlığından 'kira' algılanmalı
    res_auto = engine.analyze_clauses(kira_clauses, contract_type="auto", full_text=kira_full_text)
    assert res_auto["contract_type"] == "kira"
    assert res_auto["contract_type_label"] == "Kira Sözleşmesi"

    res_override = engine.analyze_clauses(kira_clauses, contract_type="is", full_text=kira_full_text)
    assert res_override["contract_type"] == "kira"

    satis_full_text = """TAŞINIR SATIŞ SÖZLEŞMESİ
MADDE 1 - TARAFLAR
Satıcı: Beta Makine A.Ş. ile Alıcı: Gama Sanayi Ltd. Şti. arasında akdedilmiştir.
MADDE 2 - SATIŞ BEDELİ VE AYIP
Toplam satış bedeli 500.000 TL olup, satıcı hiçbir ayıptan sorumlu değildir ve ödenen tutarlar hiçbir şekilde iade edilmez."""
    satis_clauses = split_into_clauses(satis_full_text)
    res_satis = engine.analyze_clauses(satis_clauses, contract_type="auto", full_text=satis_full_text)
    assert res_satis["contract_type"] == "satis"
    assert res_satis["contract_type_label"] == "Satış Sözleşmesi"
    satis_rule_ids = {
        f["rule_id"]
        for cl in res_satis["clause_analyses"]
        for f in cl["findings"]
    }
    assert "SALES_DEFECT_WAIVER_INVALID" in satis_rule_ids
    assert "SALES_UNFAIR_FORFEITURE_OR_TERMINATION" in satis_rule_ids
