import { RISK_LABELS, getRiskColor } from "../api/client";

export default function KpiStrip({ report }) {
  const score = report?.overall_risk_score ?? 0;
  const level = report?.overall_risk_level || "GREEN";
  const sum = report?.summary || {};
  const parties = report?.nlp_entities?.parties || [];
  const uniqueRoles = [...new Set(parties.map((p) => p.role).filter(Boolean))];
  const partyRoles =
    uniqueRoles.length > 0
      ? uniqueRoles.slice(0, 3).join(" · ") +
        (uniqueRoles.length > 3 ? ` (+${uniqueRoles.length - 3})` : "")
      : "Sözleşme tarafları";

  const circumference = 2 * Math.PI * 25;
  const dashOffset =
    circumference * (1 - Math.min(Math.max(score, 0), 100) / 100);

  return (
    <div className="kpi-grid">
      <article className="kpi-card kpi-score-card">
        <div className="kpi-text">
          <span className="kpi-label">Mevzuat Risk Skoru</span>
          <div className="kpi-value-row">
            <span className="kpi-value tabular">
              {report ? score : "--"}
            </span>
            <span className="kpi-denom tabular">/100</span>
          </div>
          <span className={`kpi-sub-badge risk-pill ${report ? level : "neutral"}`}>
            {report ? RISK_LABELS[level] || level : "--"}
          </span>
        </div>
        <div className="kpi-ring" aria-hidden="true">
          <svg viewBox="0 0 64 64" width="52" height="52">
            <circle className="ring-track" cx="32" cy="32" r="25" />
            <circle
              className="ring-progress"
              cx="32"
              cy="32"
              r="25"
              strokeDasharray={circumference}
              strokeDashoffset={report ? dashOffset : circumference}
              style={{ stroke: getRiskColor(level) }}
            />
          </svg>
        </div>
      </article>

      <article className="kpi-card">
        <span className="kpi-label">İncelenen Madde</span>
        <div className="kpi-value-row">
          <span className="kpi-value tabular">
            {report ? sum.total_clauses ?? 0 : "--"}
          </span>
        </div>
        <span className="kpi-sub tabular">
          {report
            ? `${sum.red_count ?? 0} Yüksek · ${sum.yellow_count ?? 0} Orta · ${sum.green_count ?? 0} Uygun`
            : "İnceleme bekleniyor"}
        </span>
      </article>

      <article className="kpi-card">
        <span className="kpi-label">Eksik Bölüm / Çelişki</span>
        <div className="kpi-value-row">
          <span className="kpi-value tabular">
            {report
              ? `${sum.missing_count ?? 0} / ${sum.contradiction_count ?? 0}`
              : "--"}
          </span>
        </div>
        <span className="kpi-sub tabular">
          {report
            ? `${sum.missing_count ?? 0} eksik bölüm · ${sum.contradiction_count ?? 0} mantıksal çelişki`
            : "Zorunlu hüküm · Çapraz çelişki"}
        </span>
      </article>

      <article className="kpi-card">
        <span className="kpi-label">Tespit Edilen Taraf</span>
        <div className="kpi-value-row">
          <span className="kpi-value tabular">
            {report ? sum.party_count ?? parties.length : "--"}
          </span>
        </div>
        <span className="kpi-sub">{partyRoles || "Sözleşme tarafları"}</span>
      </article>
    </div>
  );
}
