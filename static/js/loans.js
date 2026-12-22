let loanCategoryChartInstance = null;
let loanProgressChartInstance = null;
let allLoansCache = [];
const payInProgressRecordNos = new Set();
let selectedPeriodLoans = [];
let loanSortKey = "";
let loanSortDirection = 1;
let activePrecloseLoan = null;

document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("dateTaken").valueAsDate = new Date();
    const dateTakenInput = document.getElementById("dateTaken");
    const markLoanDateEdited = () => {
        dateTakenInput.dataset.userEdited = "true";
    };
    dateTakenInput.addEventListener("input", markLoanDateEdited);
    dateTakenInput.addEventListener("change", markLoanDateEdited);

    document.getElementById("loanPeriodYear").addEventListener("change", () => {
        updateLoanPeriodView();
        prefillLoanStartDate();
    });
    document.getElementById("loanPeriodMonth").addEventListener("change", () => {
        updateLoanPeriodView();
        prefillLoanStartDate();
    });
    
    const intInput = document.getElementById("totalInterestPaid");
    if (intInput) {
        intInput.addEventListener("input", () => {
            intInput.dataset.manualEdit = "true";
        });
    }

    const loanTypeSelect = document.getElementById("loanType");
    loanTypeSelect.addEventListener("change", () => {
        toggleCollateralFields(loanTypeSelect.value);
        toggleManualNextDueField();
    });
    document.getElementById("emiAmt").addEventListener("input", toggleManualNextDueField);
    document.getElementById("emiAmt").addEventListener("change", toggleManualNextDueField);
    toggleManualNextDueField();

    // Live auto-calculation listeners for Balance Principal
    ["loanAmt", "interestRate", "emiAmt", "emisPaid", "tenureMonths", "loanStatus"].forEach(id => {
        const el = document.getElementById(id);
        if (el) {
            el.addEventListener("input", recalculateBalancePrincipal);
            el.addEventListener("change", recalculateBalancePrincipal);
        }
    });

    document.getElementById("loanFilterSelect").addEventListener("change", updateLoanPeriodView);
    document.getElementById("statusFilterSelect").addEventListener("change", updateLoanPeriodView);
    document.getElementById("loansTableHeaderRow").addEventListener("click", event => {
        const sortButton = event.target.closest("[data-sort-key]");
        if (!sortButton) return;

        const nextKey = sortButton.dataset.sortKey;
        if (loanSortKey === nextKey) {
            loanSortDirection *= -1;
        } else {
            loanSortKey = nextKey;
            loanSortDirection = 1;
        }
        renderLoansTable();
    });

    loadLoansDashboard();

    document.getElementById("loanForm").addEventListener("submit", async (e) => {
        e.preventDefault();
        const feedback = document.getElementById("loanFeedbackMsg");
        const editRecordNo = document.getElementById("editRecordNo").value;
        const isEdit = editRecordNo !== "";

        feedback.textContent = isEdit ? `Updating ${editRecordNo}...` : "Saving loan to Excel...";
        feedback.className = "feedback";

        const selectedType = document.getElementById("loanType").value;

        const payload = {
            record_no: editRecordNo,
            loan_type: selectedType,
            lender: document.getElementById("loanLender").value,
            loan_amt: parseFloat(document.getElementById("loanAmt").value),
            bal_principal: parseFloat(document.getElementById("balPrincipal").value || 0),
            rate_pct: parseFloat(document.getElementById("interestRate").value || 0),
            emi_amt: parseFloat(document.getElementById("emiAmt").value || 0),
            tenure_mos: parseInt(document.getElementById("tenureMonths").value || 1, 10),
            start_date: document.getElementById("dateTaken").value,
            last_paid: document.getElementById("lastPaymentDate").value || "-",
            next_due: isEdit
                ? (parseFloat(document.getElementById("emiAmt").value || 0) <= 0
                    ? document.getElementById("nextDueDate").value || "-"
                    : "-")
                : undefined,
            emis_paid: parseInt(document.getElementById("emisPaid").value || 0, 10),
            interest_paid: parseFloat(document.getElementById("totalInterestPaid").value || 0),
            status: document.getElementById("loanStatus").value,
            gold_items: selectedType === "Gold Loan" ? document.getElementById("goldItems").value : "-",
            gold_grams: selectedType === "Gold Loan" ? document.getElementById("goldGrams").value : "-",
            land_doc: selectedType === "Agriculture Loan" ? document.getElementById("landAreaDoc").value : "-"
        };

        try {
            const response = await fetch("/api/loans", {
                method: isEdit ? "PUT" : "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });
            const data = await response.json();

            if (data.status === "success") {
                feedback.textContent = isEdit
                    ? `Updated ${data.result.record_no} (${data.result.status}) successfully!`
                    : `Saved ${data.result.record_no} (${data.result.loan_type}) successfully!`;
                feedback.className = "feedback success";
                clearLoanForm(false);
                await loadLoansDashboard();
            } else {
                feedback.textContent = data.message;
                feedback.className = "feedback error";
            }
        } catch (err) {
            feedback.textContent = "Server error. Make sure python app.py is running.";
            feedback.className = "feedback error";
        }
    });

    document.getElementById("clearLoanBtn").addEventListener("click", () => {
        clearLoanForm(true);
    });
});


