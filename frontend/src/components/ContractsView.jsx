import { useState } from "react";

export default function ContractsView({
  defaultContractType,
  history,
  onPickFile,
  onDropFile,
  onLoadSample,
  onOpenHistoryItem,
}) {
  const [selectedType, setSelectedType] = useState("auto");
  const [dragOver, setDragOver] = useState(false);

  const handleDragOver = (e) => {
    e.preventDefault();
    setDragOver(true);
  };
  const handleDragLeave = (e) => {
    e.preventDefault();
    setDragOver(false);
  };
  const handleDrop = (e) => {
    e.preventDefault();
    setDragOver(false);
    const file = e.dataTransfer?.files?.[0];
    if (file) onDropFile(file, selectedType);
  };

  return (
    <section className="view-section active">
      <div className="section-heading">
        <h1>Sözleşmeler ve Belge Yükleme</h1>
        <p>
          Sözleşme türünü seçip <code>.docx</code> veya <code>.pdf</code>{" "}
          belgenizi yükleyin ya da örnek sözleşmelerle inceleme başlatın.
        </p>
      </div>

      <div className="contracts-layout">
        <div
          className={`card dropzone-card ${dragOver ? "drag-over" : ""}`}
          onDragEnter={handleDragOver}
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
        >
          <div className="dropzone-icon">
            <svg
              width="24"
              height="24"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.6"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
              <polyline points="17 8 12 3 7 8" />
              <line x1="12" y1="3" x2="12" y2="15" />
            </svg>
          </div>
          <h3>Sözleşme Dosyasını Buraya Bırakın</h3>
          <p>
            Desteklenen formatlar: <strong>.DOCX</strong> ve{" "}
            <strong>.PDF</strong>
          </p>

          <div className="upload-type-row">
            <label htmlFor="inline-contract-type">Sözleşme Türü:</label>
            <select
              id="inline-contract-type"
              className="type-select"
              value={selectedType}
              onChange={(e) => setSelectedType(e.target.value)}
            >
              <option value="auto">Otomatik Algıla (İlk Sayfadan — Önerilen)</option>
              <option value="is">İş Sözleşmesi (4857 / TBK / KVKK)</option>
              <option value="kira">Kira Sözleşmesi (TBK m. 342-352)</option>
              <option value="nda">Gizlilik Sözleşmesi (NDA)</option>
              <option value="satis">Satış Sözleşmesi (TBK m. 207-281)</option>
            </select>
          </div>

          <div className="dropzone-actions">
            <button
              className="btn btn-primary"
              type="button"
              onClick={() => onPickFile(selectedType)}
            >
              Dosya Seç
            </button>
          </div>

          <div className="sample-presets">
            <span className="sample-presets-label">
              Hazır örnek sözleşmeler:
            </span>
            <div className="sample-presets-btns">
              <button
                className="btn btn-outline btn-xs"
                type="button"
                onClick={() => onLoadSample("is")}
              >
                Örnek İş
              </button>
              <button
                className="btn btn-outline btn-xs"
                type="button"
                onClick={() => onLoadSample("kira")}
              >
                Örnek Kira
              </button>
              <button
                className="btn btn-outline btn-xs"
                type="button"
                onClick={() => onLoadSample("nda")}
              >
                Örnek Gizlilik (NDA)
              </button>
            </div>
          </div>
        </div>

        <div className="card">
          <div className="panel-header">
            <h2>Oturumda İncelenen Belgeler</h2>
          </div>
          <div className="history-list">
            {!history.length ? (
              <p className="finding-desc">
                Henüz incelenmiş bir belge bulunmuyor.
              </p>
            ) : (
              history.map((item) => (
                <div
                  key={item.analysis_id}
                  className="history-item"
                  onClick={() => onOpenHistoryItem(item.analysis_id)}
                >
                  <div>
                    <div className="history-title">{item.document_title}</div>
                    <div className="history-meta">
                      {item.contract_type_label || ""} · {item.file_name} ·{" "}
                      {item.analyzed_at} · {item.total_clauses} madde
                    </div>
                  </div>
                  <span className={`risk-pill ${item.overall_risk_level}`}>
                    Skor: {item.overall_risk_score}/100
                  </span>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
