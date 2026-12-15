import { useEffect, useState } from "react";
import {
  QUICK_QUESTIONS_BY_TYPE,
  RISK_LABELS,
  getClauseDisplayNumber,
} from "../api/client";

function FindingBox({ finding }) {
  return (
    <div className={`finding-box ${finding.level}`}>
      <div className="finding-title">{finding.title}</div>
      <div className="finding-law">{finding.law_reference}</div>
      <div className="finding-meta">
        <span>
          <strong>Tespit:</strong> {finding.detected_value}
        </span>
        <span>
          <strong>Sınır:</strong> {finding.legal_limit}
        </span>
      </div>
      <p className="finding-desc">{finding.explanation}</p>
      <div className="finding-suggestion">
        <strong>Öneri:</strong> {finding.suggestion}
      </div>
    </div>
  );
}

function ClauseBanner({ clause, onJump }) {
  const clauseNo = getClauseDisplayNumber(clause);
  return (
    <div className="selected-clause-banner">
      <div className="selected-clause-info">
        <span className="selected-clause-no">Madde {clauseNo}</span>
        <span className="selected-clause-title">{clause.title}</span>
      </div>
      <button
        type="button"
        className="clause-jump-btn"
        onClick={() => onJump(clause.clause_id, true)}
        title="Sol listede bu maddeye odaklan"
      >
        ↗ Maddeye Git
      </button>
    </div>
  );
}

