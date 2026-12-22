pub const APP_CSS: &str = r#"
:root {
  --bg-color: #f3ecdd;
  --surface-color: #faf5e9;
  --surface-raised: #fffdf6;
  --surface-border: #d5c9b0;
  --rule-color: #c9bda4;
  --text-main: #1d2a24;
  --text-muted: #5b675f;
  --primary: #116b5b;
  --primary-hover: #0b5447;
  --destructive: #a53b2a;
  --destructive-hover: #8a2f21;
  --success: #1f6d4a;
  --warning: #8a5307;
  --border-radius: 4px;
  --font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  --font-mono: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace;
}

* {
  box-sizing: border-box;
  margin: 0;
  padding: 0;
}

body {
  background-color: var(--bg-color);
  background-image: linear-gradient(rgba(29, 42, 36, 0.035) 1px, transparent 1px);
  background-size: 100% 28px;
  color: var(--text-main);
  font-family: var(--font-family);
  font-size: 14px;
  line-height: 1.5;
  user-select: text;
  overflow-x: hidden;
}

::selection {
  background-color: rgba(17, 107, 91, 0.22);
}

input, textarea, button, select {
  font-family: inherit;
  font-size: inherit;
  border-radius: var(--border-radius);
}

input, textarea, select {
  background-color: var(--surface-color);
  color: var(--text-main);
  border: 1px solid var(--surface-border);
  padding: 8px 12px;
  outline: none;
  width: 100%;
}

input:focus, textarea:focus, select:focus {
  border-color: var(--primary);
  box-shadow: 0 0 0 2px rgba(17, 107, 91, 0.24);
}

button {
  cursor: pointer;
  min-height: 36px;
  padding: 8px 16px;
  border: 1px solid transparent;
  font-weight: 500;
  transition: background-color 0.15s, border-color 0.15s;
}

button:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

button:focus-visible,
a:focus-visible {
  outline: 2px solid var(--primary);
  outline-offset: 2px;
}

button.primary {
  background-color: var(--primary);
  color: #ffffff;
}

button.primary:hover {
  background-color: var(--primary-hover);
}

button.secondary {
  background-color: transparent;
  border-color: var(--surface-border);
  color: var(--text-main);
}

button.secondary:hover {
  background-color: var(--surface-border);
}

button.destructive {
  background-color: var(--destructive);
  color: #ffffff;
}

button.destructive:hover {
  background-color: var(--destructive-hover);
}

.center-container {
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
  min-height: 100vh;
  padding: 24px;
}

.card {
  background-color: var(--surface-color);
  border: 1px solid var(--surface-border);
  border-radius: var(--border-radius);
  padding: 32px;
  width: 100%;
  max-width: 480px;
  box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.3);
}

.error-banner {
  background-color: rgba(165, 59, 42, 0.08);
  border: 1px solid rgba(165, 59, 42, 0.5);
  color: #7f2a1d;
  padding: 10px 14px;
  border-radius: var(--border-radius);
  margin-bottom: 16px;
  font-size: 13px;
  word-break: break-word;
}

.title-1 {
  font-size: 24px;
  font-weight: 700;
  margin-bottom: 8px;
}

.title-2 {
  font-size: 20px;
  font-weight: 600;
}

.dim-label {
  color: var(--text-muted);
  font-size: 13px;
}

.eyebrow {
  margin-bottom: 3px;
  color: var(--text-muted);
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.12em;
  text-transform: uppercase;
}

.mono {
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
}

.app-layout {
  display: flex;
  flex-direction: column;
  height: 100vh;
}

.app-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  padding: 14px 24px;
  background-color: rgba(250, 245, 233, 0.96);
  border-bottom: 1px solid var(--rule-color);
}

.app-header-titles {
  min-width: 0;
}

.detail-header-left {
  display: flex;
  align-items: center;
  gap: 16px;
  min-width: 0;
}

.detail-title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.detail-subtitle {
  margin-top: 2px;
  color: var(--text-muted);
  font-size: 10px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.app-header-titles .title-2 {
  line-height: 1.3;
}

.app-header-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
}

