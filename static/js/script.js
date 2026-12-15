/**
 * FinFlow Personal Finance Management System
 * Frontend Fetch API client, UI state management, and Chart.js visualizations.
 */

const MONTH_NAMES = [
  "", "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December"
];

const chartRegistry = {};

/* -------------------------------------------------------------------------- */
/* Shared Utilities                                                           */
/* -------------------------------------------------------------------------- */

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatINR(value) {
  const num = Number(value) || 0;
  const sign = num < 0 ? "-" : "";
  const formatted = Math.abs(num).toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return `${sign}₹${formatted}`;
}

function todayISO() {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

async function apiRequest(url, options = {}) {
  const config = {
    headers: { "Content-Type": "application/json" },
    ...options,
  };
  const response = await fetch(url, config);
  let data = null;
  try {
    data = await response.json();
  } catch {
    data = {};
  }
  if (!response.ok) {
    throw new Error(data.error || `Request failed with status ${response.status}`);
  }
  return data;
}

function showAlert(containerId, message, level = "info") {
  const el = document.getElementById(containerId);
  if (!el) return;
  el.innerHTML = `
    <div class="alert alert-${escapeHtml(level)}">
      <span>${escapeHtml(message)}</span>
    </div>
  `;
}

function clearAlert(containerId) {
  const el = document.getElementById(containerId);
  if (el) el.innerHTML = "";
}

function populateMonthYearSelectors(monthSelect, yearSelect, options = {}) {
  const now = new Date();
  const includeAllMonth = Boolean(options.includeAllMonth);
  const defaultMonth = options.defaultMonth !== undefined ? options.defaultMonth : now.getMonth() + 1;
  const defaultYear = options.defaultYear !== undefined ? options.defaultYear : now.getFullYear();

  if (monthSelect) {
    monthSelect.innerHTML = "";
    if (includeAllMonth) {
      const opt = document.createElement("option");
      opt.value = "all";
      opt.textContent = options.allMonthLabel || "All Months";
      monthSelect.appendChild(opt);
    }
    for (let m = 1; m <= 12; m++) {
      const opt = document.createElement("option");
      opt.value = String(m);
      opt.textContent = MONTH_NAMES[m];
      monthSelect.appendChild(opt);
    }
    monthSelect.value = String(defaultMonth);
  }

  if (yearSelect) {
    yearSelect.innerHTML = "";
    if (options.includeAllYear) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "All Years";
      yearSelect.appendChild(opt);
    }
    const startYear = now.getFullYear() - 4;
    const endYear = now.getFullYear() + 1;
    for (let y = endYear; y >= startYear; y--) {
      const opt = document.createElement("option");
      opt.value = String(y);
      opt.textContent = String(y);
      yearSelect.appendChild(opt);
    }
    yearSelect.value = String(defaultYear);
  }
}

function renderChart(canvasId, config) {
  const canvas = document.getElementById(canvasId);
  if (!canvas || typeof Chart === "undefined") return;
  if (chartRegistry[canvasId]) {
    chartRegistry[canvasId].destroy();
  }
  chartRegistry[canvasId] = new Chart(canvas.getContext("2d"), config);
}

function renderInsightsList(containerId, insights) {
  const container = document.getElementById(containerId);
  if (!container) return;
  if (!insights || insights.length === 0) {
    container.innerHTML = `<div class="empty-state">No insights available for this period yet.</div>`;
    return;
  }
  container.innerHTML = insights
    .map(
      (item) => `
      <div class="insight-item ${escapeHtml(item.level || "info")}">
        <div class="insight-title">${escapeHtml(item.title)}</div>
        <div class="insight-detail">${escapeHtml(item.detail)}</div>
      </div>
    `
    )
    .join("");
}

function renderBudgetAlerts(containerId, alerts) {
  const container = document.getElementById(containerId);
  if (!container) return;
  if (!alerts || alerts.length === 0) {
    container.innerHTML = "";
    return;
  }
  container.innerHTML = alerts
    .map((a) => {
      const cls = a.status === "exceeded" ? "danger" : "warning";
      const tag = a.status === "exceeded" ? "Exceeded" : "Approaching Limit";
      return `
        <div class="alert alert-${cls}">
          <div><strong>${escapeHtml(tag)}:</strong> ${escapeHtml(a.message)}</div>
        </div>
      `;
    })
    .join("");
}

function setTypeToggleState(type, expenseBtn, incomeBtn, hiddenInput) {
  hiddenInput.value = type;
  if (type === "Income") {
    incomeBtn.className = "type-btn active-income";
    expenseBtn.className = "type-btn";
  } else {
    expenseBtn.className = "type-btn active-expense";
    incomeBtn.className = "type-btn";
  }
}

