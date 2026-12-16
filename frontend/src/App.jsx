import { useCallback, useEffect, useRef, useState } from "react";
import { Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import {
  analyzeFile,
  analyzeSample,
  askQuestionApi,
  downloadExportFile,
  fetchAnalysisById,
  fetchHistory,
} from "./api/client";
import ClausesPanel from "./components/ClausesPanel";
import ContractsView from "./components/ContractsView";
import FindingsPanel from "./components/FindingsPanel";
import KpiStrip from "./components/KpiStrip";
import QaView from "./components/QaView";
import RiskReportView from "./components/RiskReportView";
import Sidebar from "./components/Sidebar";
import Topbar from "./components/Topbar";
import UploadModal from "./components/UploadModal";

function getViewKeyFromPath(pathname) {
  if (pathname.startsWith("/risk-analizi")) return "risk";
  if (pathname.startsWith("/sozlesmeler")) return "contracts";
  if (pathname.startsWith("/soru-cevap")) return "qa";
  return "panel";
}

export default function App() {
  const location = useLocation();
  const navigate = useNavigate();
  const activeView = getViewKeyFromPath(location.pathname);

  const [theme, setTheme] = useState(
    () => localStorage.getItem("hukasis_theme") || "light"
  );
  const [report, setReport] = useState(null);
  const [contractType, setContractType] = useState("is");
  const [selectedClauseId, setSelectedClauseId] = useState(null);
  const [pulsedClauseId, setPulsedClauseId] = useState(null);
  const [findingsMode, setFindingsMode] = useState("RED");
  const [filterLevel, setFilterLevel] = useState("ALL");
  const [searchQuery, setSearchQuery] = useState("");
  const [fontSize, setFontSize] = useState(13.5);
  const [history, setHistory] = useState([]);
  const [uploadModalOpen, setUploadModalOpen] = useState(false);

  const [loading, setLoading] = useState({ active: false, text: "" });
  const [banner, setBanner] = useState({ message: "", type: "info" });

  const [miniQaState, setMiniQaState] = useState({
    loading: false,
    data: null,
    error: null,
  });
  const [qaMessages, setQaMessages] = useState([]);
  const [qaThinking, setQaThinking] = useState(false);

  const fileInputRef = useRef(null);
  const pendingUploadTypeRef = useRef("is");
  const initialLoadedRef = useRef(false);

  // Tema senkronizasyonu
  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("hukasis_theme", theme);
  }, [theme]);

  // Panel rotasında bağımsız split-pane scroll kilidi
  useEffect(() => {
    document.body.classList.toggle("panel-locked", activeView === "panel");
    return () => document.body.classList.remove("panel-locked");
  }, [activeView]);

  // Yazı boyutu CSS değişkeni
  useEffect(() => {
    document.documentElement.style.setProperty(
      "--clause-font-size",
      `${fontSize}px`
    );
  }, [fontSize]);

  const applyReport = useCallback((data) => {
    setReport(data);
    setContractType(data.contract_type || "is");
    const clauses = data.clause_analyses || [];
    const firstRisky =
      clauses.find((c) => c.risk_level === "RED") ||
      clauses.find((c) => c.risk_level === "YELLOW") ||
      clauses[0];
    setSelectedClauseId(firstRisky ? firstRisky.clause_id : null);

    const hasRed = clauses.some((c) =>
      (c.findings || []).some((f) => f.level === "RED")
    );
    const hasYellow = clauses.some((c) =>
      (c.findings || []).some((f) => f.level === "YELLOW")
    );
    setFindingsMode(hasRed ? "RED" : hasYellow ? "YELLOW" : "SELECTED");

    setMiniQaState({ loading: false, data: null, error: null });
    setQaMessages([
      {
        role: "assistant",
        isWelcome: true,
        title: data.document_title,
        typeLabel: data.contract_type_label || "",
      },
    ]);
  }, []);

  const loadSample = useCallback(
    async (ctype = "is", redirectToPanel = false) => {
      setLoading({ active: true, text: "Örnek sözleşme inceleniyor..." });
      setBanner({ message: "", type: "info" });
      try {
        const data = await analyzeSample(ctype);
        applyReport({ ...data, is_sample: true });
        if (redirectToPanel) {
          navigate("/panel");
        }
      } catch (err) {
        setBanner({
          message: `Örnek sözleşme yüklenemedi: ${err.message}`,
          type: "error",
        });
      } finally {
        setLoading({ active: false, text: "" });
      }
    },
    [applyReport, navigate]
  );

  // İlk açılışta yalnızca bir kez örnek İş Sözleşmesini yükle
  useEffect(() => {
    if (initialLoadedRef.current) return;
    initialLoadedRef.current = true;
    loadSample("is", false);
  }, [loadSample]);

  // /sozlesmeler rotası açıldığında geçmişi getir
  useEffect(() => {
    if (activeView === "contracts") {
      fetchHistory()
        .then(setHistory)
        .catch(() => setHistory([]));
    }
  }, [activeView]);

  const handleUploadFile = async (file, chosenType) => {
    if (!file) return;
    const lower = file.name.toLowerCase();
    if (!lower.endsWith(".pdf") && !lower.endsWith(".docx")) {
      setBanner({
        message:
          "Desteklenmeyen dosya formatı. Lütfen yalnızca .pdf veya .docx yükleyin.",
        type: "error",
      });
      return;
    }

    setUploadModalOpen(false);
    setLoading({
      active: true,
      text: `"${file.name}" ayrıştırılıyor ve mevzuat incelemesi yapılıyor...`,
    });
    setBanner({ message: "", type: "info" });

    try {
      const data = await analyzeFile(file, chosenType || contractType || "auto");
      applyReport({ ...data, is_sample: false });
      navigate("/panel");
    } catch (err) {
      setBanner({
        message: `Dosya analiz hatası: ${err.message}`,
        type: "error",
      });
    } finally {
      setLoading({ active: false, text: "" });
    }
  };

  const triggerFilePicker = (chosenType) => {
    pendingUploadTypeRef.current = chosenType || contractType;
    fileInputRef.current?.click();
  };

  const handleOpenHistoryItem = async (analysisId) => {
    setLoading({ active: true, text: "İnceleme kaydı açılıyor..." });
    try {
      const data = await fetchAnalysisById(analysisId);
      applyReport(data);
      navigate("/panel");
    } catch (err) {
      setBanner({ message: err.message, type: "error" });
    } finally {
      setLoading({ active: false, text: "" });
    }
  };

  const handleFocusClause = (clauseId, preserveMode = false) => {
    if (clauseId == null) return;
    if (location.pathname !== "/panel") {
      navigate("/panel");
    }
    setFilterLevel("ALL");
    setSearchQuery("");
    setSelectedClauseId(Number(clauseId));
    if (!preserveMode) {
      setFindingsMode("SELECTED");
    }

    setTimeout(() => {
      const card = document.querySelector(
        `.clause-card[data-clause-id="${clauseId}"]`
      );
      if (card) {
        card.scrollIntoView({ behavior: "smooth", block: "center" });
      }
      setPulsedClauseId(null);
      setTimeout(() => setPulsedClauseId(Number(clauseId)), 20);
      setTimeout(() => setPulsedClauseId(null), 1300);
    }, 40);
  };

  const handleSelectClause = (clauseId) => {
    setSelectedClauseId(clauseId);
    setFindingsMode("SELECTED");
  };

  const handleAskMiniQa = async (question) => {
    if (!report?.analysis_id || !question.trim() || miniQaState.loading) return;
    setMiniQaState({ loading: true, data: null, error: null });
    try {
      const [data] = await Promise.all([
        askQuestionApi(report.analysis_id, question),
        new Promise((r) => setTimeout(r, 850)),
      ]);
      setMiniQaState({ loading: false, data, error: null });
    } catch (err) {
      setMiniQaState({ loading: false, data: null, error: err.message });
    }
  };

  const handleAskFullQa = async (question) => {
    if (!report?.analysis_id || !question.trim() || qaThinking) return;
    setQaMessages((prev) => [...prev, { role: "user", text: question }]);
    setQaThinking(true);
    try {
      const [data] = await Promise.all([
        askQuestionApi(report.analysis_id, question),
        new Promise((r) => setTimeout(r, 850)),
      ]);
      setQaMessages((prev) => [...prev, { role: "assistant", data }]);
    } catch (err) {
      setQaMessages((prev) => [
        ...prev,
        { role: "assistant", text: `Hata: ${err.message}` },
      ]);
    } finally {
      setQaThinking(false);
    }
  };

  const handleExportPdf = async () => {
    if (!report?.analysis_id) return;
    setLoading({ active: true, text: "PDF mevzuat raporu hazırlanıyor..." });
    try {
      await downloadExportFile(
        `/export/pdf/${report.analysis_id}`,
        "HUKASIS_Risk_Raporu.pdf"
      );
    } catch (err) {
      setBanner({ message: `İndirme hatası: ${err.message}`, type: "error" });
    } finally {
      setLoading({ active: false, text: "" });
    }
  };

  const handleExportDocx = async () => {
    if (!report?.analysis_id) return;
    setLoading({
      active: true,
      text: "Revize edilmiş Word (.docx) taslağı hazırlanıyor...",
    });
    try {
      await downloadExportFile(
        `/export/docx/${report.analysis_id}`,
        "HUKASIS_Revize_Sozlesme.docx"
      );
    } catch (err) {
      setBanner({ message: `İndirme hatası: ${err.message}`, type: "error" });
    } finally {
      setLoading({ active: false, text: "" });
    }
  };

  const panelElement = (
    <section id="view-panel" className="view-section active">
      <KpiStrip report={report} />
      <div className="workspace-grid">
        <ClausesPanel
          report={report}
          selectedClauseId={selectedClauseId}
          pulsedClauseId={pulsedClauseId}
          filterLevel={filterLevel}
          onFilterChange={setFilterLevel}
          searchQuery={searchQuery}
          onSearchChange={setSearchQuery}
          onSelectClause={handleSelectClause}
          onDecreaseFont={() => setFontSize((s) => Math.max(12, s - 1))}
          onIncreaseFont={() => setFontSize((s) => Math.min(17, s + 1))}
        />
        <FindingsPanel
          report={report}
          selectedClauseId={selectedClauseId}
          findingsMode={findingsMode}
          onFindingsModeChange={setFindingsMode}
          onFocusClause={handleFocusClause}
          miniQaState={miniQaState}
          onAskMiniQa={handleAskMiniQa}
          onExportDocx={handleExportDocx}
          onExportPdf={handleExportPdf}
        />
      </div>
    </section>
  );

  return (
    <>
      <div className="app-shell">
        <Sidebar legislation={report?.applicable_legislation} />

        <main className="main-area">
          <Topbar
            activeView={activeView}
            fileName={report?.file_name}
            isUploadedDoc={report?.is_sample === false}
            contractTypeLabel={report?.contract_type_label}
            theme={theme}
            onToggleTheme={() =>
              setTheme((prev) => (prev === "dark" ? "light" : "dark"))
            }
            contractType={contractType}
            onContractTypeChange={(newType) => {
              setContractType(newType);
              loadSample(newType, false);
            }}
            onOpenUpload={() => setUploadModalOpen(true)}
            onExportDocx={handleExportDocx}
            onExportPdf={handleExportPdf}
          />

          {banner.message && (
            <div className={`status-banner ${banner.type}`} role="status">
              {banner.message}
            </div>
          )}

          <Routes>
            <Route path="/" element={<Navigate to="/panel" replace />} />
            <Route path="/panel" element={panelElement} />
            <Route
              path="/risk-analizi"
              element={
                <RiskReportView
                  report={report}
                  onFocusClause={handleFocusClause}
                  onExportDocx={handleExportDocx}
                  onExportPdf={handleExportPdf}
                />
              }
            />
            <Route
              path="/sozlesmeler"
              element={
                <ContractsView
                  defaultContractType={contractType}
                  history={history}
                  onPickFile={triggerFilePicker}
                  onDropFile={handleUploadFile}
                  onLoadSample={(t) => loadSample(t, true)}
                  onOpenHistoryItem={handleOpenHistoryItem}
                />
              }
            />
            <Route
              path="/soru-cevap"
              element={
                <QaView
                  report={report}
                  messages={qaMessages}
                  thinking={qaThinking}
                  onAskQuestion={handleAskFullQa}
                  onFocusClause={handleFocusClause}
                />
              }
            />
            <Route path="*" element={<Navigate to="/panel" replace />} />
          </Routes>
        </main>
      </div>

      {/* Gizli Dosya Seçici */}
      <input
        ref={fileInputRef}
        type="file"
        accept=".pdf,.docx"
        className="hidden"
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) handleUploadFile(file, pendingUploadTypeRef.current);
          e.target.value = "";
        }}
      />

      <UploadModal
        isOpen={uploadModalOpen}
        defaultContractType={contractType}
        onClose={() => setUploadModalOpen(false)}
        onPickFile={triggerFilePicker}
        onDropFile={handleUploadFile}
        onLoadSample={(t) => loadSample(t, true)}
      />

      {loading.active && (
        <div className="loading-overlay" aria-live="polite">
          <div className="loading-card">
            <div className="spinner" aria-hidden="true" />
            <div className="loading-text">
              {loading.text || "Sözleşme inceleniyor..."}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