function recalculateBalancePrincipal() {
    const loanAmt = parseFloat(document.getElementById("loanAmt").value) || 0;
    const annualRate = parseFloat(document.getElementById("interestRate").value) || 0;
    const emiAmt = parseFloat(document.getElementById("emiAmt").value) || 0;
    const emisPaid = parseInt(document.getElementById("emisPaid").value, 10) || 0;
    const tenure = parseInt(document.getElementById("tenureMonths").value, 10) || 1;
    const startDateStr = document.getElementById("dateTaken").value;
    const status = document.getElementById("loanStatus").value;

    const balInput = document.getElementById("balPrincipal");
    const intInput = document.getElementById("totalInterestPaid");
    const feedback = document.getElementById("loanFeedbackMsg");

    if (loanAmt <= 0) {
        balInput.value = "";
        intInput.value = "0.00";
        return;
    }

    // Bullet / Renewal Loan (No Monthly EMIs -> Simple Interest Prediction)
    if (emiAmt <= 0) {
        const fullTermInterest = loanAmt * (annualRate / 100.0) * (tenure / 12.0);
        if (status === "Closed") {
            balInput.value = "0.00";
            if (!intInput.dataset.manualEdit) {
                intInput.value = fullTermInterest.toFixed(2);
            }
            return;
        }

        balInput.value = loanAmt.toFixed(2);

        let accruedInterest = 0;
        if (startDateStr) {
            const startDt = new Date(startDateStr);
            const todayDt = new Date();
            const daysElapsed = Math.max(Math.floor((todayDt - startDt) / (1000 * 60 * 60 * 24)), 0);
            accruedInterest = loanAmt * (annualRate / 100.0) * (daysElapsed / 365.0);
        }

        if (annualRate > 0) {
            feedback.textContent = `Bullet / Renewal Prediction — Est. Interest Till Today: ${formatINR(accruedInterest)} | Full ${tenure}m Renewal Interest: ${formatINR(fullTermInterest)}`;
            feedback.className = "feedback success";
        }
        return;
    }

    // Standard Reducing-Balance Monthly EMI Loan
    let remaining = loanAmt;
    let totalInterest = 0.0;
    const monthlyRate = (annualRate / 100.0) / 12.0;

    for (let i = 0; i < emisPaid; i++) {
        const interestForMonth = remaining * monthlyRate;
        const principalForMonth = Math.max(emiAmt - interestForMonth, 0);
        totalInterest += interestForMonth;
        remaining = Math.max(remaining - principalForMonth, 0);
    }

    if (status === "Closed" || emisPaid >= tenure) {
        balInput.value = "0.00";
    } else {
        balInput.value = remaining.toFixed(2);
    }

    if (!intInput.dataset.manualEdit) {
        intInput.value = totalInterest.toFixed(2);
    }
}


function toggleCollateralFields(loanType) {
    const goldItemsGrp = document.getElementById("goldItemsGroup");
    const goldGramsGrp = document.getElementById("goldGramsGroup");
    const agriLandGrp = document.getElementById("agriLandGroup");

    goldItemsGrp.classList.add("hidden");
    goldGramsGrp.classList.add("hidden");
    agriLandGrp.classList.add("hidden");

    document.getElementById("goldItems").required = false;
    document.getElementById("goldGrams").required = false;
    document.getElementById("landAreaDoc").required = false;

    if (loanType === "Gold Loan") {
        goldItemsGrp.classList.remove("hidden");
        goldGramsGrp.classList.remove("hidden");
        document.getElementById("goldItems").required = true;
        document.getElementById("goldGrams").required = true;
    } else if (loanType === "Agriculture Loan") {
        agriLandGrp.classList.remove("hidden");
        document.getElementById("landAreaDoc").required = true;
    }
}

function startEditLoan(recordNo) {
    const loan = allLoansCache.find(l => l.Record_No === recordNo);
    if (!loan) return;

    document.getElementById("editRecordNo").value = loan.Record_No;
    document.getElementById("loanFormTitle").textContent = `Edit Loan Record (${loan.Record_No})`;
    document.getElementById("saveLoanBtn").textContent = "Update Loan";

    document.getElementById("loanType").value = loan.Loan_Type;
    toggleCollateralFields(loan.Loan_Type);

    document.getElementById("loanLender").value = loan.Lender;
    document.getElementById("loanAmt").value = loan.Loan_Amt;
    document.getElementById("balPrincipal").value = parseFloat(loan.Bal_Principal ?? loan.Loan_Amt).toFixed(2);
    document.getElementById("interestRate").value = loan.Rate_Pct || 0;
    document.getElementById("emiAmt").value = loan.EMI_Amt || 0;
    document.getElementById("tenureMonths").value = loan.Tenure_Mos || 1;
    document.getElementById("dateTaken").value = loan.Start_Date;
    document.getElementById("lastPaymentDate").value = loan.Last_Paid !== "-" ? loan.Last_Paid : "";
    const isBulletLoan = parseFloat(loan.EMI_Amt || 0) <= 0;
    const nextDueDate = loan.Next_Due && loan.Next_Due !== "-"
        ? loan.Next_Due
        : (isBulletLoan && String(loan.Status || "").toLowerCase() === "closed"
            && loan.Last_Paid !== "-"
            ? loan.Last_Paid
            : "");
    document.getElementById("nextDueDate").value = nextDueDate;

    const paidPart = String(loan.EMIs_Paid || "0/1").split("/");
    document.getElementById("emisPaid").value = parseInt(paidPart, 10) || 0;
    document.getElementById("totalInterestPaid").value = loan.Interest_Paid || 0;
    document.getElementById("loanStatus").value = loan.Status || "Open";

    if (loan.Loan_Type === "Gold Loan") {
        document.getElementById("goldItems").value = loan.Gold_Items !== "-" ? loan.Gold_Items : "";
        document.getElementById("goldGrams").value = loan.Gold_Grams !== "-" ? loan.Gold_Grams : "";
    } else if (loan.Loan_Type === "Agriculture Loan") {
        document.getElementById("landAreaDoc").value = loan.Land_Doc !== "-" ? loan.Land_Doc : "";
    }

    toggleManualNextDueField();
    window.scrollTo({ top: 0, behavior: "smooth" });
}