async function loadCategoriesIntoSelect(selectEl, typeFilter = "", selectedId = "") {
  const query = typeFilter ? `?type=${encodeURIComponent(typeFilter)}` : "";
  const data = await apiRequest(`/api/categories${query}`);
  const categories = data.categories || [];
  selectEl.innerHTML = "";

  if (!categories.length) {
    selectEl.innerHTML = `<option value="">No categories available</option>`;
    return categories;
  }

  for (const cat of categories) {
    const opt = document.createElement("option");
    opt.value = String(cat.id);
    opt.textContent = cat.name;
    selectEl.appendChild(opt);
  }
  if (selectedId) {
    selectEl.value = String(selectedId);
  }
  return categories;
}

/* -------------------------------------------------------------------------- */
/* Sidebar Mobile Drawer                                                      */
/* -------------------------------------------------------------------------- */

function initSidebarDrawer() {
  const sidebar = document.getElementById("sidebar");
  const backdrop = document.getElementById("sidebarBackdrop");
  const btn = document.getElementById("mobileMenuBtn");
  if (!sidebar || !backdrop || !btn) return;

  const close = () => {
    sidebar.classList.remove("open");
    backdrop.classList.remove("open");
  };

  btn.addEventListener("click", () => {
    sidebar.classList.toggle("open");
    backdrop.classList.toggle("open");
  });
  backdrop.addEventListener("click", close);
}

/* -------------------------------------------------------------------------- */
/* Page 1: Dashboard                                                          */
/* -------------------------------------------------------------------------- */

async function initDashboardPage() {
  const monthSelect = document.getElementById("dashMonthSelect");
  const yearSelect = document.getElementById("dashYearSelect");
  populateMonthYearSelectors(monthSelect, yearSelect);

  async function refreshDashboard() {
    const month = monthSelect.value;
    const year = yearSelect.value;
    try {
      const [summary, report] = await Promise.all([
        apiRequest(`/api/summary?year=${year}&month=${month}`),
        apiRequest(`/api/reports?year=${year}&month=${month}`),
      ]);

      // KPIs
      document.getElementById("kpiTotalIncome").textContent = formatINR(summary.all_time.total_income);
      document.getElementById("kpiMonthIncome").textContent =
        `${summary.period.month_label}: ${formatINR(summary.monthly.income)}`;

      document.getElementById("kpiTotalExpenses").textContent = formatINR(summary.all_time.total_expenses);
      document.getElementById("kpiMonthExpenses").textContent =
        `${summary.period.month_label}: ${formatINR(summary.monthly.expenses)}`;

      const balEl = document.getElementById("kpiAvailableBalance");
      balEl.textContent = formatINR(summary.all_time.available_balance);
      balEl.className = `kpi-value ${summary.all_time.available_balance >= 0 ? "positive" : "negative"}`;
      document.getElementById("kpiBalanceMeta").textContent =
        `${summary.all_time.transaction_count} total saved transactions`;

      const budgetEl = document.getElementById("kpiMonthlyBudget");
      const budgetMeta = document.getElementById("kpiBudgetMeta");
      const remEl = document.getElementById("kpiRemainingBudget");
      const remMeta = document.getElementById("kpiRemainingMeta");

      if (summary.monthly.has_budget) {
        budgetEl.textContent = formatINR(summary.monthly.budget);
        budgetMeta.textContent = `${summary.period.month_label} target`;

        remEl.textContent = formatINR(summary.monthly.remaining_budget);
        remEl.className = `kpi-value ${summary.monthly.remaining_budget >= 0 ? "positive" : "negative"}`;
        remMeta.textContent = `${summary.monthly.budget_percent_used}% of monthly budget used`;
      } else {
        budgetEl.textContent = "Not Set";
        budgetMeta.innerHTML = `<a href="/budget" style="color:var(--primary);text-decoration:underline;">Set monthly budget</a>`;
        remEl.textContent = "—";
        remEl.className = "kpi-value";
        remMeta.textContent = `Spent ${formatINR(summary.monthly.expenses)} this month`;
      }

      document.getElementById("dashPeriodLabel").textContent =
        `Monthly Income vs Expenses (${year})`;

      // Alerts
      renderBudgetAlerts("dashAlerts", summary.budget_overview.alerts);

      // Trend Chart
      const trend = report.monthly_trend || [];
      renderChart("dashTrendChart", {
        type: "bar",
        data: {
          labels: trend.map((m) => m.label),
          datasets: [
            {
              label: "Income",
              data: trend.map((m) => m.income),
              backgroundColor: "rgba(16, 185, 129, 0.85)",
              borderRadius: 6,
            },
            {
              label: "Expenses",
              data: trend.map((m) => m.expenses),
              backgroundColor: "rgba(37, 99, 235, 0.85)",
              borderRadius: 6,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { position: "top" },
            tooltip: {
              callbacks: {
                label: (ctx) => `${ctx.dataset.label}: ${formatINR(ctx.parsed.y)}`,
              },
            },
          },
          scales: {
            y: {
              beginAtZero: true,
              ticks: { callback: (v) => `₹${Number(v).toLocaleString("en-IN")}` },
            },
          },
        },
      });

      // Category Doughnut Chart
      const cats = summary.category_breakdown || [];
      if (cats.length > 0) {
        renderChart("dashCategoryChart", {
          type: "doughnut",
          data: {
            labels: cats.map((c) => c.category_name),
            datasets: [
              {
                data: cats.map((c) => c.amount),
                backgroundColor: cats.map((c) => c.category_color),
                borderWidth: 2,
                borderColor: "#ffffff",
              },
            ],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
              legend: { position: "bottom" },
              tooltip: {
                callbacks: {
                  label: (ctx) => `${ctx.label}: ${formatINR(ctx.parsed)}`,
                },
              },
            },
          },
        });
      } else {
        renderChart("dashCategoryChart", {
          type: "doughnut",
          data: {
            labels: ["No Expenses"],
            datasets: [{ data: [1], backgroundColor: ["#e2e8f0"] }],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
              legend: { position: "bottom" },
              tooltip: { enabled: false },
            },
          },
        });
      }

      // Recent Transactions
      const tbody = document.getElementById("dashRecentBody");
      const recents = summary.recent_transactions || [];
      if (recents.length === 0) {
        tbody.innerHTML = `<tr><td colspan="5" class="empty-state">No transactions recorded yet.</td></tr>`;
      } else {
        tbody.innerHTML = recents
          .map((tx) => {
            const typeBadge = tx.type === "Income" ? "badge-income" : "badge-expense";
            const sampleTag = tx.is_sample ? `<span class="badge badge-sample">Sample</span>` : "";
            const amtSign = tx.type === "Income" ? "+" : "-";
            const amtColor = tx.type === "Income" ? "var(--accent-green)" : "var(--accent-red)";
            return `
              <tr>
                <td>${escapeHtml(tx.transaction_date)}</td>
                <td>${escapeHtml(tx.description)}${sampleTag}</td>
                <td><span class="cat-dot" style="background:${escapeHtml(tx.category_color)}"></span>${escapeHtml(tx.category_name)}</td>
                <td><span class="badge ${typeBadge}">${escapeHtml(tx.type)}</span></td>
                <td class="text-right" style="font-weight:700;color:${amtColor}">${amtSign}${formatINR(tx.amount)}</td>
              </tr>
            `;
          })
          .join("");
      }

      // Insights
      renderInsightsList("dashInsights", summary.insights);
    } catch (err) {
      showAlert("dashAlerts", err.message, "danger");
    }
  }

  monthSelect.addEventListener("change", refreshDashboard);
  yearSelect.addEventListener("change", refreshDashboard);
  await refreshDashboard();
}

