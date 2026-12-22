let yearlyIncomeChartInstance = null;
let incomeRecordsCache = [];
let editingOrigCurrency = "MYR";
let incomeTypeChartMYRInstance = null;
let incomeTypeChartINRInstance = null;
let incomeSortKey = "";
let incomeSortDirection = 1;
let currentMonthlyTotalMYR = 0;
let currentMonthlyTotalINR = 0;


const MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December"
];

function formatCurrency(val, currency = "MYR") {
    const curr = String(currency || "MYR").toUpperCase();
    const locale = curr === "INR" ? "en-IN" : "en-MY";
    return new Intl.NumberFormat(locale, {
        style: "currency",
        currency: curr,
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    }).format(parseFloat(val || 0));
}

function resetIncomeForm(clearFeedback = true) {
    document.getElementById("editIncomeId").value = "";
    editingOrigCurrency = "MYR";
    document.getElementById("incomeFormTitle").textContent = "Log Income Entry";
    document.getElementById("saveIncBtn").textContent = "Save";
    document.getElementById("incType").value = "";
    document.getElementById("incCurrency").value = "MYR";
    document.getElementById("incAmount").value = "";
    document.getElementById("incMonth").value = MONTH_NAMES[new Date().getMonth()];

    const yearSelect = document.getElementById("incYearSelect");
    const monthSelect = document.getElementById("incMonthSelect");
    const dateInput = document.getElementById("incDate");
    const today = new Date();
    const selYear = parseInt(yearSelect.value, 10);
    const selMonthIndex = MONTH_NAMES.indexOf(monthSelect.value);

    if (selYear === today.getFullYear() && selMonthIndex === today.getMonth()) {
        dateInput.valueAsDate = new Date();
    } else {
        dateInput.value = `${selYear}-${String(selMonthIndex + 1).padStart(2, "0")}-01`;
    }

    if (clearFeedback) {
        document.getElementById("incFeedbackMsg").textContent = "";
    }
}