function toggleManualNextDueField() {
    const isEditing = document.getElementById("editRecordNo").value !== "";
    const isBulletLoan = parseFloat(document.getElementById("emiAmt").value || 0) <= 0;
    const fieldGroup = document.getElementById("nextDueDateGroup");
    const dateInput = document.getElementById("nextDueDate");
    const isVisible = isEditing && isBulletLoan;

    fieldGroup.classList.toggle("hidden", !isVisible);
    dateInput.disabled = !isVisible;
}

function clearLoanForm(clearMessage) {
    document.getElementById("loanForm").reset();
    document.getElementById("editRecordNo").value = "";
    document.getElementById("balPrincipal").value = "";
    document.getElementById("loanFormTitle").textContent = "Add New Loan Record";
    document.getElementById("saveLoanBtn").textContent = "Save Loan";
    const dateTakenInput = document.getElementById("dateTaken");
    dateTakenInput.dataset.userEdited = "";
    dateTakenInput.valueAsDate = new Date();
    prefillLoanStartDate();
    toggleCollateralFields("");
    toggleManualNextDueField();
    if (clearMessage) {
        document.getElementById("loanFeedbackMsg").textContent = "";
    }
}

function formatINR(val) {
    return "₹ " + parseFloat(val || 0).toLocaleString("en-IN", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    });
}

async function loadLoansDashboard() {
    try {
        const res = await fetch("/api/loans");
        const json = await res.json();

        if (json.status !== "success") {
            document.getElementById("loanFeedbackMsg").textContent = json.message;
            document.getElementById("loanFeedbackMsg").className = "feedback error";
            return;
        }

        const { file_path, loans } = json.data;
        allLoansCache = loans;

        document.getElementById("activeFilePath").textContent = file_path.split("\\").slice(-3).join(" \\ ");
        populateLoanPeriodYears(loans);
        updateLoanPeriodView();
    } catch (err) {
        console.error("Failed to load loans data:", err);
    }
}

function populateLoanPeriodYears(loans) {
    const yearSelect = document.getElementById("loanPeriodYear");
    const availableYears = new Set([new Date().getFullYear()]);
    loans.forEach(loan => {
        const dateText = String(loan.Start_Date || "").slice(0, 10);
        const match = dateText.match(/^(\d{4})-\d{2}-\d{2}$/);
        if (match) availableYears.add(Number(match[1]));
    });

    const selectedYear = yearSelect.value || "all";
    yearSelect.innerHTML = '<option value="all">All Years</option>';
    [...availableYears].sort((a, b) => b - a).forEach(year => {
        const option = document.createElement("option");
        option.value = String(year);
        option.textContent = String(year);
        yearSelect.appendChild(option);
    });
    yearSelect.value = [...yearSelect.options].some(option => option.value === selectedYear)
        ? selectedYear
        : "all";
}

function getLoanPeriodLabel() {
    const year = document.getElementById("loanPeriodYear").value;
    const monthSelect = document.getElementById("loanPeriodMonth");
    const month = monthSelect.value;
    if (year === "all" && month === "all") return "All dates";
    const monthLabel = month === "all"
        ? ""
        : monthSelect.options[monthSelect.selectedIndex].text;
    if (year === "all") return `${monthLabel} across all years`;
    if (month === "all") return `All months in ${year}`;
    return `${monthLabel} ${year}`;
}

function getLoansForSelectedPeriod() {
    const year = document.getElementById("loanPeriodYear").value;
    const month = document.getElementById("loanPeriodMonth").value;
    return allLoansCache.filter(loan => {
        const dateText = String(loan.Start_Date || "").slice(0, 10);
        const match = dateText.match(/^(\d{4})-(\d{2})-\d{2}$/);
        if (!match) return year === "all" && month === "all";
        const matchesYear = year === "all" || Number(match[1]) === Number(year);
        const matchesMonth = month === "all" || Number(match[2]) === Number(month);
        return matchesYear && matchesMonth;
    });
}

function updateLoanPeriodView() {
    selectedPeriodLoans = getLoansForSelectedPeriod();
    const typeFilter = document.getElementById("loanFilterSelect").value;
    const statusFilter = document.getElementById("statusFilterSelect").value;
    const chartLoans = selectedPeriodLoans.filter(loan => {
        const matchesType = typeFilter === "ALL" || loan.Loan_Type === typeFilter;
        const matchesStatus = statusFilter === "ALL" || (loan.Status || "Open") === statusFilter;
        return matchesType && matchesStatus;
    });
    const summary = document.getElementById("loanPeriodSummary");
    const periodLabel = getLoanPeriodLabel();
    summary.textContent = `Showing ${selectedPeriodLoans.length} loan${selectedPeriodLoans.length === 1 ? "" : "s"} taken in ${periodLabel}. Principal and charts use these loans; interest is lifetime to date.`;
    renderLoansTable(selectedPeriodLoans);

    const chartCategoryTotals = {};
    chartLoans.forEach(loan => {
        const loanType = String(loan.Loan_Type || "Other");
        chartCategoryTotals[loanType] = (chartCategoryTotals[loanType] || 0) + parseFloat(loan.Loan_Amt || 0);
    });
    renderLoanCharts(chartCategoryTotals, chartLoans);
    updateLoanPeriodTotals(selectedPeriodLoans);
}