/* -------------------------------------------------------------------------- */
/* Page 2: Transactions (Filter, Edit Modal, Delete)                          */
/* -------------------------------------------------------------------------- */

async function initTransactionsPage() {
  const searchEl = document.getElementById("filterSearch");
  const typeEl = document.getElementById("filterType");
  const catEl = document.getElementById("filterCategory");
  const monthEl = document.getElementById("filterMonth");
  const yearEl = document.getElementById("filterYear");
  const resetBtn = document.getElementById("resetFiltersBtn");

  // Populate filter dropdowns
  for (let m = 1; m <= 12; m++) {
    const opt = document.createElement("option");
    opt.value = String(m);
    opt.textContent = MONTH_NAMES[m];
    monthEl.appendChild(opt);
  }
  const currYear = new Date().getFullYear();
  for (let y = currYear + 1; y >= currYear - 4; y--) {
    const opt = document.createElement("option");
    opt.value = String(y);
    opt.textContent = String(y);
    yearEl.appendChild(opt);
  }

  try {
    const catRes = await apiRequest("/api/categories");
    for (const c of catRes.categories || []) {
      const opt = document.createElement("option");
      opt.value = String(c.id);
      opt.textContent = `${c.name} (${c.type})`;
      catEl.appendChild(opt);
    }
  } catch (err) {
    showAlert("txFeedback", err.message, "danger");
  }

  // Modal Elements
  const modal = document.getElementById("editTxModal");
  const editForm = document.getElementById("editTxForm");
  const editIdEl = document.getElementById("editTxId");
  const editTypeEl = document.getElementById("editTxType");
  const editTypeExpBtn = document.getElementById("editTypeExpense");
  const editTypeIncBtn = document.getElementById("editTypeIncome");
  const editAmountEl = document.getElementById("editTxAmount");
  const editDateEl = document.getElementById("editTxDate");
  const editCatEl = document.getElementById("editTxCategory");
  const editDescEl = document.getElementById("editTxDescription");

  let currentTransactions = [];

  async function openEditModal(tx) {
    clearAlert("editModalAlert");
    editIdEl.value = tx.id;
    editAmountEl.value = Number(tx.amount).toFixed(2);
    editDateEl.value = tx.transaction_date;
    editDescEl.value = tx.description;
    setTypeToggleState(tx.type, editTypeExpBtn, editTypeIncBtn, editTypeEl);
    await loadCategoriesIntoSelect(editCatEl, tx.type, tx.category_id);
    modal.classList.add("open");
  }

  function closeEditModal() {
    modal.classList.remove("open");
  }

  editTypeExpBtn.addEventListener("click", async () => {
    setTypeToggleState("Expense", editTypeExpBtn, editTypeIncBtn, editTypeEl);
    await loadCategoriesIntoSelect(editCatEl, "Expense");
  });
  editTypeIncBtn.addEventListener("click", async () => {
    setTypeToggleState("Income", editTypeExpBtn, editTypeIncBtn, editTypeEl);
    await loadCategoriesIntoSelect(editCatEl, "Income");
  });
  document.getElementById("closeEditModalBtn").addEventListener("click", closeEditModal);
  document.getElementById("cancelEditBtn").addEventListener("click", closeEditModal);
  modal.addEventListener("click", (e) => {
    if (e.target === modal) closeEditModal();
  });

  async function loadTransactions() {
    const params = new URLSearchParams();
    if (searchEl.value.trim()) params.set("search", searchEl.value.trim());
    if (typeEl.value) params.set("type", typeEl.value);
    if (catEl.value) params.set("category_id", catEl.value);
    if (monthEl.value) params.set("month", monthEl.value);
    if (yearEl.value) params.set("year", yearEl.value);

    try {
      const data = await apiRequest(`/api/transactions?${params.toString()}`);
      currentTransactions = data.transactions || [];

      document.getElementById("txCount").textContent = String(data.count);
      document.getElementById("txFilteredIncome").textContent = formatINR(data.totals.income);
      document.getElementById("txFilteredExpense").textContent = formatINR(data.totals.expense);
      const netEl = document.getElementById("txFilteredNet");
      netEl.textContent = formatINR(data.totals.net);
      netEl.className = `kpi-value ${data.totals.net >= 0 ? "positive" : "negative"}`;

      const tbody = document.getElementById("txTableBody");
      if (currentTransactions.length === 0) {
        tbody.innerHTML = `<tr><td colspan="6" class="empty-state">No matching transactions found.</td></tr>`;
        return;
      }

      tbody.innerHTML = currentTransactions
        .map((tx) => {
          const badge = tx.type === "Income" ? "badge-income" : "badge-expense";
          const sampleTag = tx.is_sample ? `<span class="badge badge-sample">Sample</span>` : "";
          const sign = tx.type === "Income" ? "+" : "-";
          const color = tx.type === "Income" ? "var(--accent-green)" : "var(--accent-red)";
          return `
            <tr data-tx-id="${tx.id}">
              <td>${escapeHtml(tx.transaction_date)}</td>
              <td>${escapeHtml(tx.description)}${sampleTag}</td>
              <td><span class="cat-dot" style="background:${escapeHtml(tx.category_color)}"></span>${escapeHtml(tx.category_name)}</td>
              <td><span class="badge ${badge}">${escapeHtml(tx.type)}</span></td>
              <td class="text-right" style="font-weight:700;color:${color}">${sign}${formatINR(tx.amount)}</td>
              <td class="text-right" style="white-space:nowrap;">
                <button type="button" class="btn btn-secondary btn-sm btn-edit" data-id="${tx.id}">Edit</button>
                <button type="button" class="btn btn-danger btn-sm btn-delete" data-id="${tx.id}">Delete</button>
              </td>
            </tr>
          `;
        })
        .join("");
    } catch (err) {
      showAlert("txFeedback", err.message, "danger");
    }
  }

  document.getElementById("txTableBody").addEventListener("click", async (e) => {
    const editBtn = e.target.closest(".btn-edit");
    if (editBtn) {
      const id = Number(editBtn.dataset.id);
      const tx = currentTransactions.find((t) => t.id === id);
      if (tx) await openEditModal(tx);
      return;
    }

    const delBtn = e.target.closest(".btn-delete");
    if (delBtn) {
      const id = Number(delBtn.dataset.id);
      const tx = currentTransactions.find((t) => t.id === id);
      const label = tx ? `"${tx.description}" (${formatINR(tx.amount)})` : `#${id}`;
      if (!window.confirm(`Delete transaction ${label}?`)) return;
      try {
        await apiRequest(`/api/transactions/${id}`, { method: "DELETE" });
        showAlert("txFeedback", "Transaction deleted successfully.", "success");
        await loadTransactions();
      } catch (err) {
        showAlert("txFeedback", err.message, "danger");
      }
    }
  });

  editForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearAlert("editModalAlert");
    const id = Number(editIdEl.value);
    const payload = {
      type: editTypeEl.value,
      amount: editAmountEl.value,
      category_id: editCatEl.value,
      description: editDescEl.value.trim(),
      transaction_date: editDateEl.value,
    };

    try {
      await apiRequest(`/api/transactions/${id}`, {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      closeEditModal();
      showAlert("txFeedback", "Transaction updated successfully.", "success");
      await loadTransactions();
    } catch (err) {
      showAlert("editModalAlert", err.message, "danger");
    }
  });

  let searchTimer = null;
  searchEl.addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(loadTransactions, 200);
  });
  [typeEl, catEl, monthEl, yearEl].forEach((el) =>
    el.addEventListener("change", loadTransactions)
  );
  resetBtn.addEventListener("click", () => {
    searchEl.value = "";
    typeEl.value = "";
    catEl.value = "";
    monthEl.value = "";
    yearEl.value = "";
    loadTransactions();
  });

  await loadTransactions();
}