document.addEventListener("DOMContentLoaded", () => {
    const today = new Date();
    const currentYear = today.getFullYear();
    const currentMonthName = MONTH_NAMES[today.getMonth()];

    const yearSelect = document.getElementById("incYearSelect");
    const monthSelect = document.getElementById("incMonthSelect");
    const currencyFilter = document.getElementById("incCurrencyFilter");
    const dateInput = document.getElementById("incDate");

    // 1. Populate Year dropdown & default to current Year/Month
    for (let y = currentYear - 5; y <= currentYear + 1; y++) {
        const opt = document.createElement("option");
        opt.value = y;
        opt.textContent = y;
        yearSelect.appendChild(opt);
    }
    yearSelect.value = currentYear;
    monthSelect.value = currentMonthName;
    if (dateInput) dateInput.valueAsDate = today;

    const incMonthInput = document.getElementById("incMonth");
    if (incMonthInput) {
        MONTH_NAMES.forEach((m) => {
            const opt = document.createElement("option");
            opt.value = m;
            opt.textContent = m;
            incMonthInput.appendChild(opt);
        });
        incMonthInput.value = currentMonthName;
    }

    // Reload table, KPIs & charts when top Year or Month changes
    const handlePeriodChange = () => {
        resetIncomeForm(true);
        loadIncomeDashboard();
    };

    yearSelect.addEventListener("change", handlePeriodChange);
    monthSelect.addEventListener("change", handlePeriodChange);
    currencyFilter.addEventListener("change", () => {
        renderIncomeTable(incomeRecordsCache, currentMonthlyTotalMYR, currentMonthlyTotalINR);
    });

    // 2. Load existing monthly & yearly income data on page load
    loadIncomeDashboard();
    document.getElementById("incomesTableHeaderRow").addEventListener("click", event => {
        const sortButton = event.target.closest("[data-sort-key]");
        if (!sortButton) return;
        const nextKey = sortButton.dataset.sortKey;
        if (incomeSortKey === nextKey) {
            incomeSortDirection *= -1;
        } else {
            incomeSortKey = nextKey;
            incomeSortDirection = 1;
        }
        renderIncomeTable(incomeRecordsCache, currentMonthlyTotalMYR, currentMonthlyTotalINR);
    });

    // 3. Handle Save / Update Income form submit
    document.getElementById("incomeForm").addEventListener("submit", async (e) => {
        e.preventDefault();
        const feedback = document.getElementById("incFeedbackMsg");
        const editId = document.getElementById("editIncomeId").value;
        const isEdit = editId !== "";

        feedback.textContent = isEdit ? `Updating ${editId}...` : "Saving income to Excel...";
        feedback.className = "feedback";

        const payload = {
         income_type: document.getElementById("incType").value,
         currency: document.getElementById("incCurrency").value,
         amount: parseFloat(document.getElementById("incAmount").value),
         income_month: document.getElementById("incMonth").value,
         date_received: document.getElementById("incDate").value,
         orig_year: yearSelect.value,
         orig_month: monthSelect.value,
         orig_currency: editingOrigCurrency
       };


        try {
            const url = isEdit ? `/api/incomes/${encodeURIComponent(editId)}` : "/api/incomes";
            const response = await fetch(url, {
                method: isEdit ? "PUT" : "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });
            const data = await response.json();

            if (data.status === "success") {
                const formattedAmt = formatCurrency(payload.amount, payload.currency);
                const monthSummary = payload.currency === "INR"
                    ? formatCurrency(data.result.monthly_total_inr, "INR")
                    : formatCurrency(data.result.monthly_total_myr, "MYR");

                feedback.textContent = isEdit
                    ? `Updated ${editId}: ${formattedAmt} (${payload.income_type}). Monthly ${payload.currency} Total is now ${monthSummary}.`
                    : `Saved ${data.result.id}: ${formattedAmt} (${payload.income_type}). Monthly ${payload.currency} Total is now ${monthSummary}.`;
                feedback.className = "feedback success";

                // Sync top Year & Month dropdowns to the saved entry's date
                const [savedYear, savedMonthNum] = payload.date_received.split("-");
                yearSelect.value = parseInt(savedYear, 10);
                monthSelect.value = MONTH_NAMES[parseInt(savedMonthNum, 10) - 1];

                resetIncomeForm(false);
                loadIncomeDashboard();
            } else {
                feedback.textContent = data.message;
                feedback.className = "feedback error";
            }
        } catch (err) {
            feedback.textContent = "Server error. Make sure python app.py is running.";
            feedback.className = "feedback error";
        }
    });

    // 4. Handle Clear / Cancel button
    document.getElementById("clearIncBtn").addEventListener("click", () => resetIncomeForm(true));
});

async function loadIncomeDashboard() {
    try {
        const year = document.getElementById("incYearSelect").value;
        const month = document.getElementById("incMonthSelect").value;

        const badge = document.getElementById("currentMonthBadge");
        if (badge) badge.textContent = `${month} ${year}`;

        const res = await fetch(`/api/incomes?year=${encodeURIComponent(year)}&month=${encodeURIComponent(month)}`);
        const json = await res.json();

        if (json.status !== "success") {
            document.getElementById("incFeedbackMsg").textContent = json.message;
            document.getElementById("incFeedbackMsg").className = "feedback error";
            return;
        }

        const {
            file_path,
            income_types,
            records,
            monthly_total,
            monthly_total_inr,
            type_totals,
            type_totals_inr,
            yearly_total,
            yearly_total_inr,
            yearly_year,
            yearly_breakdown,
            yearly_breakdown_inr
        } = json.data;


        incomeRecordsCache = records || [];
        currentMonthlyTotalMYR = monthly_total || 0;
        currentMonthlyTotalINR = monthly_total_inr || 0;

        document.getElementById("activeFilePath").textContent = file_path.split("\\").slice(-3).join(" \\ ");
        document.getElementById("monthlyTotalMYR").textContent = formatCurrency(monthly_total, "MYR");
        document.getElementById("monthlyTotalINR").textContent = formatCurrency(monthly_total_inr, "INR");
        document.getElementById("yearlyYearLabelMYR").textContent = yearly_year;
        document.getElementById("yearlyYearLabelINR").textContent = yearly_year;
        document.getElementById("yearlyTotalMYR").textContent = formatCurrency(yearly_total, "MYR");
        document.getElementById("yearlyTotalINR").textContent = formatCurrency(yearly_total_inr, "INR");

        renderIncomeTable(records, monthly_total, monthly_total_inr);
        renderIncomeCharts(type_totals, type_totals_inr || {}, yearly_breakdown, yearly_breakdown_inr || {}, income_types || []);


    } catch (err) {
        console.error("Failed to load income data:", err);
    }
}

function renderIncomeTable(records, monthlyTotalMYR, monthlyTotalINR) {
    const tbody = document.getElementById("incomesTableBody");
    tbody.innerHTML = "";
    updateIncomeSortHeaders();

    const selectedCurrency = document.getElementById("incCurrencyFilter").value;
    const filteredRecords = selectedCurrency === "ALL"
        ? records
        : records.filter(row => (row.Currency || "MYR").toUpperCase() === selectedCurrency);

    if (filteredRecords.length === 0) {
        const message = selectedCurrency === "ALL"
            ? "No income entries recorded yet this month. Add your first income above!"
            : `No ${selectedCurrency} income entries recorded yet this month.`;
        tbody.innerHTML = `<tr><td colspan="7">${message}</td></tr>`;
        return;
    }

    const sortedRecords = [...filteredRecords].sort((a, b) => {
        const aValue = getIncomeSortValue(a, incomeSortKey);
        const bValue = getIncomeSortValue(b, incomeSortKey);
        if (aValue === null) return bValue === null ? 0 : 1;
        if (bValue === null) return -1;
        const comparison = typeof aValue === "number" && typeof bValue === "number"
            ? aValue - bValue
            : String(aValue).localeCompare(String(bValue), undefined, { numeric: true, sensitivity: "base" });
        return comparison * incomeSortDirection;
    });

    sortedRecords.forEach(row => {
        const curr = (row.Currency || "MYR").toUpperCase();
        const tr = document.createElement("tr");
        tr.innerHTML = `
             <td>${row.ID}</td>
             <td>${row.Income_Type}</td>
             <td><strong>${curr}</strong></td>
             <td>${formatCurrency(row.Amount, curr)}</td>
             <td>${row.Income_Month || "-"}</td>
             <td>${row.Date_Received}</td>
             <td>
                 <div class="action-btns">
                     <button type="button" class="btn-edit" onclick="startEditIncome('${row.ID}', '${curr}')">Edit</button>
                     <button type="button" class="btn-delete" onclick="deleteIncomeRow('${row.ID}', '${curr}')">Delete</button>
                 </div>
             </td>
        `;

        tbody.appendChild(tr);
    });

    if (selectedCurrency !== "INR") {
        const myrTr = document.createElement("tr");
        myrTr.className = "summary-row";
        myrTr.innerHTML = `
            <td>TOTAL</td>
            <td>Monthly Concluded Income (MYR)</td>
            <td><strong>MYR</strong></td>
            <td>${formatCurrency(monthlyTotalMYR, "MYR")}</td>
            <td>-</td>
            <td>-</td>
            <td>-</td>
        `;
        tbody.appendChild(myrTr);
    }

    if (selectedCurrency !== "MYR" && (selectedCurrency === "INR" || monthlyTotalINR > 0)) {
        const inrTr = document.createElement("tr");
        inrTr.className = "summary-row";
        inrTr.innerHTML = `
            <td>TOTAL</td>
            <td>Monthly Concluded Income (INR)</td>
            <td><strong>INR</strong></td>
            <td>${formatCurrency(monthlyTotalINR, "INR")}</td>
            <td>-</td>
            <td>-</td>
            <td>-</td>
        `;
        tbody.appendChild(inrTr);
    }
}

function updateIncomeSortHeaders() {
    const headerRow = document.getElementById("incomesTableHeaderRow");
    headerRow.querySelectorAll("[data-sort-key]").forEach(button => {
        const isActive = button.dataset.sortKey === incomeSortKey;
        const direction = incomeSortDirection === 1 ? "ascending" : "descending";
        const indicator = isActive ? (incomeSortDirection === 1 ? "↑" : "↓") : "↕";
        const header = button.closest("th");
        header.setAttribute("aria-sort", isActive ? direction : "none");
        button.setAttribute("aria-pressed", String(isActive));
        button.setAttribute("aria-label", `Sort by ${button.dataset.sortKey}${isActive ? `, ${direction}` : ""}`);
        button.querySelector("span").textContent = indicator;
    });
}

function getIncomeSortValue(row, key) {
    if (!key) return 0;
    if (key === "Amount") {
        const amount = Number(row[key]);
        return Number.isFinite(amount) ? amount : null;
    }
    if (key === "Income_Month") {
        const idx = MONTH_NAMES.indexOf(String(row[key] || "").trim());
        return idx === -1 ? null : idx;
    }
    const value = String(row[key] || "").trim();
    return value || null;
}

function startEditIncome(recordId, currency = "MYR") {
    const curr = String(currency || "MYR").toUpperCase();
    const row = incomeRecordsCache.find(r => r.ID === recordId && (r.Currency || "MYR").toUpperCase() === curr);
    if (!row) return;

    editingOrigCurrency = curr;
    document.getElementById("editIncomeId").value = row.ID;
    document.getElementById("incomeFormTitle").textContent = `Edit Income Entry (${row.ID} · ${curr})`;
    document.getElementById("saveIncBtn").textContent = "Update";
    document.getElementById("incType").value = row.Income_Type;
    document.getElementById("incCurrency").value = curr;
    document.getElementById("incAmount").value = parseFloat(row.Amount || 0);
    document.getElementById("incMonth").value = row.Income_Month || MONTH_NAMES[new Date().getMonth()];
    document.getElementById("incDate").value = row.Date_Received;

    const feedback = document.getElementById("incFeedbackMsg");
    feedback.textContent = `Editing ${row.ID} (${curr}). Modify fields above and click Update.`;
    feedback.className = "feedback";
    window.scrollTo({ top: 0, behavior: "smooth" });
}

async function deleteIncomeRow(recordId, currency = "MYR") {
    const curr = String(currency || "MYR").toUpperCase();
    if (!confirm(`Delete ${curr} income record ${recordId}?`)) return;

    const year = document.getElementById("incYearSelect").value;
    const month = document.getElementById("incMonthSelect").value;
    const feedback = document.getElementById("incFeedbackMsg");

    try {
        const res = await fetch(
            `/api/incomes/${encodeURIComponent(recordId)}?year=${encodeURIComponent(year)}&month=${encodeURIComponent(month)}&currency=${encodeURIComponent(curr)}`,
            { method: "DELETE" }
        );
        const data = await res.json();

        if (data.status === "success") {
            feedback.textContent = `Deleted ${recordId} (${curr}). Monthly totals recalculated.`;
            feedback.className = "feedback success";
            resetIncomeForm(false);
            loadIncomeDashboard();
        } else {
            feedback.textContent = data.message;
            feedback.className = "feedback error";
        }
    } catch (err) {
        feedback.textContent = "Server error while deleting income.";
        feedback.className = "feedback error";
    }
}

function buildSingleDonut(canvasId, existingInstance, labels, values, colors, currency) {
    const ctx = document.getElementById(canvasId).getContext("2d");
    if (existingInstance) existingInstance.destroy();

    const hasData = values.some(v => v > 0);
    const chartData = hasData ? values : new Array(1).fill(1);
    const chartColors = hasData ? colors : new Array(1).fill("#e2e8f0");
    const chartLabels = hasData ? labels : new Array(1).fill("No Data");

        return new Chart(ctx, {
        type: "doughnut",
        data: {
            labels: chartLabels,
            datasets: new Array(1).fill({
                data: chartData,
                backgroundColor: chartColors,
                borderWidth: 1.5,
                borderColor: "#ffffff"
            })
        },
        options: {
            legendPosition: "bottom"
        }
    });

}

function renderIncomeCharts(typeTotalsMYR, typeTotalsINR, yearlyBreakdownMYR, yearlyBreakdownINR, incomeTypes = []) {
    const fallbackTypes = ["Monthly Salary", "Bonus", "Rental", "Dividends", "Other"];
    const baseList = (Array.isArray(incomeTypes) && incomeTypes.length) ? incomeTypes : fallbackTypes;
    const displaySources = Array.from(new Set([
        ...baseList,
        ...Object.keys(typeTotalsMYR || {}),
        ...Object.keys(typeTotalsINR || {})
    ]));
    const palette = ["#16a34a", "#2563eb", "#f59e0b", "#8b5cf6", "#0d9488", "#e11d48", "#64748b"];

    const myrVals = displaySources.map(src => (typeTotalsMYR || {})[src] || 0);
    const inrVals = displaySources.map(src => (typeTotalsINR || {})[src] || 0);
    const sliceColors = displaySources.map((_, idx) => palette[idx % palette.length]);

    incomeTypeChartMYRInstance = buildSingleDonut(
        "incomeDoughnutChartMYR", incomeTypeChartMYRInstance, displaySources, myrVals, sliceColors, "MYR"
    );
    incomeTypeChartINRInstance = buildSingleDonut(
        "incomeDoughnutChartINR", incomeTypeChartINRInstance, displaySources, inrVals, sliceColors, "INR"
    );

    // Always use MONTH_NAMES so months stay Jan -> Dec (never alphabetical)
    const yearCtx = document.getElementById("yearlyIncomeBarChart").getContext("2d");
    const monthTotalsMYR = MONTH_NAMES.map(m => (yearlyBreakdownMYR || {})[m] || 0);
    const monthTotalsINR = MONTH_NAMES.map(m => (yearlyBreakdownINR || {})[m] || 0);

    if (yearlyIncomeChartInstance) yearlyIncomeChartInstance.destroy();
    yearlyIncomeChartInstance = new Chart(yearCtx, {
        type: "bar",
        data: {
            labels: MONTH_NAMES.map(m => m.slice(0, 3)),
            datasets: [
                {
                    label: "Monthly Income (MYR)",
                    data: monthTotalsMYR,
                    backgroundColor: "#16a34a",
                    borderRadius: 4,
                    yAxisID: "yMYR"
                },
                {
                    label: "Monthly Income (INR)",
                    data: monthTotalsINR,
                    backgroundColor: "#f59e0b",
                    borderRadius: 4,
                    yAxisID: "yINR"
                }
            ]
        },
        options: {
            responsive: true,
            interaction: { mode: "index", intersect: false },
            plugins: {
                legend: {
                    display: true,
                    position: "top",
                    align: "end"
                }
            },
            scales: {
                yMYR: {
                    type: "linear",
                    position: "left",
                    beginAtZero: true,
                    title: { display: true, text: "MYR (RM)" }
                },
                yINR: {
                    type: "linear",
                    position: "right",
                    beginAtZero: true,
                    grid: { drawOnChartArea: false },
                    title: { display: true, text: "INR (₹)" }
                }
            }
        }
    });
}