function updateLoanPeriodTotals(loans) {
    const remainingPrincipal = loans.reduce(
        (sum, loan) => sum + (String(loan.Status || "Open") === "Closed"
            ? 0
            : parseFloat(loan.Bal_Principal ?? loan.Loan_Amt ?? 0)),
        0
    );
    const interestPaid = loans.reduce(
        (sum, loan) => sum + parseFloat(loan.Interest_Paid || 0),
        0
    );
    const totalLoanAmount = loans.reduce(
        (sum, loan) => sum + parseFloat(loan.Loan_Amt || 0),
        0
    );
    const tickerValues = {
        kpiTotalDebt: formatINR(totalLoanAmount),
        kpiRemainingPrincipal: formatINR(remainingPrincipal),
        kpiInterestPaid: formatINR(interestPaid)
    };
    Object.entries(tickerValues).forEach(([id, value]) => {
        const ticker = document.getElementById(id);
        if (ticker) ticker.textContent = value;
        const duplicate = document.getElementById(`${id}Duplicate`);
        if (duplicate) duplicate.textContent = value;
    });
}

function prefillLoanStartDate() {
    const dateInput = document.getElementById("dateTaken");
    if (document.getElementById("editRecordNo").value || dateInput.dataset.userEdited === "true") return;

    const year = document.getElementById("loanPeriodYear").value;
    const month = document.getElementById("loanPeriodMonth").value;
    if (year === "all" && month === "all") {
        dateInput.valueAsDate = new Date();
        return;
    }

    const targetYear = year === "all" ? new Date().getFullYear() : Number(year);
    dateInput.value = month === "all"
        ? `${targetYear}-01-01`
        : `${targetYear}-${String(month).padStart(2, "0")}-01`;
}

function renderLoansTable(periodLoans = selectedPeriodLoans) {
    const typeFilter = document.getElementById("loanFilterSelect").value;
    const statusFilter = document.getElementById("statusFilterSelect").value;
    const headerRow = document.getElementById("loansTableHeaderRow");
    const tbody = document.getElementById("loansTableBody");

    const filteredLoans = periodLoans.filter(l => {
        const matchType = (typeFilter === "ALL" || l.Loan_Type === typeFilter);
        const matchStatus = (statusFilter === "ALL" || (l.Status || "Open") === statusFilter);
        return matchType && matchStatus;
    });

    const showGoldCols = (typeFilter === "ALL" || typeFilter === "Gold Loan");
    const showAgriCol = (typeFilter === "ALL" || typeFilter === "Agriculture Loan");

    let headerHtml = [
        ["Record No", "Record_No"],
        ["Loan Type", "Loan_Type"],
        ["Lender", "Lender"],
        ["Loan Amt (₹)", "Loan_Amt"],
        ["Bal Principal (₹)", "Bal_Principal"],
        ["Rate (%)", "Rate_Pct"],
        ["EMI / Mode", "EMI_Amt"],
        ["Tenure", "Tenure_Mos"],
        ["Start Date", "Start_Date"],
        ["Next Due", "Next_Due"],
        ["Last Paid", "Last_Paid"],
        ["EMIs Paid", "pct_complete"],
        ["Interest Paid / Est (₹)", "displayed_interest"],
        ["Status", "Status"]
    ].map(([label, key]) => renderLoanSortHeader(label, key)).join("");
    if (showGoldCols) {
        headerHtml += renderLoanSortHeader("Gold Items", "Gold_Items");
        headerHtml += renderLoanSortHeader("Gold (g)", "Gold_Grams");
    }
    if (showAgriCol) {
        headerHtml += renderLoanSortHeader("Land Doc", "Land_Doc");
    }
    headerHtml += `<th>Actions</th>`;
    headerRow.innerHTML = headerHtml;

    tbody.innerHTML = "";
    const colCount = 15 + (showGoldCols ? 2 : 0) + (showAgriCol ? 1 : 0);

    if (filteredLoans.length === 0) {
        tbody.innerHTML = `<tr><td colspan="${colCount}">No loans found for this filter.</td></tr>`;
        return;
    }

    const todayDt = new Date();
    const sortedLoans = [...filteredLoans].sort((a, b) => {
        const aValue = getLoanSortValue(a, loanSortKey, todayDt);
        const bValue = getLoanSortValue(b, loanSortKey, todayDt);
        if (aValue === null) return bValue === null ? 0 : 1;
        if (bValue === null) return -1;
        const comparison = typeof aValue === "number" && typeof bValue === "number"
            ? aValue - bValue
            : String(aValue).localeCompare(String(bValue), undefined, { numeric: true, sensitivity: "base" });
        return comparison * loanSortDirection;
    });

    sortedLoans.forEach(loan => {
        const statusStr = loan.Status || "Open";
        const isBullet = parseFloat(loan.EMI_Amt || 0) <= 0;
        const isClosed = statusStr === "Closed" || (!isBullet && loan.pct_complete >= 100);
        const badgeClass = isClosed ? "badge-closed" : "badge-open";
        const tr = document.createElement("tr");

        const emiColDisplay = isBullet ? "<em>Bullet / Renewal</em>" : formatINR(loan.EMI_Amt);
        const isPreclosed = String(loan.EMIs_Paid || "").includes("Pre-Closed");
        const emiProgressDisplay = isBullet
            ? (isClosed ? "Settled" : "At Renewal")
            : (isPreclosed ? loan.EMIs_Paid : `${loan.EMIs_Paid} (${loan.pct_complete}%)`);


        // Show live Simple Interest prediction for Open Bullet Loans
        const interestColDisplay = getLoanInterestDisplay(loan, todayDt);

        let rowHtml = `
            <td><strong>${loan.Record_No}</strong></td>
            <td>${loan.Loan_Type}</td>
            <td>${loan.Lender}</td>
            <td>${formatINR(loan.Loan_Amt)}</td>
            <td><strong>${formatINR(loan.Bal_Principal)}</strong></td>
            <td>${loan.Rate_Pct}%</td>
            <td>${emiColDisplay}</td>
            <td>${loan.Tenure_Mos}m</td>
            <td>${loan.Start_Date}</td>
            <td>${formatLoanDateValue(loan.Next_Due)}</td>
            <td>${formatLoanDateValue(loan.Last_Paid)}</td>
            <td>${emiProgressDisplay}</td>
            <td>${interestColDisplay}</td>
            <td><span class="${badgeClass}">${statusStr}</span></td>
        `;

        if (showGoldCols) {
            rowHtml += `<td>${loan.Gold_Items}</td><td>${loan.Gold_Grams}</td>`;
        }
        if (showAgriCol) {
            rowHtml += `<td>${loan.Land_Doc}</td>`;
        }

                let payBtnHtml = "";
        let precloseBtnHtml = "";
        if (!isClosed) {
            const btnLabel = isBullet ? "Settle / Renew" : "+1 EMI";
            const paidThisMonth = isPaidInCurrentMonth(loan.Last_Paid);
            const monthLabel = todayDt.toLocaleString("en-IN", { month: "long", year: "numeric" });
            const disabledAttr = paidThisMonth ? "disabled" : "";
            const titleAttr = paidThisMonth
                ? `title="An EMI payment is already recorded for ${monthLabel}"`
                : "";
            payBtnHtml = `<button class="btn-pay-emi" data-record-no="${loan.Record_No}" ${disabledAttr} ${titleAttr} onclick="paySingleEmi('${loan.Record_No}')">${btnLabel}</button>`;

            if (!isBullet) {
                precloseBtnHtml = `<button class="btn-edit-loan" onclick="openPrecloseModal('${loan.Record_No}')">Pre-Close</button>`;
            }
        }

        rowHtml += `
            <td>
                <div class="action-group">
                    <button class="btn-edit-loan" onclick="startEditLoan('${loan.Record_No}')">Edit</button>
                    ${payBtnHtml}
                    ${precloseBtnHtml}
                    <button class="btn-delete-loan" onclick="deleteLoanRecord('${loan.Record_No}')">Delete</button>
                </div>
            </td>
        `;

        tr.innerHTML = rowHtml;
        tbody.appendChild(tr);
    });
}

