let categoryChartInstance = null;
let dailyTrendChartInstance = null;
let dailyRecordsCache = [];
let editingOrigExpenseCurrency = "MYR";
let expenseCategoriesCache = [];
let expenseSortKey = "";
let expenseSortDirection = 1;

function formatMYR(val) {
    return new Intl.NumberFormat("en-MY", {
        style: "currency",
        currency: "MYR",
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    }).format(parseFloat(val || 0));
}

function formatExpenseCurrency(val, currency = "MYR") {
    const curr = String(currency || "MYR").toUpperCase();
    return new Intl.NumberFormat(curr === "INR" ? "en-IN" : "en-MY", {
        style: "currency",
        currency: curr,
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    }).format(parseFloat(val || 0));
}

const MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December"
];

function getCategoryColorsFromCSS(categories) {
    const styles = getComputedStyle(document.documentElement);
    const fallback = styles.getPropertyValue("--cat-color-default").trim() || "#94a3b8";

    return categories.map(cat => {
        const varName = `--cat-color-${cat.toLowerCase().replace(/\s+/g, "_")}`;
        return styles.getPropertyValue(varName).trim() || fallback;
    });
}


document.addEventListener("DOMContentLoaded", () => {
    const today = new Date();
    const currentYear = today.getFullYear();
    const currentMonthName = MONTH_NAMES[today.getMonth()];

    const yearSelect = document.getElementById("expYearSelect");
    const monthSelect = document.getElementById("expMonthSelect");
    const currencyFilter = document.getElementById("expCurrencyFilter");

    // 1. Populate Year dropdown & default to current Year/Month
    for (let y = currentYear - 5; y <= currentYear + 1; y++) {
        const opt = document.createElement("option");
        opt.value = y;
        opt.textContent = y;
        yearSelect.appendChild(opt);
    }
    yearSelect.value = currentYear;
    monthSelect.value = currentMonthName;

    // Set today's date automatically
    const dateInput = document.getElementById("expenseDate");
    if (dateInput) dateInput.valueAsDate = today;

    // Reload table & charts when top Year or Month dropdown changes
    const handlePeriodChange = () => {
        resetExpenseForm(true);
        const selYear = parseInt(yearSelect.value, 10);
        const selMonthIndex = MONTH_NAMES.indexOf(monthSelect.value);

        if (selYear === currentYear && selMonthIndex === today.getMonth()) {
            dateInput.valueAsDate = new Date();
        } else {
            dateInput.value = `${selYear}-${String(selMonthIndex + 1).padStart(2, "0")}-01`;
        }
        loadDashboardData();
    };

    yearSelect.addEventListener("change", handlePeriodChange);
    monthSelect.addEventListener("change", handlePeriodChange);
    currencyFilter.addEventListener("change", loadDashboardData);
    document.getElementById("expensesTableHeaderRow").addEventListener("click", event => {
        const sortButton = event.target.closest("[data-sort-key]");
        if (!sortButton) return;
        const nextKey = sortButton.dataset.sortKey;
        if (expenseSortKey === nextKey) {
            expenseSortDirection *= -1;
        } else {
            expenseSortKey = nextKey;
            expenseSortDirection = 1;
        }
        const selectedCurrency = currencyFilter.value;
        const filteredRecords = selectedCurrency === "ALL"
            ? dailyRecordsCache
            : dailyRecordsCache.filter(row => (row.Currency || "MYR").toUpperCase() === selectedCurrency);
        renderTable(expenseCategoriesCache, filteredRecords);
    });

    // 2. Load existing records from Excel on page open
    loadDashboardData();

    // When editing a date, changing Category auto-loads that category's current RM amount
    document.getElementById("expenseCategory").addEventListener("change", () => {
        const editDate = document.getElementById("editExpenseDate").value;
        if (editDate) {
            const curr = document.getElementById("expenseCurrency").value;
            const row = dailyRecordsCache.find(r => r.Date === editDate && (r.Currency || "MYR") === curr);
            const cat = document.getElementById("expenseCategory").value;
            document.getElementById("expenseAmount").value = row ? (parseFloat(row[cat]) || 0) : "";
        }
    });

    // 3. Handle Save / Update button click
    document.getElementById("expenseForm").addEventListener("submit", async (e) => {
        e.preventDefault();
        const feedback = document.getElementById("feedbackMsg");
        const editDate = document.getElementById("editExpenseDate").value;
        const isEdit = editDate !== "";

        const payload = {
            date: document.getElementById("expenseDate").value,
            category: document.getElementById("expenseCategory").value,
            currency: document.getElementById("expenseCurrency").value,
            orig_currency: editingOrigExpenseCurrency,
            amount: parseFloat(document.getElementById("expenseAmount").value || 0)
        };

        feedback.textContent = isEdit ? `Updating ${payload.date}...` : "Saving to Excel...";
        feedback.className = "feedback";

        try {
            const response = await fetch("/api/expenses", {
                method: isEdit ? "PUT" : "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });
            const data = await response.json();

            if (data.status === "success") {
                feedback.textContent = isEdit
                    ? `Updated ${data.result.date} (${data.result.category}: ${formatExpenseCurrency(data.result.updated_category_total, data.result.currency)} | Day Total: ${formatExpenseCurrency(data.result.total_amt_in_day, data.result.currency)})!`
                    : `Saved ${data.result.currency}! ${data.result.category} total for ${data.result.date}: ${formatExpenseCurrency(data.result.updated_category_total, data.result.currency)} (Day Total: ${formatExpenseCurrency(data.result.total_amt_in_day, data.result.currency)})`;
                feedback.className = "feedback success";

                // Sync top Year & Month dropdowns to the saved record's date
                const [savedYear, savedMonthNum] = payload.date.split("-");
                yearSelect.value = parseInt(savedYear, 10);
                monthSelect.value = MONTH_NAMES[parseInt(savedMonthNum, 10) - 1];

                resetExpenseForm(false);
                loadDashboardData();
            } else {
                feedback.textContent = data.message;
                feedback.className = "feedback error";
            }
        } catch (err) {
            feedback.textContent = "Server error. Make sure the app is running.";
            feedback.className = "feedback error";
        }
    });

    // 4. Handle Clear button click
    document.getElementById("clearBtn").addEventListener("click", () => resetExpenseForm(true));
});

async function loadDashboardData() {
    try {
        const year = document.getElementById("expYearSelect").value;
        const month = document.getElementById("expMonthSelect").value;

        const badge = document.getElementById("currentMonthBadge");
        if (badge) badge.textContent = `${month} ${year}`;

        const res = await fetch(`/api/expenses?year=${encodeURIComponent(year)}&month=${encodeURIComponent(month)}`);
        const json = await res.json();

        if (json.status !== "success") {
            document.getElementById("feedbackMsg").textContent = json.message;
            document.getElementById("feedbackMsg").className = "feedback error";
            return;
        }

        const {
            file_path,
            categories,
            daily_records,
            category_totals,
            category_totals_inr
        } = json.data;
        dailyRecordsCache = daily_records || [];
        expenseCategoriesCache = categories || [];
        document.getElementById("activeFilePath").textContent = file_path.split("\\").slice(-3).join(" \\ ");

        const selectedCurrency = document.getElementById("expCurrencyFilter").value;
        const filteredRecords = selectedCurrency === "ALL"
            ? daily_records
            : daily_records.filter(row => (row.Currency || "MYR").toUpperCase() === selectedCurrency);
        const filteredCategoryTotals = selectedCurrency === "INR"
            ? category_totals_inr
            : category_totals;

        renderTable(categories, filteredRecords);
        renderCharts(categories, filteredCategoryTotals || {}, filteredRecords, selectedCurrency);
    } catch (err) {
        console.error("Failed to load dashboard data:", err);
    }
}


function renderTable(categories, records) {
    const tbody = document.getElementById("expensesTableBody");
    const headerRow = document.getElementById("expensesTableHeaderRow");
    const columns = [
        ["Date", "Date"],
        ["Currency", "Currency"],
        ...categories.map(category => [category, category]),
        ["Total Amt In Day", "Total_Amt_In_Day"],
        ["Total Aggregated Amt", "Total_Aggregated_Amt"]
    ];
    headerRow.innerHTML = columns.map(([label, key]) => renderExpenseSortHeader(label, key)).join("")
        + "<th>Actions</th>";
    tbody.innerHTML = "";

    if (records.length === 0) {
        tbody.innerHTML = `<tr><td colspan="${categories.length + 5}">No expenses logged for this month yet.</td></tr>`;
        return;
    }

    const sortedRecords = [...records].sort((a, b) => {
        const aValue = getExpenseSortValue(a, expenseSortKey);
        const bValue = getExpenseSortValue(b, expenseSortKey);
        if (aValue === null) return bValue === null ? 0 : 1;
        if (bValue === null) return -1;
        const comparison = typeof aValue === "number" && typeof bValue === "number"
            ? aValue - bValue
            : String(aValue).localeCompare(String(bValue), undefined, { numeric: true, sensitivity: "base" });
        return comparison * expenseSortDirection;
    });

    sortedRecords.forEach(row => {
        const tr = document.createElement("tr");
        let cellsHtml = `<td>${row.Date}</td>`;
        const curr = (row.Currency || "MYR").toUpperCase();
        cellsHtml += `<td><strong>${curr}</strong></td>`;

        categories.forEach(cat => {
            const val = parseFloat(row[cat] || 0).toFixed(2);
            cellsHtml += `<td>${formatExpenseCurrency(val, curr)}</td>`;
        });

        const dayTotal = parseFloat(row.Total_Amt_In_Day || 0).toFixed(2);
        const aggTotal = parseFloat(row.Total_Aggregated_Amt || 0).toFixed(2);
        cellsHtml += `<td><strong>${formatExpenseCurrency(dayTotal, curr)}</strong></td>`;
        cellsHtml += `<td><strong style="color:#1d4ed8;">${formatExpenseCurrency(aggTotal, curr)}</strong></td>`;
        cellsHtml += `
            <td>
                <div class="action-group" style="display:flex;gap:6px;">
                    <button class="btn btn-primary"  onclick="startEditExpense('${row.Date}', '${curr}')">Edit</button>
                    <button class="btn btn-secondary" onclick="deleteExpenseRow('${row.Date}', '${curr}')">Delete</button>
                </div>
            </td>
        `;
        tr.innerHTML = cellsHtml;
        tbody.appendChild(tr);
    });
}

function renderExpenseSortHeader(label, key) {
    const isActive = expenseSortKey === key;
    const direction = expenseSortDirection === 1 ? "ascending" : "descending";
    const indicator = isActive ? (expenseSortDirection === 1 ? "↑" : "↓") : "↕";
    return `<th aria-sort="${isActive ? direction : "none"}">
        <button type="button" class="table-sort-btn" data-sort-key="${key}" aria-pressed="${isActive}" aria-label="Sort by ${label}${isActive ? `, ${direction}` : ""}">
            ${label}<span aria-hidden="true">${indicator}</span>
        </button>
    </th>`;
}

function getExpenseSortValue(row, key) {
    if (!key) return 0;
    if (key === "Date" || key === "Currency") {
        const value = String(row[key] || "").trim();
        return value || null;
    }
    const value = Number(row[key] || 0);
    return Number.isFinite(value) ? value : null;
}


function startEditExpense(dateStr, currency = "MYR") {
    const curr = String(currency || "MYR").toUpperCase();
    const row = dailyRecordsCache.find(r => r.Date === dateStr && (r.Currency || "MYR").toUpperCase() === curr);
    if (!row) return;

    editingOrigExpenseCurrency = curr;
    document.getElementById("editExpenseDate").value = dateStr;
    document.getElementById("expenseDate").value = dateStr;
    document.getElementById("expenseFormTitle").textContent = `Edit Expense (${dateStr} · ${curr})`;
    document.getElementById("saveExpenseBtn").textContent = "Update";
    document.getElementById("expenseCurrency").value = curr;

    // Auto-select the first category with an amount > 0 (or keep current selection)
    const catSelect = document.getElementById("expenseCategory");
    const nonZeroCat = Array.from(catSelect.options).map(o => o.value).find(c => parseFloat(row[c] || 0) > 0);
    if (nonZeroCat) {
        catSelect.value = nonZeroCat;
    }
    document.getElementById("expenseAmount").value = parseFloat(row[catSelect.value] || 0);
    window.scrollTo({ top: 0, behavior: "smooth" });
}

function resetExpenseForm(clearMessage) {
    document.getElementById("editExpenseDate").value = "";
    editingOrigExpenseCurrency = "MYR";
    document.getElementById("expenseFormTitle").textContent = "Log Daily Expense";
    document.getElementById("saveExpenseBtn").textContent = "Save";
    document.getElementById("expenseCurrency").value = "MYR";
    document.getElementById("expenseAmount").value = "";
    if (clearMessage) {
        document.getElementById("feedbackMsg").textContent = "";
    }
}

async function deleteExpenseRow(dateStr, currency = "MYR") {
    const curr = String(currency || "MYR").toUpperCase();
    if (!confirm(`Clear ${curr} expenses for ${dateStr}? (The row will remain empty in Excel without shifting rows below.)`)) {
        return;
    }

    const feedback = document.getElementById("feedbackMsg");
    feedback.textContent = `Clearing ${dateStr}...`;
    feedback.className = "feedback";

    try {
        const res = await fetch(`/api/expenses/${encodeURIComponent(dateStr)}?currency=${encodeURIComponent(curr)}`, { method: "DELETE" });
        const data = await res.json();

        if (data.status === "success") {
            feedback.textContent = `Cleared ${dateStr} (row kept empty in Excel).`;
            feedback.className = "feedback success";
            if (document.getElementById("editExpenseDate").value === dateStr) {
                resetExpenseForm(false);
            }
            loadDashboardData();
        } else {
            feedback.textContent = data.message;
            feedback.className = "feedback error";
        }
    } catch (err) {
        feedback.textContent = "Error clearing expense row.";
        feedback.className = "feedback error";
    }
}

function renderCharts(categories, categoryTotals, dailyRecords, selectedCurrency = "ALL") {
    // Doughnut Chart: Spending by Category
    const catCtx = document.getElementById("categoryDoughnutChart").getContext("2d");
    const catValues = categories.map(cat => categoryTotals[cat] || 0);
    const catBgColors = getCategoryColorsFromCSS(categories);

    if (categoryChartInstance) categoryChartInstance.destroy();
    categoryChartInstance = new Chart(catCtx, {
        type: "doughnut",
        data: {
            labels: categories,
            datasets: [{
                data: catValues,
                backgroundColor: catBgColors
            }]
        },
        options: {
            responsive: true,
            plugins: {
                legend: { position: "bottom" }
            }
        }
    });

    // Bar Chart: Daily Total Spending Trend
    const trendCtx = document.getElementById("dailyTrendBarChart").getContext("2d");
    const dates = dailyRecords.map(r => r.Date);
    const totals = dailyRecords.map(r => r.Total_Amt_In_Day);

    if (dailyTrendChartInstance) dailyTrendChartInstance.destroy();
    const trendCurrencyLabel = selectedCurrency === "ALL"
        ? "Selected Currency View"
        : selectedCurrency;
    dailyTrendChartInstance = new Chart(trendCtx, {
        type: "bar",
        data: {
            labels: dates,
            datasets: [{
                label: `Total Spent in Day (${trendCurrencyLabel})`,
                data: totals,
                backgroundColor: "#2563eb",
                borderRadius: 4
            }]
        },
        options: {
            responsive: true,
            scales: {
                y: { beginAtZero: true }
            }
        }
    });
}