export default function FindingsPanel({
  report,
  selectedClauseId,
  findingsMode,
  onFindingsModeChange,
  onFocusClause,
  miniQaState,
  onAskMiniQa,
  onExportDocx,
  onExportPdf,
}) {
  const [questionInput, setQuestionInput] = useState("");
  const [miniThinkingText, setMiniThinkingText] = useState(
    "Sözleşme maddeleri ve mevzuat kuralları taranıyor..."
  );

  useEffect(() => {
    if (!miniQaState.loading) return;
    setMiniThinkingText("Sözleşme maddeleri ve mevzuat kuralları taranıyor...");
    const timer = setTimeout(() => {
      setMiniThinkingText("Hukuki bulgular değerlendiriliyor...");
    }, 400);
    return () => clearTimeout(timer);
  }, [miniQaState.loading]);
  const clauses = report?.clause_analyses || [];
  const contradictions = report?.contradictions || [];
  const missingClauses = report?.missing_clauses || [];
  const nerTags = report?.nlp_entities?.ner_tags || [];
  const ctype = report?.contract_type || "is";
  const quickQuestions = (
    QUICK_QUESTIONS_BY_TYPE[ctype] || QUICK_QUESTIONS_BY_TYPE.is
  ).slice(0, 3);

  let redCount = 0;
  let yellowCount = 0;
  clauses.forEach((cl) => {
    (cl.findings || []).forEach((f) => {
      if (f.level === "RED") redCount += 1;
      else if (f.level === "YELLOW") yellowCount += 1;
    });
  });

  const renderRiskSection = () => {
    if (!report) {
      return {
        badgeText: "--",
        badgeClass: "risk-pill neutral",
        body: (
          <div className="finding-box">
            <p className="finding-desc">İnceleme sonucu bekleniyor.</p>
          </div>
        ),
      };
    }

    if (findingsMode === "RED" || findingsMode === "YELLOW") {
      const grouped = clauses
        .map((cl) => ({
          clause: cl,
          matched: (cl.findings || []).filter((f) => f.level === findingsMode),
        }))
        .filter((g) => g.matched.length > 0);

      const total = grouped.reduce((acc, g) => acc + g.matched.length, 0);
      return {
        badgeText: `${RISK_LABELS[findingsMode]} (${total})`,
        badgeClass: `risk-pill ${findingsMode}`,
        body: grouped.length ? (
          grouped.map((g) => (
            <div key={g.clause.clause_id} className="clause-findings-group">
              <ClauseBanner clause={g.clause} onJump={onFocusClause} />
              {g.matched.map((f, idx) => (
                <FindingBox key={`${f.rule_id}-${idx}`} finding={f} />
              ))}
            </div>
          ))
        ) : (
          <div className="finding-box GREEN">
            <p className="finding-desc">
              Bu sözleşmede <strong>{RISK_LABELS[findingsMode]}</strong>{" "}
              seviyesinde bulgu tespit edilmedi.
            </p>
          </div>
        ),
      };
    }

    const clause = clauses.find((c) => c.clause_id === selectedClauseId);
    if (!clause) {
      return {
        badgeText: "--",
        badgeClass: "risk-pill neutral",
        body: (
          <div className="finding-box">
            <p className="finding-desc">İncelemek için soldan bir madde seçin.</p>
          </div>
        ),
      };
    }

    return {
      badgeText: RISK_LABELS[clause.risk_level] || clause.risk_level,
      badgeClass: `risk-pill ${clause.risk_level}`,
      body: (
        <>
          <ClauseBanner clause={clause} onJump={onFocusClause} />
          {!clause.findings?.length ? (
            <div className="finding-box GREEN">
              <p className="finding-desc">
                Bu maddede ilgili mevzuat ({report.applicable_legislation || ""})
                kapsamında yasal ihlal veya çelişki tespit edilmedi.
              </p>
            </div>
          ) : (
            clause.findings.map((f, idx) => (
              <FindingBox key={`${f.rule_id}-${idx}`} finding={f} />
            ))
          )}
        </>
      ),
    };
  };

  const riskSection = renderRiskSection();

  const handleMiniSubmit = (e) => {
    e.preventDefault();
    if (!questionInput.trim()) return;
    onAskMiniQa(questionInput.trim());
    setQuestionInput("");
  };

  return (
    <aside className="card findings-panel">
      <div className="panel-header">
        <h2>Hukuki İnceleme Notları</h2>
      </div>

      {/* 1. Mevzuat Denetimi */}
      <div className="side-block">
        <div className="side-block-head">
          <h3>Mevzuat Denetimi</h3>
          <span className={riskSection.badgeClass}>{riskSection.badgeText}</span>
        </div>

        <div
          className="findings-mode-tabs"
          role="tablist"
          aria-label="Risk seviyesi görünümü"
        >
          <button
            type="button"
            className={`findings-tab tab-red ${findingsMode === "RED" ? "active" : ""}`}
            onClick={() => onFindingsModeChange("RED")}
          >
            <span className="tab-dot red" />
            <span>Yüksek Risk</span>
            <span className="tab-count tabular">{redCount}</span>
          </button>
          <button
            type="button"
            className={`findings-tab tab-yellow ${findingsMode === "YELLOW" ? "active" : ""}`}
            onClick={() => onFindingsModeChange("YELLOW")}
          >
            <span className="tab-dot yellow" />
            <span>Orta Risk</span>
            <span className="tab-count tabular">{yellowCount}</span>
          </button>
          <button
            type="button"
            className={`findings-tab tab-selected ${findingsMode === "SELECTED" ? "active" : ""}`}
            onClick={() => onFindingsModeChange("SELECTED")}
          >
            <span>Seçili Madde</span>
          </button>
        </div>

        <div className="detail-container">{riskSection.body}</div>
      </div>

      {/* 2. Maddeler Arası Çelişkiler */}
      {contradictions.length > 0 && (
        <div className="side-block">
          <div className="side-block-head">
            <h3>Maddeler Arası Çelişkiler</h3>
            <span className="count-pill red tabular">{contradictions.length}</span>
          </div>
          <div className="missing-list">
            {contradictions.map((c, idx) => (
              <div key={`${c.rule_id}-${idx}`} className={`conflict-item ${c.level}`}>
                <div className="missing-item-head">
                  <span className="missing-item-title">{c.title}</span>
                  <span className={`risk-pill ${c.level}`}>
                    {RISK_LABELS[c.level] || c.level}
                  </span>
                </div>
                <div className="missing-item-law">{c.law_reference}</div>
                <p className="missing-item-desc">{c.explanation}</p>
                <div className="conflict-links">
                  {(c.clause_ids || []).map((cid, cIdx) => (
                    <button
                      key={cid}
                      type="button"
                      className="clause-jump-btn"
                      onClick={() => onFocusClause(cid, false)}
                    >
                      ↗ {(c.clause_titles || [])[cIdx] || `Madde ${cid}`}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 3. Eksik Zorunlu Bölümler */}
      <div className="side-block">
        <div className="side-block-head">
          <h3>Eksik Zorunlu Bölümler</h3>
          <span className="count-pill tabular">{missingClauses.length}</span>
        </div>
        <div className="missing-list">
          {!missingClauses.length ? (
            <div className="finding-box GREEN">
              <p className="finding-desc">
                Zorunlu temel sözleşme bölümlerinin tamamı mevcut.
              </p>
            </div>
          ) : (
            missingClauses.map((m, idx) => (
              <div key={`${m.section}-${idx}`} className="missing-item">
                <div className="missing-item-head">
                  <span className="missing-item-title">{m.section}</span>
                  <span className={`risk-pill ${m.level}`}>
                    {m.level === "RED" ? "Kritik Eksik" : "Eksik"}
                  </span>
                </div>
                <div className="missing-item-law">{m.law_reference}</div>
                <p className="missing-item-desc">{m.suggestion}</p>
              </div>
            ))
          )}
        </div>
      </div>

      {/* 4. Sözleşme Özeti ve Taraflar */}
      <div className="side-block">
        <div className="side-block-head">
          <h3>Sözleşme Özeti ve Taraflar</h3>
        </div>
        {!nerTags.length ? (
          <span className="kpi-sub">Varlık tespit edilmedi.</span>
        ) : (
          <div className="ner-list">
            {nerTags.map((t, idx) => (
              <div key={`${t.label}-${idx}`} className="ner-tag">
                <span className="ner-tag-label">{t.label}</span>
                <span className="ner-tag-val">{t.value}</span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 5. Metin İçi Sorgulama */}
      <div className="side-block">
        <div className="side-block-head">
          <h3>Metin İçi Sorgulama</h3>
        </div>
        <form className="mini-qa-form" onSubmit={handleMiniSubmit}>
          <input
            type="text"
            value={questionInput}
            onChange={(e) => setQuestionInput(e.target.value)}
            placeholder="Örn: Cezai şart bedeli ne kadardır?"
            autoComplete="off"
            disabled={miniQaState.loading}
          />
          <button
            type="submit"
            className="btn btn-primary btn-sm"
            disabled={miniQaState.loading}
          >
            {miniQaState.loading ? "İnceleniyor..." : "Sorgula"}
          </button>
        </form>
        <div className="quick-questions">
          {quickQuestions.map((q) => (
            <button
              key={q}
              type="button"
              className="quick-q"
              disabled={miniQaState.loading}
              onClick={() => onAskMiniQa(q)}
            >
              {q}
            </button>
          ))}
        </div>

        {(miniQaState.loading || miniQaState.data || miniQaState.error) && (
          <div className="qa-answer-box">
            {miniQaState.loading ? (
              <div className="thinking-row" role="status" aria-live="polite">
                <span className="thinking-dots" aria-hidden="true">
                  <span />
                  <span />
                  <span />
                </span>
                <span className="thinking-text">{miniThinkingText}</span>
              </div>
            ) : miniQaState.error ? (
              <span>Hata: {miniQaState.error}</span>
            ) : (
              <>
                <div>{miniQaState.data.answer}</div>
                <div className="qa-meta-row">
                  <div className="qa-meta-left">
                    {miniQaState.data.source_clause && (
                      <span className="qa-source">
                        Kaynak: {miniQaState.data.source_clause}
                      </span>
                    )}
                    {miniQaState.data.badge_mode === "RISK" ? (
                      <span
                        className={`qa-risk-pill ${miniQaState.data.risk_level || "RED"}`}
                      >
                        %{miniQaState.data.risk_score ?? 0} Risk
                      </span>
                    ) : (
                      Math.round(
                        Number(
                          miniQaState.data.score ??
                            miniQaState.data.confidence ??
                            0
                        ) * 100
                      ) > 0 && (
                        <span className="qa-score-pill">
                          %
                          {Math.round(
                            Number(
                              miniQaState.data.score ??
                                miniQaState.data.confidence ??
                                0
                            ) * 100
                          )}{" "}
                          Güven
                        </span>
                      )
                    )}
                  </div>
                  {miniQaState.data.source_clause_id != null && (
                    <button
                      type="button"
                      className="clause-jump-btn"
                      onClick={() =>
                        onFocusClause(miniQaState.data.source_clause_id, false)
                      }
                    >
                      ↗ Maddede Göster
                    </button>
                  )}
                </div>
              </>
            )}
          </div>
        )}
      </div>

      {/* Alt Aksiyonlar */}
      <div className="panel-footer-actions">
        <button
          className="btn btn-outline btn-full"
          type="button"
          onClick={onExportDocx}
        >
          Revize (.docx)
        </button>
        <button
          className="btn btn-primary btn-full"
          type="button"
          onClick={onExportPdf}
        >
          Rapor İndir (PDF)
        </button>
      </div>
    </aside>
  );
}