function renderLoanSortHeader(label, key) {
    const isActive = loanSortKey === key;
    const direction = loanSortDirection === 1 ? "ascending" : "descending";
    const indicator = isActive ? (loanSortDirection === 1 ? "↑" : "↓") : "↕";
    return `<th aria-sort="${isActive ? direction : "none"}">
        <button type="button" class="loan-sort-btn" data-sort-key="${key}" aria-pressed="${isActive}" aria-label="Sort by ${label}${isActive ? `, ${direction}` : ""}">
            ${label}<span class="loan-sort-indicator" aria-hidden="true">${indicator}</span>
        </button>
    </th>`;
}

function getLoanSortValue(loan, key, todayDt) {
    if (key === "displayed_interest") {
        const value = getLoanInterestValue(loan, todayDt);
        return Number.isFinite(value) ? value : null;
    }

    if (key === "Start_Date" || key === "Next_Due" || key === "Last_Paid") {
        const dateText = formatLoanDateValue(loan[key]);
        return dateText !== "-" ? dateText : null;
    }

    if (["Loan_Amt", "Bal_Principal", "Rate_Pct", "EMI_Amt", "Tenure_Mos", "pct_complete", "Gold_Items", "Gold_Grams"].includes(key)) {
        const value = parseFloat(loan[key]);
        return Number.isFinite(value) ? value : null;
    }

    const value = String(loan[key] || "").trim();
    return value && value !== "-" ? value : null;
}

function formatLoanDateValue(value) {
    const dateText = String(value || "").trim().slice(0, 10);
    return /^\d{4}-\d{2}-\d{2}$/.test(dateText) ? dateText : "-";
}

function getLoanInterestValue(loan, todayDt) {
    const isBullet = parseFloat(loan.EMI_Amt || 0) <= 0;
    const isClosed = String(loan.Status || "Open") === "Closed"
        || (!isBullet && loan.pct_complete >= 100);
    if (!isBullet || isClosed) return parseFloat(loan.Interest_Paid || 0);

    const principal = parseFloat(loan.Bal_Principal || loan.Loan_Amt || 0);
    const rate = parseFloat(loan.Rate_Pct || 0);
    if (!loan.Start_Date || loan.Start_Date === "-") return 0;

    const startDate = new Date(loan.Start_Date);
    if (Number.isNaN(startDate.getTime())) return 0;
    const daysElapsed = Math.max(Math.floor((todayDt - startDate) / (1000 * 60 * 60 * 24)), 0);
    return principal * (rate / 100.0) * (daysElapsed / 365.0);
}

function getLoanInterestDisplay(loan, todayDt) {
    const interest = getLoanInterestValue(loan, todayDt);
    const isBullet = parseFloat(loan.EMI_Amt || 0) <= 0;
    const isClosed = String(loan.Status || "Open") === "Closed"
        || (!isBullet && loan.pct_complete >= 100);
    if (!isBullet || isClosed) return formatINR(interest);

    const principal = parseFloat(loan.Bal_Principal || loan.Loan_Amt || 0);
    const rate = parseFloat(loan.Rate_Pct || 0);
    const tenure = parseInt(loan.Tenure_Mos || 12, 10);
    const fullInterest = principal * (rate / 100.0) * (tenure / 12.0);
    return `Est: ${formatINR(interest)} <small style="color:#64748b;">(Full: ${formatINR(fullInterest)})</small>`;
}

