import { NavLink } from "react-router-dom";

export default function Sidebar({ legislation, onResetHome }) {
  const legParts = (
    legislation ||
    "4857 sayılı İş Kanunu · 6098 sayılı TBK · 7036 sayılı İş Mahkemeleri K. · 6698 sayılı KVKK"
  )
    .split("·")
    .map((s) => s.trim())
    .filter(Boolean);

  const navClass = ({ isActive }) => `nav-item ${isActive ? "active" : ""}`;

  return (
    <aside className="sidebar" aria-label="Ana Menü">
      <div className="sidebar-top">
        <button
          type="button"
          className="brand brand-btn"
          onClick={onResetHome}
          title="Yeni sözleşme yükleme ekranına dön"
        >
          <div className="brand-mark" aria-hidden="true">
            <svg
              width="20"
              height="20"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.65"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <line x1="12" y1="3" x2="12" y2="20" />
              <line x1="8" y1="20" x2="16" y2="20" />
              <line x1="5" y1="7" x2="19" y2="7" />
              <path d="M5 7L2.5 13H7.5L5 7Z" />
              <path d="M19 7L16.5 13H21.5L19 7Z" />
            </svg>
          </div>
          <span className="brand-name">HUKASIS</span>
        </button>

        <nav className="nav-list">
          <NavLink to="/panel" className={navClass}>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
              <rect x="3" y="3" width="7" height="7" rx="1" />
              <rect x="14" y="3" width="7" height="7" rx="1" />
              <rect x="3" y="14" width="7" height="7" rx="1" />
              <rect x="14" y="14" width="7" height="7" rx="1" />
            </svg>
            <span>Panel</span>
          </NavLink>

          <NavLink to="/risk-analizi" className={navClass}>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
              <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
              <line x1="12" y1="8" x2="12" y2="12" />
              <line x1="12" y1="16" x2="12.01" y2="16" />
            </svg>
            <span>Risk Analizi</span>
          </NavLink>

          <NavLink to="/sozlesmeler" className={navClass}>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
              <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
              <polyline points="14 2 14 8 20 8" />
              <line x1="8" y1="13" x2="16" y2="13" />
              <line x1="8" y1="17" x2="13" y2="17" />
            </svg>
            <span>Sözleşmeler</span>
          </NavLink>

          <NavLink to="/soru-cevap" className={navClass}>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
              <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
            </svg>
            <span>Soru-Cevap</span>
          </NavLink>
        </nav>
      </div>

      <div className="sidebar-footer">
        <div className="law-scope-card">
          <div className="law-scope-title">Aktif Mevzuat</div>
          <div className="law-scope-tags">
            {legParts.map((item) => (
              <span key={item}>{item}</span>
            ))}
          </div>
        </div>
      </div>
    </aside>
  );
}
