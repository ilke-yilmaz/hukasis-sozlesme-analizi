const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
const DEFAULT_HEADERS = { "ngrok-skip-browser-warning": "true" };

export const RISK_LABELS = {
  RED: "Yüksek Risk",
  YELLOW: "Orta Risk",
  GREEN: "Uygun",
};

export const VIEW_LABELS = {
  panel: "Sözleşme İnceleme",
  risk: "Mevzuat Uyum Raporu",
  contracts: "Sözleşmeler ve Belge Yükleme",
  qa: "Sözleşme İçi Hukuki Sorgulama",
};

export const QUICK_QUESTIONS_BY_TYPE = {
  is: [
    "İşçinin aylık net ücreti ne kadardır?",
    "En yüksek riskli madde hangisi?",
    "Sadece riskli maddeleri en riskliden en güvenliye sırala.",
    "Sözleşmede eksik zorunlu maddeler neler?",
    "Maddeler arasında çelişki var mı?",
  ],
  kira: [
    "Aylık net kira bedeli ne kadardır?",
    "En yüksek riskli madde hangisi?",
    "Sadece riskli maddeleri en riskliden en güvenliye sırala.",
    "Sözleşmede eksik zorunlu maddeler neler?",
    "Maddeler arasında çelişki var mı?",
  ],
  nda: [
    "Cezai şart bedeli ne kadardır?",
    "En yüksek riskli madde hangisi?",
    "Sadece riskli maddeleri en riskliden en güvenliye sırala.",
    "Sözleşmede eksik zorunlu maddeler neler?",
    "Maddeler arasında çelişki var mı?",
  ],
  satis: [
    "Satış bedeli ne kadardır?",
    "En yüksek riskli madde hangisi?",
    "Sadece riskli maddeleri en riskliden en güvenliye sırala.",
    "Sözleşmede eksik zorunlu maddeler neler?",
    "Maddeler arasında çelişki var mı?",
  ],
};

export function getRiskColor(level) {
  if (level === "RED") return "#991b1b";
  if (level === "YELLOW") return "#b45309";
  return "#166534";
}

export function getClauseDisplayNumber(clause) {
  const m = String(clause?.title || "").match(/(?:MADDE|Madde)?\s*(\d+)/);
  return m ? m[1] : String(clause?.clause_id ?? "");
}

export async function analyzeSample(contractType = "is") {
  const res = await fetch(
    `${API_BASE}/api/analyze-sample?contract_type=${encodeURIComponent(contractType)}`,
    { headers: DEFAULT_HEADERS }
  );
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || "Örnek sözleşme yüklenemedi.");
  return data;
}

export async function analyzeFile(file, contractType = "auto") {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("contract_type", contractType);

  const res = await fetch(`${API_BASE}/api/analyze`, {
    method: "POST",
    headers: DEFAULT_HEADERS,
    body: formData,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || "Analiz başarısız oldu.");
  return data;
}

export async function askQuestionApi(analysisId, question) {
  const res = await fetch(`${API_BASE}/api/ask`, {
    method: "POST",
    headers: { ...DEFAULT_HEADERS, "Content-Type": "application/json" },
    body: JSON.stringify({ analysis_id: analysisId, question: question.trim() }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || "Yanıt alınamadı.");
  return data;
}

export async function fetchHistory() {
  const res = await fetch(`${API_BASE}/api/history`, { headers: DEFAULT_HEADERS });
  if (!res.ok) throw new Error("Geçmiş yüklenemedi.");
  return res.json();
}

export async function fetchAnalysisById(analysisId) {
  const res = await fetch(`${API_BASE}/api/analysis/${analysisId}`, {
    headers: DEFAULT_HEADERS,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || "Analiz kaydı bulunamadı.");
  return data;
}

export async function downloadExportFile(url, fallbackName) {
  const targetUrl = /^https?:\/\//i.test(url) ? url : `${API_BASE}${url}`;
  const res = await fetch(targetUrl, { headers: DEFAULT_HEADERS });
  if (!res.ok) {
    const errData = await res.json().catch(() => ({}));
    throw new Error(errData.detail || "Dosya oluşturulamadı.");
  }
  const blob = await res.blob();
  const disp = res.headers.get("Content-Disposition") || "";
  const match = disp.match(/filename="([^"]+)"/i);
  const filename = match ? match[1] : fallbackName;

  const dlUrl = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = dlUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(dlUrl);
}
