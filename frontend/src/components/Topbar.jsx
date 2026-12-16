import { VIEW_LABELS } from "../api/client";

export default function Topbar({
  activeView,
  fileName,
  isUploadedDoc,
  contractTypeLabel,
  theme,
  onToggleTheme,
  contractType,
  onContractTypeChange,
  onOpenUpload,
  onExportDocx,
  onExportPdf,
}) {
  const isDark = theme === "dark";

  return (
    <header className="topbar">
      <div className="topbar-left">
        <div className="breadcrumb">
          <span>HUKASIS</span>
          <span className="crumb-sep">/</span>
          <span className="crumb-active">
            {VIEW_LABELS[activeView] || "Sözleşme İnceleme"}
          </span>
        </div>
        <div className="file-meta-pill" title="Aktif incelenen belge">
          <span className="dot-status" />
          <span>{fileName || "Yükleniyor..."}</span>
        </div>
      </div>

      <div className="topbar-actions">
        <button
          className="theme-toggle-btn"
          type="button"
          onClick={onToggleTheme}
          title={isDark ? "Aydınlık Moda Geç" : "Karanlık Moda Geç"}
          aria-label="Temayı değiştir"
        >
          {isDark ? (
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
              <circle cx="12" cy="12" r="5" />
              <line x1="12" y1="1" x2="12" y2="3" />
              <line x1="12" y1="21" x2="12" y2="23" />
              <line x1="4.22" y1="4.22" x2="5.64" y2="5.64" />
              <line x1="18.36" y1="18.36" x2="19.78" y2="19.78" />
              <line x1="1" y1="12" x2="3" y2="12" />
              <line x1="21" y1="12" x2="23" y2="12" />
              <line x1="4.22" y1="19.78" x2="5.64" y2="18.36" />
              <line x1="18.36" y1="5.64" x2="19.78" y2="4.22" />
            </svg>
          ) : (
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
              <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
            </svg>
          )}
        </button>

        {isUploadedDoc ? (
          <div className="type-badge-static" title="Yüklenen belgenin sözleşme türü">
            <span className="type-select-label">Tür</span>
            <span className="type-badge-value">
              {contractTypeLabel || "Sözleşme"}
            </span>
          </div>
        ) : (
          <label className="type-select-wrap" htmlFor="topbar-contract-type" title="Örnek Sözleşme Türü">
            <span className="type-select-label">Tür</span>
            <select
              id="topbar-contract-type"
              className="type-select"
              value={contractType}
              onChange={(e) => onContractTypeChange(e.target.value)}
            >
              <option value="is">İş Sözleşmesi</option>
              <option value="kira">Kira Sözleşmesi</option>
              <option value="nda">Gizlilik Sözleşmesi (NDA)</option>
            </select>
          </label>
        )}

        <button className="btn btn-outline" type="button" onClick={onOpenUpload}>
          <span>+ Yeni İnceleme</span>
        </button>

        <button
          className="btn btn-outline"
          type="button"
          onClick={onExportDocx}
          title="Riskli maddeleri düzeltilmiş Word belgesi indir"
        >
          <span>Revize (.docx)</span>
        </button>

        <button className="btn btn-primary" type="button" onClick={onExportPdf}>
          <span>Rapor İndir</span>
        </button>
      </div>
    </header>
  );
}
