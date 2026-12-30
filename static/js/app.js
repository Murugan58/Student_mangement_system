/**
 * EduPulse SMS — Global Frontend Interactivity
 * Theme toggle, Sidebar controls, Live search, Password visibility, Chart.js theming
 */

(function () {
  'use strict';

  const html = document.documentElement;
  const body = document.body;

  // ------------------------------------------------------------------
  // 1. Dark / Light Theme Toggle (persisted to localStorage + backend)
  // ------------------------------------------------------------------
  function getCookie(name) {
    const match = document.cookie.match(new RegExp('(^| )' + name + '=([^;]+)'));
    return match ? decodeURIComponent(match[2]) : '';
  }

  function applyTheme(theme) {
    html.setAttribute('data-theme', theme);
    localStorage.setItem('edupulse_theme', theme);
    const icon = document.getElementById('themeToggleIcon');
    if (icon) {
      icon.className = theme === 'dark' ? 'fa-solid fa-sun text-warning' : 'fa-solid fa-moon';
    }
    window.dispatchEvent(new CustomEvent('edupulse:themechange', { detail: { theme } }));
  }

  const savedTheme = localStorage.getItem('edupulse_theme') || html.getAttribute('data-theme') || 'light';
  applyTheme(savedTheme);

  document.addEventListener('DOMContentLoaded', () => {
    const themeBtn = document.getElementById('themeToggleBtn');
    if (themeBtn) {
      themeBtn.addEventListener('click', () => {
        const next = html.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
        applyTheme(next);
        const toggleUrl = themeBtn.dataset.toggleUrl;
        if (toggleUrl) {
          fetch(toggleUrl, {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              'X-CSRFToken': getCookie('csrftoken'),
            },
            body: JSON.stringify({ dark_mode: next === 'dark' }),
          }).catch(() => {});
        }
      });
    }

    // ----------------------------------------------------------------
    // 2. Sidebar Collapse (Desktop) & Drawer Toggle (Mobile)
    // ----------------------------------------------------------------
    const sidebarToggle = document.getElementById('sidebarToggle');
    const sidebarOverlay = document.getElementById('sidebarOverlay');
    if (localStorage.getItem('edupulse_sidebar') === 'collapsed' && window.innerWidth >= 992) {
      body.classList.add('sidebar-collapsed');
    }

    if (sidebarToggle) {
      sidebarToggle.addEventListener('click', () => {
        if (window.innerWidth < 992) {
          body.classList.toggle('sidebar-open');
        } else {
          body.classList.toggle('sidebar-collapsed');
          localStorage.setItem(
            'edupulse_sidebar',
            body.classList.contains('sidebar-collapsed') ? 'collapsed' : 'expanded'
          );
        }
      });
    }

    if (sidebarOverlay) {
      sidebarOverlay.addEventListener('click', () => {
        body.classList.remove('sidebar-open');
      });
    }

    // ----------------------------------------------------------------
    // 3. Global Live Search Dropdown
    // ----------------------------------------------------------------
    const searchInput = document.getElementById('globalSearchInput');
    const searchDropdown = document.getElementById('globalSearchDropdown');
    let searchTimer = null;

    if (searchInput && searchDropdown) {
      const apiUrl = searchInput.dataset.apiUrl;
      searchInput.addEventListener('input', () => {
        clearTimeout(searchTimer);
        const q = searchInput.value.trim();
        if (q.length < 2) {
          searchDropdown.classList.remove('show');
          searchDropdown.innerHTML = '';
          return;
        }
        searchTimer = setTimeout(() => {
          fetch(`${apiUrl}?q=${encodeURIComponent(q)}`)
            .then((r) => r.json())
            .then((data) => {
              if (!data.results || data.results.length === 0) {
                searchDropdown.innerHTML = '<div class="p-3 text-muted small text-center">No matching records found.</div>';
              } else {
                searchDropdown.innerHTML = data.results.map((item) => `
                  <a href="${item.url}" class="search-result-item">
                    <span class="kpi-icon blue" style="width:32px;height:32px;font-size:13px;border-radius:8px;">
                      <i class="fa-solid ${item.icon}"></i>
                    </span>
                    <div class="flex-grow-1 min-w-0">
                      <div class="fw-semibold text-truncate" style="font-size:13px;">${item.title}</div>
                      <div class="text-muted text-truncate" style="font-size:11.5px;">${item.subtitle}</div>
                    </div>
                    <span class="badge-soft primary" style="font-size:10px;">${item.type}</span>
                  </a>
                `).join('');
              }
              searchDropdown.classList.add('show');
            })
            .catch(() => {});
        }, 250);
      });

      document.addEventListener('click', (e) => {
        if (!searchInput.contains(e.target) && !searchDropdown.contains(e.target)) {
          searchDropdown.classList.remove('show');
        }
      });
    }

    // ----------------------------------------------------------------
    // 4. Show / Hide Password Toggles
    // ----------------------------------------------------------------
    document.querySelectorAll('[data-toggle-password]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const target = document.getElementById(btn.dataset.togglePassword);
        if (!target) return;
        const icon = btn.querySelector('i');
        if (target.type === 'password') {
          target.type = 'text';
          if (icon) icon.className = 'fa-regular fa-eye-slash';
        } else {
          target.type = 'password';
          if (icon) icon.className = 'fa-regular fa-eye';
        }
      });
    });

    // ----------------------------------------------------------------
    // 5. Auto-dismiss Toast / Alert Messages
    // ----------------------------------------------------------------
    document.querySelectorAll('.alert-auto-dismiss').forEach((el) => {
      setTimeout(() => {
        const bsAlert = bootstrap.Alert.getOrCreateInstance(el);
        bsAlert.close();
      }, 5000);
    });

    // ----------------------------------------------------------------
    // 6. Initialize Bootstrap Tooltips
    // ----------------------------------------------------------------
    document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach((el) => {
      new bootstrap.Tooltip(el);
    });

    // ----------------------------------------------------------------
    // 7. Reusable Delete Confirmation Modal
    // ----------------------------------------------------------------
    const deleteModalEl = document.getElementById('confirmDeleteModal');
    const deleteMsgEl = document.getElementById('confirmDeleteMessage');
    const deleteConfirmBtn = document.getElementById('confirmDeleteBtn');
    let pendingDeleteForm = null;

    if (deleteModalEl && deleteConfirmBtn) {
      const bsModal = new bootstrap.Modal(deleteModalEl);
      document.querySelectorAll('form[data-confirm]').forEach((form) => {
        form.addEventListener('submit', (e) => {
          if (form.dataset.confirmed === 'true') return;
          e.preventDefault();
          pendingDeleteForm = form;
          if (deleteMsgEl) {
            deleteMsgEl.textContent = form.dataset.confirm || 'Are you sure you want to delete this record?';
          }
          bsModal.show();
        });
      });

      deleteConfirmBtn.addEventListener('click', () => {
        if (pendingDeleteForm) {
          pendingDeleteForm.dataset.confirmed = 'true';
          pendingDeleteForm.submit();
        }
      });
    }
  });

  // ------------------------------------------------------------------
  // 7. Chart.js Theme Helper
  // ------------------------------------------------------------------
  window.EduPulseCharts = {
    instances: [],
    palette: {
      blue: '#2563eb',
      blueLight: 'rgba(37, 99, 235, 0.16)',
      cyan: '#0ea5e9',
      green: '#10b981',
      amber: '#f59e0b',
      red: '#ef4444',
      purple: '#6366f1',
      pink: '#ec4899',
      slate: '#64748b',
    },
    getThemeColors() {
      const dark = document.documentElement.getAttribute('data-theme') === 'dark';
      return {
        text: dark ? '#cbd5e1' : '#475569',
        grid: dark ? 'rgba(148, 163, 184, 0.12)' : 'rgba(15, 23, 42, 0.07)',
        tooltipBg: dark ? '#0f172a' : '#1e293b',
      };
    },
    register(chart) {
      this.instances.push(chart);
      return chart;
    },
    baseOptions(extra = {}) {
      const tc = this.getThemeColors();
      return Object.assign({
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: {
            labels: { color: tc.text, usePointStyle: true, padding: 14, font: { size: 12, weight: '600' } },
          },
          tooltip: {
            backgroundColor: tc.tooltipBg,
            padding: 10,
            cornerRadius: 8,
            titleFont: { size: 12, weight: '700' },
            bodyFont: { size: 12 },
          },
        },
        scales: {
          x: {
            ticks: { color: tc.text, font: { size: 11.5 } },
            grid: { display: false },
          },
          y: {
            ticks: { color: tc.text, font: { size: 11.5 } },
            grid: { color: tc.grid },
            beginAtZero: true,
          },
        },
      }, extra);
    },
  };

  window.addEventListener('edupulse:themechange', () => {
    if (!window.EduPulseCharts) return;
    const tc = window.EduPulseCharts.getThemeColors();
    window.EduPulseCharts.instances.forEach((chart) => {
      if (chart.options.plugins?.legend?.labels) {
        chart.options.plugins.legend.labels.color = tc.text;
      }
      if (chart.options.scales?.x?.ticks) chart.options.scales.x.ticks.color = tc.text;
      if (chart.options.scales?.y?.ticks) chart.options.scales.y.ticks.color = tc.text;
      if (chart.options.scales?.y?.grid) chart.options.scales.y.grid.color = tc.grid;
      chart.update();
    });
  });
})();