/* -------------------------------------------------------------------------- */
/* Page 3: Add Transaction                                                    */
/* -------------------------------------------------------------------------- */

async function initAddTransactionPage() {
  const form = document.getElementById("addTxForm");
  const expBtn = document.getElementById("addTypeExpense");
  const incBtn = document.getElementById("addTypeIncome");
  const typeInput = document.getElementById("addTxType");
  const amountInput = document.getElementById("addTxAmount");
  const dateInput = document.getElementById("addTxDate");
  const catSelect = document.getElementById("addTxCategory");
  const descInput = document.getElementById("addTxDescription");

  dateInput.value = todayISO();

  async function switchType(type) {
    setTypeToggleState(type, expBtn, incBtn, typeInput);
    try {
      await loadCategoriesIntoSelect(catSelect, type);
    } catch (err) {
      showAlert("addTxAlert", err.message, "danger");
    }
  }

  async function refreshRecentAdded() {
    const listEl = document.getElementById("recentAddedList");
    try {
      const data = await apiRequest("/api/transactions?limit=5");
      const items = data.transactions || [];
      if (items.length === 0) {
        listEl.innerHTML = `<div class="empty-state">No transactions saved yet.</div>`;
        return;
      }
      listEl.innerHTML = items
        .map((tx) => {
          const sign = tx.type === "Income" ? "+" : "-";
          const cls = tx.type === "Income" ? "success" : "";
          const sample = tx.is_sample ? `<span class="badge badge-sample">Sample</span>` : "";
          return `
            <div class="insight-item ${cls}">
              <div class="insight-title" style="display:flex;justify-content:space-between;gap:8px;">
                <span>${escapeHtml(tx.description)}${sample}</span>
                <span>${sign}${formatINR(tx.amount)}</span>
              </div>
              <div class="insight-detail">${escapeHtml(tx.category_name)} • ${escapeHtml(tx.transaction_date)}</div>
            </div>
          `;
        })
        .join("");
    } catch (err) {
      listEl.innerHTML = `<div class="empty-state">${escapeHtml(err.message)}</div>`;
    }
  }

  expBtn.addEventListener("click", () => switchType("Expense"));
  incBtn.addEventListener("click", () => switchType("Income"));

  document.getElementById("resetAddFormBtn").addEventListener("click", () => {
    clearAlert("addTxAlert");
    setTimeout(() => {
      dateInput.value = todayISO();
      switchType("Expense");
    }, 0);
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearAlert("addTxAlert");

    const amountVal = Number(amountInput.value);
    if (!amountInput.value || Number.isNaN(amountVal) || amountVal <= 0) {
      showAlert("addTxAlert", "Please enter a valid positive amount greater than 0.", "danger");
      return;
    }
    if (!descInput.value.trim()) {
      showAlert("addTxAlert", "Please enter a transaction description.", "danger");
      return;
    }
    if (!dateInput.value) {
      showAlert("addTxAlert", "Please select a valid transaction date.", "danger");
      return;
    }

    const payload = {
      type: typeInput.value,
      amount: amountInput.value,
      category_id: catSelect.value,
      description: descInput.value.trim(),
      transaction_date: dateInput.value,
    };

    try {
      const res = await apiRequest("/api/transactions", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      showAlert(
        "addTxAlert",
        `${res.message} (${res.transaction.type}: ${formatINR(res.transaction.amount)} in ${res.transaction.category_name})`,
        "success"
      );
      amountInput.value = "";
      descInput.value = "";
      dateInput.value = todayISO();
      await refreshRecentAdded();
    } catch (err) {
      showAlert("addTxAlert", err.message, "danger");
    }
  });

  await switchType("Expense");
  await refreshRecentAdded();
}

/* -------------------------------------------------------------------------- */
/* Page 4: Budget Management                                                  */
/* -------------------------------------------------------------------------- */

async function initBudgetPage() {
  const monthSelect = document.getElementById("budgetMonthSelect");
  const yearSelect = document.getElementById("budgetYearSelect");
  populateMonthYearSelectors(monthSelect, yearSelect);

  const catSelect = document.getElementById("catBudgetCategory");
  const overallAmountInput = document.getElementById("overallBudgetAmount");
  const catAmountInput = document.getElementById("catBudgetAmount");

  try {
    await loadCategoriesIntoSelect(catSelect, "Expense");
  } catch (err) {
    showAlert("budgetAlerts", err.message, "danger");
  }

  async function loadBudgets() {
    const month = monthSelect.value;
    const year = yearSelect.value;
    try {
      const data = await apiRequest(`/api/budgets?year=${year}&month=${month}`);
      renderBudgetAlerts("budgetAlerts", data.alerts);
      document.getElementById("overallBudgetSubtitle").textContent =
        `Target spending limit for ${data.month_label}`;
      document.getElementById("catBudgetSummaryMeta").textContent =
        `Total category budgets allocated: ${formatINR(data.allocated_category)} • Total spent: ${formatINR(data.total_spent)}`;

      // Overall budget panel
      const overallEl = document.getElementById("overallBudgetStatus");
      if (data.overall_budget) {
        const ob = data.overall_budget;
        const barPct = Math.min(ob.percent_used, 100);
        const remLabel =
          ob.remaining >= 0
            ? `${formatINR(ob.remaining)} remaining`
            : `${formatINR(Math.abs(ob.remaining))} over budget`;
        overallAmountInput.value = Number(ob.amount).toFixed(2);
        overallEl.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
            <strong>${formatINR(ob.spent)} spent of ${formatINR(ob.amount)}</strong>
            <span class="badge badge-${escapeHtml(ob.status)}">${ob.percent_used}% used</span>
          </div>
          <div class="progress-track" style="margin-bottom:8px;">
            <div class="progress-fill ${escapeHtml(ob.status)}" style="width:${barPct}%"></div>
          </div>
          <div style="font-size:0.84rem;color:var(--text-secondary);">${escapeHtml(remLabel)}</div>
        `;
      } else {
        overallAmountInput.value = "";
        overallEl.innerHTML = `
          <div class="alert alert-info">
            <span>No overall budget set for ${escapeHtml(data.month_label)} yet. Total spent so far: ${formatINR(data.total_spent)}.</span>
          </div>
        `;
      }

      // Category budgets grid
      const grid = document.getElementById("categoryBudgetsGrid");
      const list = data.category_budgets || [];
      if (list.length === 0) {
        grid.innerHTML = `<div class="empty-state">No category budgets configured for ${escapeHtml(data.month_label)}.</div>`;
      } else {
        grid.innerHTML = list
          .map((b) => {
            const barPct = Math.min(b.percent_used, 100);
            const remText =
              b.remaining >= 0
                ? `${formatINR(b.remaining)} left`
                : `Overspent by ${formatINR(Math.abs(b.remaining))}`;
            return `
              <article class="budget-card">
                <div class="budget-card-top">
                  <div style="font-weight:700;">
                    <span class="cat-dot" style="background:${escapeHtml(b.category_color)}"></span>
                    ${escapeHtml(b.category_name)}
                  </div>
                  <span class="badge badge-${escapeHtml(b.status)}">${b.percent_used}%</span>
                </div>
                <div class="progress-track">
                  <div class="progress-fill ${escapeHtml(b.status)}" style="width:${barPct}%"></div>
                </div>
                <div class="budget-numbers">
                  <span>Spent: <strong>${formatINR(b.spent)}</strong></span>
                  <span>Limit: <strong>${formatINR(b.amount)}</strong></span>
                </div>
                <div style="display:flex;justify-content:space-between;align-items:center;margin-top:4px;">
                  <span style="font-size:0.82rem;color:${b.remaining >= 0 ? "var(--accent-green)" : "var(--accent-red)"};font-weight:600;">
                    ${escapeHtml(remText)}
                  </span>
                  <div style="display:flex;gap:6px;">
                    <button type="button" class="btn btn-secondary btn-sm btn-prefill-budget" data-cat-id="${b.category_id}" data-amount="${b.amount}">Edit</button>
                    <button type="button" class="btn btn-danger btn-sm btn-del-budget" data-budget-id="${b.id}" data-label="${escapeHtml(b.category_name)}">Delete</button>
                  </div>
                </div>
              </article>
            `;
          })
          .join("");
      }

      // Unbudgeted spending section
      const unSection = document.getElementById("unbudgetedSection");
      const unList = document.getElementById("unbudgetedList");
      const unbudgeted = data.unbudgeted_spending || [];
      if (unbudgeted.length > 0) {
        unSection.style.display = "block";
        unList.innerHTML = unbudgeted
          .map(
            (u) => `
            <article class="budget-card">
              <div class="budget-card-top">
                <div style="font-weight:700;">
                  <span class="cat-dot" style="background:${escapeHtml(u.category_color)}"></span>
                  ${escapeHtml(u.category_name)}
                </div>
                <button type="button" class="btn btn-secondary btn-sm btn-quick-set" data-cat-id="${u.category_id}">Set Budget</button>
              </div>
              <div style="font-size:0.86rem;color:var(--text-secondary);">
                Spent this month: <strong>${formatINR(u.spent)}</strong> (no budget limit set)
              </div>
            </article>
          `
          )
          .join("");
      } else {
        unSection.style.display = "none";
      }
    } catch (err) {
      showAlert("budgetAlerts", err.message, "danger");
    }
  }

  document.getElementById("overallBudgetForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    clearAlert("catBudgetAlert");
    try {
      await apiRequest("/api/budgets", {
        method: "POST",
        body: JSON.stringify({
          year: yearSelect.value,
          month: monthSelect.value,
          category_id: null,
          amount: overallAmountInput.value,
        }),
      });
      await loadBudgets();
    } catch (err) {
      showAlert("budgetAlerts", err.message, "danger");
    }
  });

  document.getElementById("categoryBudgetForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    clearAlert("catBudgetAlert");
    try {
      const res = await apiRequest("/api/budgets", {
        method: "POST",
        body: JSON.stringify({
          year: yearSelect.value,
          month: monthSelect.value,
          category_id: catSelect.value,
          amount: catAmountInput.value,
        }),
      });
      showAlert("catBudgetAlert", res.message || "Category budget saved.", "success");
      catAmountInput.value = "";
      await loadBudgets();
    } catch (err) {
      showAlert("catBudgetAlert", err.message, "danger");
    }
  });

  document.getElementById("categoryBudgetsGrid").addEventListener("click", async (e) => {
    const prefillBtn = e.target.closest(".btn-prefill-budget");
    if (prefillBtn) {
      catSelect.value = prefillBtn.dataset.catId;
      catAmountInput.value = Number(prefillBtn.dataset.amount).toFixed(2);
      catAmountInput.focus();
      return;
    }

    const delBtn = e.target.closest(".btn-del-budget");
    if (delBtn) {
      const id = Number(delBtn.dataset.budgetId);
      if (!window.confirm(`Remove budget for ${delBtn.dataset.label}?`)) return;
      try {
        await apiRequest(`/api/budgets/${id}`, { method: "DELETE" });
        await loadBudgets();
      } catch (err) {
        showAlert("budgetAlerts", err.message, "danger");
      }
    }
  });

  document.getElementById("unbudgetedList").addEventListener("click", (e) => {
    const btn = e.target.closest(".btn-quick-set");
    if (btn) {
      catSelect.value = btn.dataset.catId;
      catAmountInput.focus();
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  });

  monthSelect.addEventListener("change", loadBudgets);
  yearSelect.addEventListener("change", loadBudgets);
  await loadBudgets();
}

/* -------------------------------------------------------------------------- */
/* Page 5: Reports & Analytics                                                */
/* -------------------------------------------------------------------------- */

async function initReportsPage() {
  const monthSelect = document.getElementById("reportMonthSelect");
  const yearSelect = document.getElementById("reportYearSelect");
  populateMonthYearSelectors(monthSelect, yearSelect, {
    includeAllMonth: true,
    allMonthLabel: "Full Year (All Months)",
  });

  async function refreshReports() {
    const month = monthSelect.value;
    const year = yearSelect.value;

    try {
      const data = await apiRequest(`/api/reports?year=${year}&month=${month}`);

      document.getElementById("repIncome").textContent = formatINR(data.summary.income);
      document.getElementById("repPeriodLabel").textContent = data.period.label;
      document.getElementById("repExpenses").textContent = formatINR(data.summary.expenses);
      document.getElementById("repTxCount").textContent = `${data.summary.transaction_count} transactions`;

      const netEl = document.getElementById("repNet");
      netEl.textContent = formatINR(data.summary.net);
      netEl.className = `kpi-value ${data.summary.net >= 0 ? "positive" : "negative"}`;
      document.getElementById("repSavingsRate").textContent = `${data.summary.savings_rate}%`;

      document.getElementById("repYearLabel1").textContent = `12-month comparison for ${year}`;
      document.getElementById("repCatLabel").textContent = `Expenses in ${data.period.label}`;
      document.getElementById("repYearLabel2").textContent = `Monthly spending across ${year}`;
      document.getElementById("repSummaryYearLabel").textContent = `Monthly financial summary for ${year}`;

      const trend = data.monthly_trend || [];

      // Chart 1: Monthly Income vs Expenses
      renderChart("repIncomeExpenseChart", {
        type: "bar",
        data: {
          labels: trend.map((m) => m.label),
          datasets: [
            {
              label: "Income",
              data: trend.map((m) => m.income),
              backgroundColor: "rgba(16, 185, 129, 0.85)",
              borderRadius: 5,
            },
            {
              label: "Expenses",
              data: trend.map((m) => m.expenses),
              backgroundColor: "rgba(220, 38, 38, 0.78)",
              borderRadius: 5,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { position: "top" },
            tooltip: {
              callbacks: {
                label: (ctx) => `${ctx.dataset.label}: ${formatINR(ctx.parsed.y)}`,
              },
            },
          },
          scales: {
            y: {
              beginAtZero: true,
              ticks: { callback: (v) => `₹${Number(v).toLocaleString("en-IN")}` },
            },
          },
        },
      });

      // Chart 2: Category-wise Expense Pie Chart
      const cats = data.category_breakdown || [];
      if (cats.length > 0) {
        renderChart("repCategoryPieChart", {
          type: "pie",
          data: {
            labels: cats.map((c) => c.category_name),
            datasets: [
              {
                data: cats.map((c) => c.amount),
                backgroundColor: cats.map((c) => c.category_color),
                borderColor: "#ffffff",
                borderWidth: 2,
              },
            ],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
              legend: { position: "bottom" },
              tooltip: {
                callbacks: {
                  label: (ctx) => {
                    const item = cats[ctx.dataIndex];
                    return `${ctx.label}: ${formatINR(ctx.parsed)} (${item.percentage}%)`;
                  },
                },
              },
            },
          },
        });
      } else {
        renderChart("repCategoryPieChart", {
          type: "pie",
          data: {
            labels: ["No Expenses Recorded"],
            datasets: [{ data: [1], backgroundColor: ["#e2e8f0"] }],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { tooltip: { enabled: false } },
          },
        });
      }

      // Chart 3: Monthly Spending Bar Chart
      renderChart("repMonthlySpendingChart", {
        type: "bar",
        data: {
          labels: trend.map((m) => m.label),
          datasets: [
            {
              label: "Monthly Spending",
              data: trend.map((m) => m.expenses),
              backgroundColor: "rgba(37, 99, 235, 0.85)",
              borderRadius: 6,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { display: false },
            tooltip: {
              callbacks: {
                label: (ctx) => `Spent: ${formatINR(ctx.parsed.y)}`,
              },
            },
          },
          scales: {
            y: {
              beginAtZero: true,
              ticks: { callback: (v) => `₹${Number(v).toLocaleString("en-IN")}` },
            },
          },
        },
      });

      // Insights
      renderInsightsList("repInsights", data.insights);

      // Highest Spending Categories Table
      const topBody = document.getElementById("repTopCategoriesBody");
      if (cats.length === 0) {
        topBody.innerHTML = `<tr><td colspan="4" class="empty-state">No expenses recorded in ${escapeHtml(data.period.label)}.</td></tr>`;
      } else {
        topBody.innerHTML = cats
          .map(
            (c) => `
            <tr>
              <td>
                <span class="cat-dot" style="background:${escapeHtml(c.category_color)}"></span>
                <strong>${escapeHtml(c.category_name)}</strong>
              </td>
              <td>${c.tx_count}</td>
              <td class="text-right" style="font-weight:700;">${formatINR(c.amount)}</td>
              <td class="text-right">${c.percentage}%</td>
            </tr>
          `
          )
          .join("");
      }

      // Monthly Financial Summaries Table
      const sumBody = document.getElementById("repMonthlySummaryBody");
      const activeMonths = trend.filter((m) => m.income > 0 || m.expenses > 0);
      if (activeMonths.length === 0) {
        sumBody.innerHTML = `<tr><td colspan="4" class="empty-state">No transactions recorded in ${escapeHtml(year)}.</td></tr>`;
      } else {
        sumBody.innerHTML = activeMonths
          .map((m) => {
            const netColor = m.net >= 0 ? "var(--accent-green)" : "var(--accent-red)";
            return `
              <tr>
                <td><strong>${escapeHtml(m.month_name)}</strong></td>
                <td class="text-right" style="color:var(--accent-green);">${formatINR(m.income)}</td>
                <td class="text-right" style="color:var(--accent-red);">${formatINR(m.expenses)}</td>
                <td class="text-right" style="font-weight:700;color:${netColor};">${formatINR(m.net)}</td>
              </tr>
            `;
          })
          .join("");
      }
    } catch (err) {
      document.getElementById("repInsights").innerHTML =
        `<div class="alert alert-danger"><span>${escapeHtml(err.message)}</span></div>`;
    }
  }

  monthSelect.addEventListener("change", refreshReports);
  yearSelect.addEventListener("change", refreshReports);
  await refreshReports();
}

/* -------------------------------------------------------------------------- */
/* Bootstrap                                                                  */
/* -------------------------------------------------------------------------- */

document.addEventListener("DOMContentLoaded", () => {
  initSidebarDrawer();
  const page = document.body.dataset.page;
  if (page === "dashboard") initDashboardPage();
  else if (page === "transactions") initTransactionsPage();
  else if (page === "add_transaction") initAddTransactionPage();
  else if (page === "budget") initBudgetPage();
  else if (page === "reports") initReportsPage();
});
