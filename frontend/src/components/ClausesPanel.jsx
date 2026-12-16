import { RISK_LABELS } from "../api/client";

export default function ClausesPanel({
  report,
  selectedClauseId,
  pulsedClauseId,
  filterLevel,
  onFilterChange,
  searchQuery,
  onSearchChange,
  onSelectClause,
  onDecreaseFont,
  onIncreaseFont,
}) {
  const clauses = report?.clause_analyses || [];
  const q = searchQuery.trim().toLowerCase();

  const filtered = clauses.filter((c) => {
    const matchesLevel = filterLevel === "ALL" || c.risk_level === filterLevel;
    const matchesSearch =
      !q ||
      c.title.toLowerCase().includes(q) ||
      c.content.toLowerCase().includes(q);
    return matchesLevel && matchesSearch;
  });

  return (
    <div className="card clauses-panel">
      <div className="clauses-header">
        <div>
          <div className="doc-title-row">
            <h1 className="doc-title">
              {report?.document_title || "Henüz Sözleşme Yüklenmedi"}
            </h1>
            {report?.contract_type_label && (
              <span className="doc-type-chip">
                {report.contract_type_label}
              </span>
            )}
          </div>
          <p className="doc-subtitle">
            {report
              ? `${report.analyzed_at || ""} · ${report.applicable_legislation || ""}`
              : "İnceleme başlatmak için Sözleşmeler sekmesinden bir .pdf veya .docx belgesi yükleyin."}
          </p>
        </div>
        <div className="doc-tools">
          <button
            className="icon-btn"
            title="Yazı boyutunu küçült"
            type="button"
            onClick={onDecreaseFont}
          >
            A-
          </button>
          <button
            className="icon-btn"
            title="Yazı boyutunu büyüt"
            type="button"
            onClick={onIncreaseFont}
          >
            A+
          </button>
        </div>
      </div>

      <div className="clauses-toolbar">
        <div className="search-box">
          <svg
            width="14"
            height="14"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.9"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <circle cx="11" cy="11" r="8" />
            <line x1="21" y1="21" x2="16.65" y2="16.65" />
          </svg>
          <input
            type="search"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Madde başlığı veya metinde ara..."
            autoComplete="off"
          />
        </div>

        <div className="filter-pills" role="group" aria-label="Risk filtresi">
          {[
            { key: "ALL", label: "Tümü" },
            { key: "RED", label: "Yüksek Risk" },
            { key: "YELLOW", label: "Orta Risk" },
            { key: "GREEN", label: "Uygun" },
          ].map((item) => (
            <button
              key={item.key}
              className={`filter-pill ${filterLevel === item.key ? "active" : ""}`}
              onClick={() => onFilterChange(item.key)}
              type="button"
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>

      <div className="clauses-list">
        {!report ? (
          <div className="finding-box" style={{ marginTop: 12 }}>
            <p className="finding-desc">
              Henüz incelenmiş bir sözleşme bulunmuyor. Sol menüdeki{" "}
              <strong>Sözleşmeler</strong> sekmesinden veya üstteki{" "}
              <strong>+ Yeni İnceleme</strong> butonundan bir belge yükleyin.
            </p>
          </div>
        ) : !filtered.length ? (
          <div className="finding-box" style={{ marginTop: 12 }}>
            <p className="finding-desc">
              Arama veya filtre kriterlerine uygun madde bulunamadı.
            </p>
          </div>
        ) : (
          filtered.map((c) => {
            const isSelected = c.clause_id === selectedClauseId;
            const isPulsed = c.clause_id === pulsedClauseId;
            const topFinding = (c.findings || [])[0];
            const extraCount =
              (c.findings || []).length > 1
                ? ` (+${c.findings.length - 1} bulgu daha)`
                : "";

            return (
              <article
                key={c.clause_id}
                data-clause-id={c.clause_id}
                className={`clause-card risk-${c.risk_level} ${isSelected ? "selected" : ""} ${isPulsed ? "focus-pulse" : ""}`}
                onClick={() => onSelectClause(c.clause_id)}
              >
                <div className="clause-card-head">
                  <h3 className="clause-title">{c.title}</h3>
                  <span className={`risk-pill ${c.risk_level}`}>
                    {RISK_LABELS[c.risk_level] || c.risk_level}
                  </span>
                </div>
                <p className="clause-content">{c.content}</p>
                {topFinding && (
                  <div className={`clause-inline-alert ${topFinding.level}`}>
                    <span>{topFinding.level === "RED" ? "⚠" : "ⓘ"}</span>
                    <span>
                      <strong>{topFinding.title}:</strong>{" "}
                      {topFinding.detected_value} — {topFinding.law_reference}
                      {extraCount}
                    </span>
                  </div>
                )}
              </article>
            );
          })
        )}
      </div>
    </div>
  );
}