async function paySingleEmi(recordNo) {
    const feedback = document.getElementById("loanFeedbackMsg");
    const loan = allLoansCache.find(l => l.Record_No === recordNo);
    if (!loan) {
        feedback.textContent = `Loan ${recordNo} not found.`;
        feedback.className = "feedback error";
        return;
    }

    if (isPaidInCurrentMonth(loan.Last_Paid)) {
        const monthLabel = new Date().toLocaleString("en-IN", { month: "long", year: "numeric" });
        feedback.textContent = `Payment already recorded for ${recordNo} in ${monthLabel}.`;
        feedback.className = "feedback error";
        renderLoansTable();
        return;
    }

    if (payInProgressRecordNos.has(recordNo)) {
        return;
    }

    const preview = getLoanPaymentPreview(loan);
    const confirmed = window.confirm(
        `Confirm EMI payment for ${recordNo}?\\n\\n` +
        `Loan: ${loan.Lender}\\n` +
        `Total loan amount: ${formatINR(loan.Loan_Amt)}\\n` +
        `EMI number: ${preview.emiNumber}\\n` +
        `Remaining principal: ${formatINR(preview.remainingPrincipal)}\\n` +
        `Interest for this payment: ${formatINR(preview.interest)}\\n` +
        `Principal to be paid: ${formatINR(preview.principalPaid)}\\n` +
        `New balance: ${formatINR(preview.newBalance)}`
    );
    if (!confirmed) {
        return;
    }

    payInProgressRecordNos.add(recordNo);
    const paymentButton = document.querySelector(`.btn-pay-emi[data-record-no="${recordNo}"]`);
    if (paymentButton) {
        paymentButton.disabled = true;
    }

    feedback.textContent = `Updating ${recordNo}...`;
    feedback.className = "feedback";

    try {
        const res = await fetch("/api/loans/pay", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ record_no: recordNo })
        });
        const data = await res.json();

        if (data.status === "success") {
            if (data.result.mode === "bullet_settled") {
                feedback.textContent = `Settled ${recordNo}: Recorded ${formatINR(data.result.interest_added)} simple interest, Bal Principal set to ₹ 0.00, Status: Closed.`;
            } else {
                feedback.textContent = `Updated ${recordNo}: EMIs paid ${data.result.emis_paid} (+${formatINR(data.result.interest_added)} interest added, Bal Principal: ${formatINR(data.result.bal_principal)}).`;
            }
            feedback.className = "feedback success";
            loadLoansDashboard();
        } else {
            feedback.textContent = data.message;
            feedback.className = "feedback error";
            payInProgressRecordNos.delete(recordNo);
            if (paymentButton) {
                paymentButton.disabled = false;
            }
        }
    } catch (err) {
        feedback.textContent = "Error updating loan payment.";
        feedback.className = "feedback error";
        payInProgressRecordNos.delete(recordNo);
        if (paymentButton) {
            paymentButton.disabled = false;
        }
    } finally {
        payInProgressRecordNos.delete(recordNo);
    }
}

function isPaidInCurrentMonth(lastPaid) {
    if (!lastPaid || lastPaid === "-") {
        return false;
    }

    const paidDate = new Date(lastPaid);
    if (Number.isNaN(paidDate.getTime())) {
        return false;
    }

    const today = new Date();
    return paidDate.getFullYear() === today.getFullYear()
        && paidDate.getMonth() === today.getMonth();
}

function getLoanPaymentPreview(loan) {
    const totalLoan = parseFloat(loan.Loan_Amt || 0);
    const balance = parseFloat(loan.Bal_Principal ?? totalLoan);
    const annualRate = parseFloat(loan.Rate_Pct || 0);
    const regularEmi = parseFloat(loan.EMI_Amt || 0);
    const firstEmi = parseFloat(loan.First_EMI_Amt || regularEmi);
    const tenure = parseInt(loan.Tenure_Mos || 1, 10);
    const paidParts = String(loan.EMIs_Paid || "0/1").split("/");
    const paid = parseInt(paidParts[0], 10) || 0;
    const nextPaid = paid + 1;

    // 1. Bullet / Zero-EMI loan mode
    if (regularEmi <= 0) {
        const interest = Math.round(balance * (annualRate / 100.0) * (tenure / 12.0));
        return {
            emiNumber: `${tenure}/${tenure}`,
            remainingPrincipal: balance,
            interest,
            principalPaid: balance,
            newBalance: 0
        };
    }

    // 2. Reducing-balance EMI calculation (integer-rounded like bank schedules)
    const monthlyRate = (annualRate / 100.0) / 12.0;
    const baseInterest = Math.round(balance * monthlyRate);

    let interest;
    let principalPaid;
    let newBalance;

    if (nextPaid === 1 && firstEmi > regularEmi) {
        // Month 1 includes upfront broken-period interest
        const brokenPeriodInterest = firstEmi - regularEmi;
        interest = baseInterest + brokenPeriodInterest;
        principalPaid = firstEmi - interest;
        newBalance = Math.max(balance - principalPaid, 0);
    } else if (nextPaid >= tenure) {
        // Final installment settles exact remaining balance
        interest = baseInterest;
        principalPaid = balance;
        newBalance = 0;
    } else {
        // Standard monthly installments (2 to tenure - 1)
        interest = baseInterest;
        principalPaid = Math.max(regularEmi - interest, 0);
        newBalance = Math.max(balance - principalPaid, 0);
    }

    return {
        emiNumber: `${nextPaid}/${tenure}`,
        remainingPrincipal: balance,
        interest,
        principalPaid,
        newBalance
    };
}