.app-content {
  flex: 1;
  padding: 24px;
  overflow-y: auto;
}

.filter-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 16px;
}

.filter-group {
  display: flex;
  gap: 8px;
}

.list-count {
  color: var(--text-muted);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.list-box {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 16px;
}

.list-item {
  background-color: var(--surface-raised);
  border: 1px solid var(--surface-border);
  border-radius: var(--border-radius);
  padding: 14px 16px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  cursor: pointer;
  transition: border-color 0.15s, background-color 0.15s;
}

.list-item:hover {
  border-color: var(--primary);
  background-color: rgba(17, 107, 91, 0.045);
}

.list-item:focus-visible,
.tab-btn:focus-visible,
.register-index-row:focus-visible,
.data-table-scroll:focus-visible,
.notebook-details summary:focus-visible,
.detail-panel:focus-visible {
  outline: 2px solid var(--primary);
  outline-offset: 2px;
}

button.list-item {
  width: 100%;
  color: var(--text-main);
  font: inherit;
  text-align: left;
}

.workspace-item {
  gap: 16px;
}

.workspace-item-main {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.workspace-item-title {
  font-size: 15px;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.workspace-item-meta {
  color: var(--text-muted);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 11px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.workspace-item-id {
  color: var(--text-muted);
  font-family: var(--font-mono);
  font-size: 10px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.workspace-item-progress {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 2px;
}

.workspace-item-side {
  display: flex;
  flex-shrink: 0;
  align-items: center;
  gap: 8px;
}

.workspace-item-chevron {
  color: var(--text-muted);
  font-size: 15px;
}

.progress-track {
  display: block;
  flex: 0 1 150px;
  height: 4px;
  overflow: hidden;
  background-color: var(--rule-color);
  border-radius: 999px;
}

.progress-fill {
  display: block;
  height: 100%;
  background-color: var(--primary);
  border-radius: inherit;
}

.progress-fill.is-ready {
  background-color: var(--success);
}

.progress-fill.is-warning {
  background-color: var(--warning);
}

.progress-fill.is-pending {
  background-color: var(--text-muted);
}

.progress-fill.is-danger {
  background-color: var(--destructive);
}

.progress-value {
  color: var(--text-muted);
  font-size: 10px;
  white-space: nowrap;
}

.skeleton-list-item {
  min-height: 82px;
  cursor: default;
  pointer-events: none;
}

.skeleton-list-item:hover {
  border-color: var(--surface-border);
  background-color: var(--surface-raised);
}

.skeleton-line {
  width: 100%;
  height: 10px;
  margin-top: 3px;
}

.skeleton-badge {
  width: 64px;
  height: 20px;
  flex-shrink: 0;
}

.empty-state-panel {
  padding: 48px 24px;
  border: 1px dashed var(--surface-border);
  border-radius: var(--border-radius);
  text-align: center;
}

.empty-state-title {
  margin-bottom: 6px;
  font-size: 16px;
  font-weight: 600;
}

.tabs-shell {
  padding: 0 24px;
  background-color: var(--surface-color);
  border-bottom: 1px solid var(--rule-color);
}

.tabs {
  display: flex;
  gap: 2px;
  overflow-x: auto;
  border-bottom: 1px solid var(--rule-color);
  margin-bottom: 0;
}

.tab-btn {
  min-height: 40px;
  padding: 8px 14px;
  background: none;
  border: none;
  border-bottom: 2px solid transparent;
  border-radius: 0;
  color: var(--text-muted);
  cursor: pointer;
  white-space: nowrap;
}

.tab-btn:hover {
  color: var(--text-main);
  background-color: rgba(17, 107, 91, 0.05);
}

.tab-btn.active,
.tab-btn[aria-selected="true"] {
  color: var(--primary);
  border-bottom-color: var(--primary);
  font-weight: 600;
}

.detail-panel {
  max-width: 1120px;
  margin: 0 auto;
  padding: 2px 0 32px;
}

.detail-panel:focus-visible {
  outline-offset: 4px;
}

.register-stack {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.register-section {
  min-width: 0;
  padding-top: 16px;
  border-top: 1px solid var(--rule-color);
}

.register-section:first-child {
  padding-top: 0;
  border-top: none;
}

.register-heading {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
  margin-bottom: 10px;
}

.register-title {
  font-size: 16px;
  font-weight: 650;
  line-height: 1.3;
}

.register-copy {
  margin-top: 3px;
  color: var(--text-muted);
  font-size: 12px;
}

.register-prose {
  max-width: 78ch;
  margin-top: 8px;
  color: var(--text-main);
  font-size: 13px;
  line-height: 1.6;
}

.register-index {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px;
}

.register-index-row {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
  padding: 10px 12px;
  background-color: var(--surface-raised);
  border: 1px solid var(--surface-border);
  border-radius: var(--border-radius);
  color: var(--text-main);
  text-align: left;
}

.register-index-row:hover {
  border-color: var(--primary);
  background-color: rgba(17, 107, 91, 0.045);
}

.register-index-title {
  font-size: 13px;
  font-weight: 600;
}

.register-index-state {
  color: var(--text-muted);
  font-size: 10px;
}

.ledger-facts {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1px;
  overflow: hidden;
  margin-top: 12px;
  background-color: var(--rule-color);
  border: 1px solid var(--rule-color);
  border-radius: var(--border-radius);
}

.ledger-fact {
  min-width: 0;
  padding: 10px 12px;
  background-color: var(--surface-raised);
}

.ledger-fact-wide {
  grid-column: 1 / -1;
}

.ledger-fact dt {
  margin-bottom: 3px;
  color: var(--text-muted);
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.ledger-fact dd {
  min-width: 0;
  color: var(--text-main);
  font-size: 13px;
  overflow-wrap: anywhere;
}

.ledger-score-block {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 12px;
}

.ledger-score {
  font-family: var(--font-mono);
  font-size: 34px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  line-height: 1;
}

.score-meter {
  width: 100%;
  height: 8px;
  accent-color: var(--primary);
}

.progress-row {
  display: flex;
  align-items: center;
  gap: 10px;
}

.progress-row .progress-track {
  flex: 1;
  max-width: 320px;
}

.register-state {
  padding: 22px 18px;
  border: 1px dashed var(--surface-border);
  border-radius: var(--border-radius);
  color: var(--text-muted);
  font-size: 12px;
  text-align: center;
}

.register-list {
  display: flex;
  flex-direction: column;
  gap: 0;
}

.register-entry {
  min-width: 0;
  padding: 12px 0;
  border-top: 1px solid rgba(201, 189, 164, 0.65);
}

.register-entry:first-child {
  padding-top: 0;
  border-top: none;
}

.register-entry-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 14px;
}

.register-entry-title {
  font-size: 14px;
  font-weight: 600;
  line-height: 1.4;
}

.register-entry-copy {
  display: block;
  margin-top: 4px;
  color: var(--text-muted);
  font-size: 12px;
  line-height: 1.5;
}

.register-notes {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}

.register-note-group {
  min-width: 0;
}

.register-note-title {
  margin-bottom: 4px;
  color: var(--text-muted);
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.05em;
  text-transform: uppercase;
}

.plain-list {
  display: flex;
  flex-direction: column;
  gap: 5px;
  margin-top: 6px;
  padding-left: 16px;
  color: var(--text-main);
  font-size: 12px;
  line-height: 1.5;
}

.plain-list li::marker {
  color: var(--text-muted);
}

.chip-list {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 7px;
}

.chip {
  padding: 1px 6px;
  background-color: rgba(17, 107, 91, 0.07);
  border: 1px solid rgba(17, 107, 91, 0.22);
  border-radius: 3px;
  color: var(--text-main);
  font-family: var(--font-mono);
  font-size: 10px;
}

.notebook-details {
  margin-top: 7px;
}

.notebook-details summary {
  width: fit-content;
  color: var(--primary);
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
}

.notebook-details[open] summary {
  margin-bottom: 6px;
}

.notebook-pre {
  max-height: 220px;
  overflow: auto;
  padding: 10px 12px;
  background-color: var(--surface-color);
  border: 1px solid var(--surface-border);
  border-radius: 3px;
  color: var(--text-main);
  font-family: var(--font-mono);
  font-size: 11px;
  line-height: 1.55;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.data-table-scroll {
  max-width: 100%;
  margin-top: 10px;
  overflow: auto;
  background-color: var(--surface-raised);
  border: 1px solid var(--rule-color);
  border-radius: var(--border-radius);
}

.data-table {
  width: 100%;
  min-width: 560px;
  border-collapse: collapse;
  font-size: 12px;
  text-align: left;
}

.data-table caption {
  padding: 8px 10px;
  border-bottom: 1px solid var(--rule-color);
  color: var(--text-muted);
  font-family: var(--font-mono);
  font-size: 10px;
  letter-spacing: 0.06em;
  text-align: left;
  text-transform: uppercase;
}

.data-table th {
  padding: 7px 10px;
  background-color: #efe7d6;
  border-bottom: 1px solid var(--rule-color);
  color: var(--text-muted);
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.05em;
  text-align: left;
  text-transform: uppercase;
  white-space: nowrap;
}

.data-table td {
  padding: 9px 10px;
  border-bottom: 1px solid rgba(201, 189, 164, 0.55);
  vertical-align: top;
}

.data-table tbody tr:last-child td {
  border-bottom: none;
}

.data-table tbody tr:hover {
  background-color: rgba(17, 107, 91, 0.04);
}

.data-table .num {
  text-align: right;
  white-space: nowrap;
}

.data-table .mono-cell {
  color: var(--text-muted);
  font-family: var(--font-mono);
  font-size: 11px;
  font-variant-numeric: tabular-nums;
}

.learning-state {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.modal-backdrop {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background-color: rgba(0, 0, 0, 0.6);
  display: flex;
  justify-content: center;
  align-items: center;
  z-index: 1000;
}

.modal {
  background-color: var(--surface-color);
  border: 1px solid var(--surface-border);
  border-radius: var(--border-radius);
  padding: 24px;
  width: 90%;
  max-width: 520px;
}

.settings-header-left {
  display: flex;
  align-items: center;
  gap: 14px;
  min-width: 0;
}

.settings-header-title {
  min-width: 0;
}

.settings-page-title {
  font-size: 18px;
  line-height: 1.3;
}

.settings-shell {
  display: grid;
  grid-template-columns: 168px minmax(0, 1fr);
  gap: 24px;
  align-items: start;
  max-width: 980px;
  margin: 0 auto;
}

.settings-nav {
  position: sticky;
  top: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
  padding-top: 2px;
}

.settings-nav-label {
  padding: 6px 10px;
  color: var(--text-muted);
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.settings-nav-link {
  display: block;
  padding: 6px 10px;
  border-left: 2px solid transparent;
  border-radius: 0 4px 4px 0;
  color: var(--text-muted);
  font-size: 12px;
  text-decoration: none;
}

.settings-nav-link:hover {
  color: var(--text-main);
  background-color: rgba(148, 163, 184, 0.08);
  border-left-color: var(--surface-border);
}

.settings-nav-link:focus-visible {
  outline: 2px solid var(--primary);
  outline-offset: 1px;
}

.settings-sections {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
}

.settings-card {
  min-width: 0;
  padding: 20px;
  background-color: var(--surface-color);
  border: 1px solid var(--surface-border);
  border-radius: var(--border-radius);
  scroll-margin-top: 12px;
}

.settings-card-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
  margin-bottom: 14px;
}

.settings-title {
  font-size: 15px;
  font-weight: 600;
  line-height: 1.35;
}

.settings-copy {
  margin-top: 2px;
  color: var(--text-muted);
  font-size: 12px;
}

.settings-form-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.4fr);
  gap: 12px;
}

.field-label {
  display: block;
  margin-bottom: 5px;
  color: var(--text-muted);
  font-size: 12px;
  font-weight: 500;
}

.field-help {
  margin-top: 6px;
  color: var(--text-muted);
  font-size: 11px;
}

.settings-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 14px;
}

.button-compact {
  padding: 5px 10px;
  font-size: 12px;
}

.settings-subsection {
  margin-top: 20px;
  padding-top: 16px;
  border-top: 1px solid var(--surface-border);
}

.settings-subsection-head {
  margin-bottom: 10px;
}

.settings-subsection-title {
  font-size: 13px;
  font-weight: 600;
}

.settings-subsection-copy {
  margin-top: 2px;
  color: var(--text-muted);
  font-size: 11px;
}

.provider-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
}

.provider-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-width: 0;
  padding: 10px 12px;
  background-color: var(--bg-color);
  border: 1px solid var(--surface-border);
  border-radius: 6px;
}

.provider-identity {
  min-width: 0;
}

.provider-name {
  display: block;
  font-size: 13px;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.provider-meta {
  display: block;
  margin-top: 1px;
  color: var(--text-muted);
  font-size: 11px;
}

.provider-endpoint {
  display: block;
  margin-top: 1px;
  max-width: 100%;
  color: var(--text-muted);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 11px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.provider-badges {
  display: flex;
  flex-shrink: 0;
  align-items: center;
  gap: 6px;
}

.badge {
  display: inline-flex;
  align-items: center;
  padding: 1px 7px;
  border: 1px solid transparent;
  border-radius: 3px;
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.03em;
  line-height: 1.6;
  text-transform: uppercase;
  white-space: nowrap;
}

.badge-success {
  color: #145c3c;
  background-color: rgba(31, 109, 74, 0.11);
  border-color: rgba(31, 109, 74, 0.35);
}

.badge-neutral {
  color: var(--text-muted);
  background-color: rgba(91, 103, 95, 0.08);
  border-color: var(--surface-border);
}

.badge-accent {
  color: var(--primary);
  background-color: rgba(17, 107, 91, 0.09);
  border-color: rgba(17, 107, 91, 0.3);
}

.badge-warning {
  color: #704205;
  background-color: rgba(138, 83, 7, 0.1);
  border-color: rgba(138, 83, 7, 0.3);
}

.badge-danger {
  color: #8a2f21;
  background-color: rgba(165, 59, 42, 0.1);
  border-color: rgba(165, 59, 42, 0.35);
}

.classification {
  display: inline-flex;
  align-items: center;
  padding: 1px 6px;
  border: 1px solid;
  border-radius: 3px;
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.04em;
  line-height: 1.6;
  text-transform: uppercase;
  white-space: nowrap;
}

.classification-evidence {
  color: #145c3c;
  border-color: rgba(31, 109, 74, 0.4);
  background-color: rgba(31, 109, 74, 0.08);
}

.classification-inference {
  color: #704205;
  border-color: rgba(138, 83, 7, 0.4);
  background-color: rgba(138, 83, 7, 0.08);
}

.classification-gap,
.classification-risk {
  color: #8a2f21;
  border-color: rgba(165, 59, 42, 0.4);
  background-color: rgba(165, 59, 42, 0.08);
}

.empty-state {
  padding: 16px;
  border: 1px dashed var(--surface-border);
  border-radius: 6px;
  color: var(--text-muted);
  font-size: 12px;
  text-align: center;
}

.usage-metrics {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 1px;
  overflow: hidden;
  background-color: var(--surface-border);
  border: 1px solid var(--surface-border);
  border-radius: 6px;
}

.usage-metric {
  min-width: 0;
  padding: 10px 12px;
  background-color: var(--bg-color);
}

.usage-metric-label {
  color: var(--text-muted);
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.usage-metric-value {
  margin-top: 3px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 16px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.usage-metric-value-accent {
  color: var(--primary);
}

.usage-metrics-skeleton .usage-metric {
  min-height: 56px;
}

.skeleton {
  background-color: var(--surface-border);
  border-radius: 4px;
  opacity: 0.55;
}

.skeleton-metric {
  width: 64%;
  height: 14px;
  margin-top: 2px;
}

.skeleton-row {
  height: 28px;
  margin-top: 8px;
}

.usage-loading,
.usage-refreshing {
  margin-top: 12px;
}

.usage-empty {
  margin-top: 12px;
  padding: 18px 14px;
  border: 1px dashed var(--surface-border);
  border-radius: 6px;
  color: var(--text-muted);
  font-size: 12px;
  text-align: center;
}

.usage-table-scroll {
  max-width: 100%;
  max-height: 340px;
  margin-top: 12px;
  overflow: auto;
  border: 1px solid var(--surface-border);
  border-radius: 6px;
}

.usage-table {
  width: 100%;
  min-width: 660px;
  border-collapse: collapse;
  font-size: 12px;
  text-align: left;
}

.usage-table th {
  position: sticky;
  top: 0;
  z-index: 1;
  padding: 7px 10px;
  background-color: var(--bg-color);
  border-bottom: 1px solid var(--surface-border);
  color: var(--text-muted);
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  white-space: nowrap;
}

.usage-table td {
  padding: 7px 10px;
  border-bottom: 1px solid var(--surface-border);
  vertical-align: middle;
}

.usage-table tbody tr:last-child td {
  border-bottom: none;
}

.usage-table tbody tr:hover {
  background-color: rgba(148, 163, 184, 0.06);
}

.usage-time {
  color: var(--text-muted);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 11px;
  white-space: nowrap;
}

.usage-model {
  color: var(--text-main);
  font-weight: 500;
}

.usage-provider {
  display: block;
  margin-top: 1px;
  color: var(--text-muted);
  font-size: 10px;
}

.usage-agent {
  max-width: 180px;
  color: var(--text-muted);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 11px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.usage-number {
  color: var(--text-main);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-variant-numeric: tabular-nums;
  text-align: right;
  white-space: nowrap;
}

.usage-number-total {
  font-weight: 600;
}

.usage-footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-top: 10px;
}

.usage-footer-note {
  color: var(--text-muted);
  font-size: 11px;
}

.inline-error {
  margin-top: 8px;
  color: var(--destructive);
  font-size: 11px;
}

.visually-hidden {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

@media (max-width: 900px) {
  .register-grid,
  .register-notes,
  .register-index {
    grid-template-columns: minmax(0, 1fr);
  }

  .ledger-facts {
    grid-template-columns: minmax(0, 1fr);
  }

  .settings-shell {
    grid-template-columns: minmax(0, 1fr);
    gap: 12px;
  }

  .settings-nav {
    position: static;
    flex-direction: row;
    gap: 4px;
    overflow-x: auto;
    padding-bottom: 2px;
  }

  .settings-nav-label {
    display: none;
  }

  .settings-nav-link {
    border-left: none;
    border-bottom: 2px solid transparent;
    border-radius: 4px 4px 0 0;
    white-space: nowrap;
  }

  .settings-nav-link:hover {
    border-bottom-color: var(--surface-border);
  }
}

@media (max-width: 720px) {
  .app-header {
    flex-direction: column;
    align-items: stretch;
  }

  .app-header-actions {
    justify-content: flex-start;
  }

  .app-content {
    padding: 16px;
  }

  .tabs-shell {
    padding: 0 16px;
  }

  .detail-header-left {
    align-items: flex-start;
  }

  .settings-form-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .usage-metrics {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .settings-card,
  .register-index-row {
    padding: 16px;
  }

  .data-table {
    min-width: 620px;
  }
}

@media (prefers-reduced-motion: reduce) {
  *,
  *::before,
  *::after {
    animation-duration: 0.01ms !important;
    animation-iteration-count: 1 !important;
    scroll-behavior: auto !important;
    transition-duration: 0.01ms !important;
  }
}
"#;
