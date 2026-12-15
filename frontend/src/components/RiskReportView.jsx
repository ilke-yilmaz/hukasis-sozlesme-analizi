import { RISK_LABELS, getRiskColor } from "../api/client";

export default function RiskReportView({
  report,
  onFocusClause,
  onExportDocx,
  onExportPdf,
}) {
  const score = report?.overall_risk_score ?? 0;
  const level = report?.overall_risk_level || "GREEN";
  const sum = report?.summary || {};
  const total = Math.max(sum.total_clauses || 1, 1);
  const safePct = Math.round(((sum.green_count || 0) / total) * 100);
  const tags = report?.nlp_entities?.ner_tags || [];

  const circumference = 2 * Math.PI * 56;
  const riskOffset = circumference * (1 - score / 100);
  const safeOffset = circumference * (1 - safePct / 100);

  const allNotes = [];
  (report?.contradictions || []).forEach((cf) => {
    allNotes.push({
      title: `Mantıksal Çelişki: ${cf.title}`,
      clauseLabel: (cf.clause_titles || []).join(" ↔ "),
      clauseId: (cf.clause_ids || [])[0] ?? null,
      level: cf.level,
      law: cf.law_reference,
      text: cf.suggestion,
    });
  });
  (report?.clause_analyses || []).forEach((cl) => {
    (cl.findings || []).forEach((f) => {
      if (f.is_contradiction) return;
      allNotes.push({
        title: f.title,
        clauseLabel: cl.title,
        clauseId: cl.clause_id,
        level: f.level,
        law: f.law_reference,
        text: f.suggestion,
      });
    });
  });
  (report?.missing_clauses || []).forEach((m) => {
    allNotes.push({
      title: `Eksik Bölüm: ${m.section}`,
      clauseLabel: "Eksik Zorunlu Madde",
      clauseId: null,
      level: m.level,
      law: m.law_reference,
      text: m.suggestion,
    });
  });

  return (
    <section className="view-section active">
      <div className="section-heading">
        <h1>Mevzuat Uyum Raporu</h1>
        <p>
          Sözleşmedeki kanuni uyumsuzlukların, maddeler arası çelişkilerin ve
          revizyon önerilerinin kurumsal özeti.
        </p>
      </div>

      <div className="risk-overview-grid">
        <article className="card gauge-card">
          <div className="gauge-card-title">Genel Risk Skoru</div>
          <div className="gauge-body">
            <div className="big-gauge">
              <svg viewBox="0 0 140 140" width="128" height="128">
                <circle className="big-ring-track" cx="70" cy="70" r="56" />
                <circle
                  className="big-ring-progress"
                  cx="70"
                  cy="70"
                  r="56"
                  strokeDasharray={circumference}
                  strokeDashoffset={riskOffset}
                  style={{ stroke: getRiskColor(level) }}
                />
              </svg>
              <div className="big-gauge-center">
                <span className="big-pct tabular">%{score}</span>
                <span className="big-sub">{RISK_LABELS[level] || level}</span>
              </div>
            </div>
            <div className="gauge-legend tabular">
              <div className="legend-row">
                <span className="legend-dot" style={{ background: "#991b1b" }} />
                <span>
                  Yüksek Riskli Madde: <strong>{sum.red_count ?? 0}</strong>
                </span>
              </div>
              <div className="legend-row">
                <span className="legend-dot" style={{ background: "#b45309" }} />
                <span>
                  Orta Riskli Madde: <strong>{sum.yellow_count ?? 0}</strong>
                </span>
              </div>
              <div className="legend-row">
                <span className="legend-dot" style={{ background: "#7f1d1d" }} />
                <span>
                  Maddeler Arası Çelişki:{" "}
                  <strong>{sum.contradiction_count ?? 0}</strong>
                </span>
              </div>
              <div className="legend-row">
                <span className="legend-dot" style={{ background: "#71717a" }} />
                <span>
                  Eksik Zorunlu Bölüm: <strong>{sum.missing_count ?? 0}</strong>
                </span>
              </div>
            </div>
          </div>
        </article>

        <article className="card gauge-card">
          <div className="gauge-card-title">Mevzuat Uyumluluk Oranı</div>
          <div className="gauge-body">
            <div className="big-gauge">
              <svg viewBox="0 0 140 140" width="128" height="128">
                <circle className="big-ring-track" cx="70" cy="70" r="56" />
                <circle
                  className="big-ring-progress safe"
                  cx="70"
                  cy="70"
                  r="56"
                  strokeDasharray={circumference}
                  strokeDashoffset={safeOffset}
                />
              </svg>
              <div className="big-gauge-center">
                <span className="big-pct tabular">%{safePct}</span>
                <span className="big-sub">Uygun Madde</span>
              </div>
            </div>
            <div className="gauge-legend tabular">
              <div className="legend-row">
                <span className="legend-dot" style={{ background: "#166534" }} />
                <span>
                  Mevzuata Uygun:{" "}
                  <strong>
                    {sum.green_count ?? 0} / {sum.total_clauses ?? 0}
                  </strong>
                </span>
              </div>
              <div className="legend-row">
                <span className="legend-dot" style={{ background: "#18181b" }} />
                <span>
                  Tespit Edilen Taraf: <strong>{sum.party_count ?? 0}</strong>
                </span>
              </div>
            </div>
          </div>
        </article>
      </div>

      <div className="risk-bottom-grid">
        <article className="card">
          <div className="panel-header">
            <h2>Sözleşme Özeti ve Taraflar</h2>
          </div>
          <div className="ner-detail-list">
            {tags.length ? (
              tags.map((t, idx) => (
                <div key={`${t.label}-${idx}`} className="ner-detail-row">
                  <span>{t.label}</span>
                  <span>{t.value}</span>
                </div>
              ))
            ) : (
              <p className="finding-desc">Varlık bulunamadı.</p>
            )}
          </div>
          <div className="card-action-bar two-col">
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
              PDF Rapor İndir
            </button>
          </div>
        </article>

        <article className="card">
          <div className="panel-header">
            <h2>Hukuki İnceleme Notları ve Revizyon Önerileri</h2>
          </div>
          <div className="notes-grid">
            {allNotes.length ? (
              allNotes.map((n, idx) => (
                <div key={`${n.title}-${idx}`} className="note-card">
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      gap: 8,
                      alignItems: "center",
                      marginBottom: 5,
                    }}
                  >
                    <h4>{n.title}</h4>
                    <span className={`risk-pill ${n.level}`}>
                      {RISK_LABELS[n.level] || n.level}
                    </span>
                  </div>
                  <div className="note-clause-row">
                    <span className="note-clause-tag">{n.clauseLabel}</span>
                    {n.clauseId != null && (
                      <button
                        type="button"
                        className="clause-jump-btn"
                        onClick={() => onFocusClause(n.clauseId, false)}
                      >
                        ↗ Maddeye Git
                      </button>
                    )}
                  </div>
                  <div className="finding-law">{n.law}</div>
                  <p>{n.text}</p>
                </div>
              ))
            ) : (
              <p className="finding-desc">
                Düzeltme gerektiren bulgu tespit edilmedi.
              </p>
            )}
          </div>
        </article>
      </div>
    </section>
  );
}