function renderLoanCharts(categoryTotals, loans) {
    const catCtx = document.getElementById("loanCategoryDoughnutChart").getContext("2d");
    const catLabels = Object.keys(categoryTotals);
    const catValues = Object.values(categoryTotals);

    if (loanCategoryChartInstance) loanCategoryChartInstance.destroy();
    loanCategoryChartInstance = new Chart(catCtx, {
        type: "doughnut",
        data: {
            labels: catLabels.length ? catLabels : ["No Loans"],
            datasets: [{
                data: catValues,
                backgroundColor: ["#2563eb", "#f59e0b", "#16a34a", "#8b5cf6", "#ef4444", "#06b6d4", "#64748b"]
            }]
        },
        options: {
            responsive: true,
            plugins: {
                legend: { position: "bottom" }
            }
        }
    });

    const progCtx = document.getElementById("loanProgressBarChart").getContext("2d");
    const loanLabels = loans.map(l => `${l.Record_No} (${l.Loan_Type})`);
    const paidCounts = loans.map(l => {
        const isBullet = parseFloat(l.EMI_Amt || 0) <= 0;
        if (isBullet) return l.Status === "Closed" ? parseInt(l.Tenure_Mos || 1, 10) : 0;
        const parts = String(l.EMIs_Paid || "0/1").split("/");
        return parseInt(parts.at(0), 10) || 0;
    });
    const topBadges = loans.map(l => {
        const isBullet = parseFloat(l.EMI_Amt || 0) <= 0;
        if (isBullet) return l.Status === "Closed" ? "Settled" : "Bullet";
        return `${l.EMIs_Paid} EMIs`;
    });
    const maxTenure = Math.max(...loans.map(l => parseInt(l.Tenure_Mos || 12, 10)), 12);

    if (loanProgressChartInstance) loanProgressChartInstance.destroy();
    loanProgressChartInstance = new Chart(progCtx, {
        type: "bar",
        data: {
            labels: loanLabels,
            datasets: [{
                label: "EMIs Paid (Months)",
                data: paidCounts,
                topLabels: topBadges,
                backgroundColor: "#16a34a",
                borderRadius: 4
            }]
        },
        options: {
            responsive: true,
            scales: {
                y: { beginAtZero: true, max: maxTenure }
            }
        }
    });
}

/** Pre-Closure Modal Functions */
function applyDefaultForeclosureTier(loan) {
    const paidCount = parseInt(String(loan.EMIs_Paid || "0").split("/")[0], 10) || 0;
    const fundSource = document.getElementById("pcFundSource").value;
    const hintEl = document.getElementById("pcWaiverHint");

    // Standard HDFC Personal Loan tiered schedule: <=24 EMIs: 4%, 25-36 EMIs: 3%, >36 EMIs: 2%
    let tierPct = 4.0;
    if (paidCount > 36) tierPct = 2.0;
    else if (paidCount > 24) tierPct = 3.0;

    if (fundSource === "own" && paidCount >= 12) {
        document.getElementById("pcPenaltyPct").value = "0";
        hintEl.textContent = `Own Funds selected (${paidCount} EMIs paid ≥ 12): Foreclosure fee defaulted to 0% (editable if your sanction letter differs).`;
        hintEl.style.color = "#198754";
    } else if (fundSource === "own" && paidCount < 12) {
        document.getElementById("pcPenaltyPct").value = String(tierPct);
        hintEl.textContent = `Own Funds selected (${paidCount}/12 EMIs paid): HDFC typically waives fees only after 12 EMIs; defaulted to ${tierPct}% (set to 0 if waived).`;
        hintEl.style.color = "#b45309";
    } else {
        document.getElementById("pcPenaltyPct").value = String(tierPct);
        hintEl.textContent = `Balance Transfer / Other selected (${paidCount} EMIs paid): Standard ${tierPct}% foreclosure fee + GST applies.`;
        hintEl.style.color = "#555";
    }
}

function openPrecloseModal(recordNo) {
    const loan = allLoansCache.find(l => l.Record_No === recordNo);
    if (!loan) return;

    activePrecloseLoan = loan;
    const paidCount = parseInt(String(loan.EMIs_Paid || "0").split("/")[0], 10) || 0;
    const tenure = parseInt(loan.Tenure_Mos || 1, 10);

    document.getElementById("pcRecordNoLabel").textContent = loan.Record_No;
    document.getElementById("pcLenderSummary").textContent =
        `${loan.Lender} • ${loan.Loan_Type} (${loan.Rate_Pct}% p.a. | ${paidCount}/${tenure} EMIs paid)`;
    document.getElementById("pcEmisTag").textContent = `${paidCount}/${tenure} (Pre-Closed)`;

    document.getElementById("pcClosureDate").value = new Date().toISOString().split("T")[0];
    document.getElementById("pcFundSource").value = "own";
    document.getElementById("pcGstPct").value = "18";
    document.getElementById("pcOtherCharges").value = "0";

    applyDefaultForeclosureTier(loan);
    recalculatePrecloseModal();
    document.getElementById("precloseModal").style.display = "flex";
}

function closePrecloseModal() {
    document.getElementById("precloseModal").style.display = "none";
    activePrecloseLoan = null;
}

