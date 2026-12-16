import { useEffect, useState } from "react";

export default function UploadModal({
  isOpen,
  defaultContractType,
  onClose,
  onPickFile,
  onDropFile,
  onLoadSample,
}) {
  const [selectedType, setSelectedType] = useState("auto");
  const [dragOver, setDragOver] = useState(false);

  useEffect(() => {
    if (isOpen) {
      setSelectedType("auto");
    }
  }, [isOpen]);

  if (!isOpen) return null;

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
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="upload-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal-card">
        <div className="modal-head">
          <h2 id="upload-modal-title">Yeni Sözleşme İncelemesi</h2>
          <button
            className="icon-btn"
            type="button"
            aria-label="Kapat"
            onClick={onClose}
          >
            ✕
          </button>
        </div>

        <div className="upload-type-row modal-type-row">
          <label htmlFor="modal-contract-type">Sözleşme Türü:</label>
          <select
            id="modal-contract-type"
            className="type-select"
            value={selectedType}
            onChange={(e) => setSelectedType(e.target.value)}
          >
            <option value="auto">Otomatik Algıla (İlk Sayfadan — Önerilen)</option>
            <option value="is">İş Sözleşmesi</option>
            <option value="kira">Kira Sözleşmesi</option>
            <option value="nda">Gizlilik Sözleşmesi (NDA)</option>
            <option value="satis">Satış Sözleşmesi</option>
          </select>
        </div>

        <div
          className={`modal-dropzone ${dragOver ? "drag-over" : ""}`}
          onDragEnter={handleDragOver}
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
        >
          <svg
            width="26"
            height="26"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
            <polyline points="14 2 14 8 20 8" />
            <line x1="12" y1="18" x2="12" y2="12" />
            <polyline points="9 15 12 12 15 15" />
          </svg>
          <p className="modal-drop-title">Dosyanızı sürükleyip bırakın</p>
          <p className="modal-drop-sub">
            .pdf veya .docx formatındaki sözleşmeleri anında inceler.
          </p>
          <button
            className="btn btn-primary"
            type="button"
            onClick={() => onPickFile(selectedType)}
          >
            Bilgisayardan Seç
          </button>
        </div>

        <div className="modal-samples">
          <span className="sample-presets-label">Hazır örneklerle incele:</span>
          <div className="sample-presets-btns">
            <button
              className="btn btn-outline btn-xs"
              type="button"
              onClick={() => {
                onClose();
                onLoadSample("is");
              }}
            >
              İş
            </button>
            <button
              className="btn btn-outline btn-xs"
              type="button"
              onClick={() => {
                onClose();
                onLoadSample("kira");
              }}
            >
              Kira
            </button>
            <button
              className="btn btn-outline btn-xs"
              type="button"
              onClick={() => {
                onClose();
                onLoadSample("nda");
              }}
            >
              Gizlilik (NDA)
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
