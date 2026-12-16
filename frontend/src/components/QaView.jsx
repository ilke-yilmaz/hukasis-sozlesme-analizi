import { useEffect, useRef, useState } from "react";
import { QUICK_QUESTIONS_BY_TYPE } from "../api/client";

export default function QaView({
  report,
  messages,
  thinking = false,
  onAskQuestion,
  onFocusClause,
}) {
  const [input, setInput] = useState("");
  const [thinkingText, setThinkingText] = useState(
    "Sözleşme maddeleri ve mevzuat kuralları taranıyor..."
  );
  const bottomRef = useRef(null);
  const ctype = report?.contract_type || "is";
  const suggestions =
    QUICK_QUESTIONS_BY_TYPE[ctype] || QUICK_QUESTIONS_BY_TYPE.is;

  // Aşamalı düşünme metni (0 ms -> 400 ms)
  useEffect(() => {
    if (!thinking) return;
    setThinkingText("Sözleşme maddeleri ve mevzuat kuralları taranıyor...");
    const timer = setTimeout(() => {
      setThinkingText("Hukuki bulgular değerlendiriliyor...");
    }, 400);
    return () => clearTimeout(timer);
  }, [thinking]);

  // Yeni mesaj veya düşünme baloncuğu geldiğinde otomatik en alta kaydır
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, thinking]);

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!input.trim() || thinking) return;
    onAskQuestion(input.trim());
    setInput("");
  };

  return (
    <section className="view-section active">
      <div className="section-heading">
        <h1>Sözleşme İçi Hukuki Sorgulama</h1>
        <p>
          Aktif sözleşme metni üzerinde sorular sorun; ilgili madde bağlantısı
          ve risk/güven rozetiyle yanıt alın.
        </p>
      </div>

      <div className="card qa-full-card">
        <div className="qa-thread">
          {!report && !messages.length && (
            <div className="qa-bubble assistant">
              Soru sorabilmek için önce <strong>Sözleşmeler</strong> sekmesinden
              veya <strong>+ Yeni İnceleme</strong> butonundan bir sözleşme (
              <code>.pdf</code> / <code>.docx</code>) yükleyin.
            </div>
          )}
          {messages.map((msg, idx) => {
            if (msg.role === "user") {
              return (
                <div key={idx} className="qa-bubble user">
                  {msg.text}
                </div>
              );
            }
            if (msg.isWelcome) {
              return (
                <div key={idx} className="qa-bubble assistant">
                  <strong>{msg.title}</strong> ({msg.typeLabel}) incelendi.
                  Aşağıdan örnek soruları seçebilir veya kendi sorunuzu
                  yazabilirsiniz.
                </div>
              );
            }
            const isRiskBadge = msg.data?.badge_mode === "RISK";
            const pct = Math.round(
              Number(msg.data?.score ?? msg.data?.confidence ?? 0) * 100
            );
            return (
              <div key={idx} className="qa-bubble assistant">
                <div>{msg.data?.answer || msg.text}</div>
                {msg.data && (
                  <div className="qa-meta-row">
                    <div className="qa-meta-left">
                      {msg.data.source_clause && (
                        <span className="qa-source">
                          Kaynak: {msg.data.source_clause}
                        </span>
                      )}
                      {isRiskBadge ? (
                        <span
                          className={`qa-risk-pill ${msg.data.risk_level || "RED"}`}
                        >
                          %{msg.data.risk_score ?? 0} Risk
                        </span>
                      ) : (
                        pct > 0 && (
                          <span className="qa-score-pill">%{pct} Güven</span>
                        )
                      )}
                    </div>
                    {msg.data.source_clause_id != null && (
                      <button
                        type="button"
                        className="clause-jump-btn"
                        onClick={() =>
                          onFocusClause(msg.data.source_clause_id, false)
                        }
                      >
                        ↗ Maddede Göster
                      </button>
                    )}
                  </div>
                )}
              </div>
            );
          })}

          {thinking && (
            <div className="qa-bubble assistant qa-thinking-bubble" role="status" aria-live="polite">
              <div className="thinking-row">
                <span className="thinking-dots" aria-hidden="true">
                  <span />
                  <span />
                  <span />
                </span>
                <span className="thinking-text">{thinkingText}</span>
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        <div className="qa-suggestions-bar">
          {suggestions.map((q) => (
            <button
              key={q}
              type="button"
              className="quick-q"
              disabled={!report || thinking}
              onClick={() => onAskQuestion(q)}
            >
              {q}
            </button>
          ))}
        </div>

        <form className="full-qa-form" onSubmit={handleSubmit}>
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={
              report
                ? "Sözleşme hükümleri hakkında sorunuzu yazın..."
                : "Önce bir sözleşme yükleyin..."
            }
            autoComplete="off"
            disabled={!report || thinking}
          />
          <button
            type="submit"
            className="btn btn-primary"
            disabled={!report || thinking}
          >
            {thinking ? "İnceleniyor..." : "Sorgula"}
          </button>
        </form>
      </div>
    </section>
  );
}