function getPreclosureBreakdown(loan) {
    const outPrincipal = parseFloat(loan.Bal_Principal || 0);
    const annualRate = parseFloat(loan.Rate_Pct || 0);
    const closureDateStr = document.getElementById("pcClosureDate").value;
    const penaltyPct = parseFloat(document.getElementById("pcPenaltyPct").value || 0);
    const gstPct = parseFloat(document.getElementById("pcGstPct").value || 0);
    const otherCharges = parseFloat(document.getElementById("pcOtherCharges").value || 0);

    const refDateRaw = (loan.Last_Paid && loan.Last_Paid !== "-") ? loan.Last_Paid : loan.Start_Date;
    let daysElapsed = 0;
    if (refDateRaw && closureDateStr) {
        const refDate = new Date(String(refDateRaw).slice(0, 10));
        const closeDate = new Date(closureDateStr);
        daysElapsed = Math.max(0, Math.round((closeDate - refDate) / (1000 * 60 * 60 * 24)));
    }

    const accruedInterest = Math.round(outPrincipal * (annualRate / 100.0) * (daysElapsed / 365.0));
    const penaltyFee = Math.round(outPrincipal * (penaltyPct / 100.0));
    const gstAmount = Math.round(penaltyFee * (gstPct / 100.0));
    const totalChargesAndInterest = accruedInterest + penaltyFee + gstAmount + otherCharges;
    const totalPayable = Math.max(outPrincipal + totalChargesAndInterest, 0);

    return {
        outPrincipal,
        daysElapsed,
        accruedInterest,
        penaltyFee,
        gstAmount,
        otherCharges,
        totalChargesAndInterest,
        totalPayable
    };
}

function recalculatePrecloseModal() {
    if (!activePrecloseLoan) return;
    const b = getPreclosureBreakdown(activePrecloseLoan);

    document.getElementById("pcOutPrincipal").textContent = formatINR(b.outPrincipal);
    document.getElementById("pcDaysElapsed").textContent = b.daysElapsed;
    document.getElementById("pcAccruedInterest").textContent = formatINR(b.accruedInterest);
    document.getElementById("pcFeeAndGst").textContent = formatINR(b.penaltyFee + b.gstAmount + b.otherCharges);
    document.getElementById("pcTotalPayable").textContent = formatINR(b.totalPayable);
}

document.addEventListener("DOMContentLoaded", () => {
    const fundSourceEl = document.getElementById("pcFundSource");
    if (fundSourceEl) {
        fundSourceEl.addEventListener("change", () => {
            if (activePrecloseLoan) {
                applyDefaultForeclosureTier(activePrecloseLoan);
                recalculatePrecloseModal();
            }
        });
    }

    ["pcClosureDate", "pcPenaltyPct", "pcGstPct", "pcOtherCharges"].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.addEventListener("input", recalculatePrecloseModal);
    });
});

async function submitLoanPreclosure() {
    if (!activePrecloseLoan) return;
    const recordNo = activePrecloseLoan.Record_No;
    const b = getPreclosureBreakdown(activePrecloseLoan);
    const closureDate = document.getElementById("pcClosureDate").value;

    const confirmed = window.confirm(
        `Confirm Pre-Closure for ${recordNo}?\n\n` +
        `Principal to Settle: ${formatINR(b.outPrincipal)}\n` +
        `Accrued Interest: ${formatINR(b.accruedInterest)}\n` +
        `Foreclosure Fee + GST + Other: ${formatINR(b.penaltyFee + b.gstAmount + b.otherCharges)}\n` +
        `Total Payable: ${formatINR(b.totalPayable)}\n\n` +
        `Status will be set to Closed.`
    );
    if (!confirmed) return;

    const btn = document.getElementById("pcConfirmBtn");
    const feedback = document.getElementById("loanFeedbackMsg");
    btn.disabled = true;

    try {
        const res = await fetch("/api/loans/pay", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                record_no: recordNo,
                action_mode: "preclose",
                closure_date: closureDate,
                accrued_interest: b.accruedInterest,
                foreclosure_fee: b.penaltyFee,
                foreclosure_gst: b.gstAmount,
                other_charges: b.otherCharges,
                total_payable: b.totalPayable
            })
        });
        const data = await res.json();

        if (data.status === "success") {
            closePrecloseModal();
            feedback.textContent = `Pre-closed ${recordNo}: Settled ${formatINR(b.outPrincipal)} principal + ${formatINR(b.accruedInterest)} interest + ${formatINR(b.penaltyFee + b.gstAmount + b.otherCharges)} fees (${data.result.emis_paid}).`;
            feedback.className = "feedback success";
            loadLoansDashboard();
        } else {
            feedback.textContent = data.message;
            feedback.className = "feedback error";
        }
    } catch (err) {
        feedback.textContent = "Error processing loan pre-closure.";
        feedback.className = "feedback error";
    } finally {
        btn.disabled = false;
    }
}

window.deleteLoanRecord = async function(recordNo) {
    const loan = allLoansCache.find(l => l.Record_No === recordNo);
    const lenderLabel = loan ? ` (${loan.Lender} - ${loan.Loan_Type})` : "";

    const confirmed = window.confirm(
        `Delete loan ${recordNo}${lenderLabel}?\n\n` +
        `This will permanently remove the loan and all its payment records from EMI History.`
    );
    if (!confirmed) return;

    const feedback = document.getElementById("loanFeedbackMsg");
    if (feedback) {
        feedback.textContent = `Deleting ${recordNo}...`;
        feedback.className = "feedback";
    }

    try {
        const res = await fetch(`/api/loans/${encodeURIComponent(recordNo)}`, {
            method: "DELETE"
        });
        const data = await res.json();

        if (data.status === "success") {
            if (feedback) {
                feedback.textContent = `Deleted ${recordNo} and its EMI history records.`;
                feedback.className = "feedback success";
            }
            loadLoansDashboard();
        } else if (feedback) {
            feedback.textContent = data.message || `Failed to delete ${recordNo}.`;
            feedback.className = "feedback error";
        }
    } catch (err) {
        console.error("Delete error:", err);
        if (feedback) {
            feedback.textContent = `Error deleting ${recordNo}.`;
            feedback.className = "feedback error";
        }
    }
};


