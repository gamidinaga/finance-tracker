let taxTypeChartInstance = null;
let taxYearlyBarChartInstance = null;
let allTaxesCache = [];
let taxCurrentPage = 1;
const taxPageSize = 25;

function formatINR(val) {
    return "₹ " + parseFloat(val || 0).toLocaleString("en-IN", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    });
}

document.addEventListener("DOMContentLoaded", () => {
    //document.getElementById("taxDatePaid").valueAsDate = new Date();
    document.getElementById("taxTypeFilter").addEventListener("change", renderTaxesTable);
    document.getElementById("taxSearchFilter").addEventListener("input", () => {
        taxCurrentPage = 1;
        renderTaxesTable();
    });
    document.getElementById("taxSortFilter").addEventListener("change", renderTaxesTable);
    document.getElementById("taxPrevPage").addEventListener("click", () => {
        taxCurrentPage = Math.max(1, taxCurrentPage - 1);
        renderTaxesTable();
    });
    document.getElementById("taxNextPage").addEventListener("click", () => {
        taxCurrentPage += 1;
        renderTaxesTable();
    });
    ["taxChartFromDate", "taxChartToDate"].forEach(id => {
        document.getElementById(id).addEventListener("change", applyTaxChartFilter);
    });
    document.getElementById("clearTaxChartFilter").addEventListener("click", () => {
        document.getElementById("taxChartFromDate").value = "";
        document.getElementById("taxChartToDate").value = "";
        applyTaxChartFilter();
    });

    loadTaxesDashboard();

    document.getElementById("taxForm").addEventListener("submit", async (e) => {
        e.preventDefault();
        const feedback = document.getElementById("taxFeedbackMsg");
        const editRecordNo = document.getElementById("editRecordNo").value;
        const isEdit = editRecordNo !== "";

        feedback.textContent = isEdit ? `Updating ${editRecordNo}...` : "Saving property tax to Excel...";
        feedback.className = "feedback";

        const payload = {
            record_no: editRecordNo,
            property_type: document.getElementById("taxPropertyType").value,
            property: document.getElementById("taxProperty").value,
            area: document.getElementById("taxArea").value || "-",
            from_date: document.getElementById("taxFromDate").value,
            to_date: document.getElementById("taxToDate").value,
            location: document.getElementById("taxLocation").value || "-",
            amt_paid: document.getElementById("taxAmtPaid").value,
            date_paid: document.getElementById("taxDatePaid").value,
            comments: document.getElementById("taxComments").value || "-",
            due_date: document.getElementById("taxDueDate").value,
            assessed_amt: document.getElementById("taxAssessedAmt").value,
            penalty_amt: document.getElementById("taxPenaltyAmt").value,
            outstanding_amt: document.getElementById("taxOutstandingAmt").value,
            receipt_no: document.getElementById("taxReceiptNo").value || "-",
            payment_channel: document.getElementById("taxPaymentChannel").value || "-"
        };

        try {
            const response = await fetch("/api/taxes", {
                method: isEdit ? "PUT" : "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });
            const data = await response.json();

            if (data.status === "success") {
                feedback.textContent = isEdit
                    ? `Updated ${data.result.record_no} (${formatINR(data.result.amt_paid)}) successfully!`
                    : `Saved ${data.result.record_no} (${data.result.property}: ${formatINR(data.result.amt_paid)})!`;
                feedback.className = "feedback success";
                clearTaxForm(false);
                loadTaxesDashboard();
            } else {
                feedback.textContent = data.message;
                feedback.className = "feedback error";
            }
        } catch (err) {
            feedback.textContent = "Server error. Make sure the app is running.";
            feedback.className = "feedback error";
        }
    });

    document.getElementById("clearTaxBtn").addEventListener("click", () => clearTaxForm(true));

    const fromDate = document.getElementById("taxFromDate");
    const toDate = document.getElementById("taxToDate");
    [fromDate, toDate].forEach(input => input.addEventListener("change", () => {
        if (fromDate.value && toDate.value && fromDate.value > toDate.value) {
            toDate.setCustomValidity("To Date cannot be earlier than From Date.");
        } else {
            toDate.setCustomValidity("");
        }
    }));
});

function startEditTax(recordNo) {
    const rec = allTaxesCache.find(r => r.Record_No === recordNo);
    if (!rec) return;

    const isIsoDate = (v) => typeof v === "string" && /^\d{4}-\d{2}-\d{2}$/.test(v);

    document.getElementById("editRecordNo").value = rec.Record_No;
    document.getElementById("taxFormTitle").textContent = `Edit Tax Record (${rec.Record_No})`;
    document.getElementById("saveTaxBtn").textContent = "Update Tax";

    document.getElementById("taxPropertyType").value = rec.Property_Type || "Agricultural Land";
    document.getElementById("taxProperty").value = (rec.Property && rec.Property !== "-" && rec.Property !== "N/A") ? rec.Property : "";
    document.getElementById("taxArea").value = (rec.Area && rec.Area !== "-" && rec.Area !== "N/A") ? rec.Area : "";
    document.getElementById("taxFromDate").value = isIsoDate(rec.From_Date) ? rec.From_Date : "";
    document.getElementById("taxToDate").value = isIsoDate(rec.To_Date) ? rec.To_Date : "";
    document.getElementById("taxLocation").value = (rec.Location && rec.Location !== "-" && rec.Location !== "N/A") ? rec.Location : "";
    document.getElementById("taxAmtPaid").value = (rec.Amt_Paid && parseFloat(rec.Amt_Paid) > 0) ? rec.Amt_Paid : "";
    document.getElementById("taxDatePaid").value = isIsoDate(rec.Date_Paid) ? rec.Date_Paid : "";
    document.getElementById("taxComments").value = (rec.Comments && rec.Comments !== "-" && rec.Comments !== "N/A") ? rec.Comments : "";
    document.getElementById("taxDueDate").value = isIsoDate(rec.Due_Date) ? rec.Due_Date : "";
    document.getElementById("taxAssessedAmt").value = rec.Assessed_Amt > 0 ? rec.Assessed_Amt : "";
    document.getElementById("taxPenaltyAmt").value = rec.Penalty_Amt > 0 ? rec.Penalty_Amt : "";
    document.getElementById("taxOutstandingAmt").value = rec.Outstanding_Amt > 0 ? rec.Outstanding_Amt : "";
    document.getElementById("taxReceiptNo").value = (rec.Receipt_No && rec.Receipt_No !== "-" && rec.Receipt_No !== "N/A") ? rec.Receipt_No : "";
    document.getElementById("taxPaymentChannel").value = (rec.Payment_Channel && rec.Payment_Channel !== "-" && rec.Payment_Channel !== "N/A") ? rec.Payment_Channel : "";

    window.scrollTo({ top: 0, behavior: "smooth" });
}

function clearTaxForm(clearMessage) {
    document.getElementById("taxForm").reset();
    document.getElementById("editRecordNo").value = "";
    document.getElementById("taxFormTitle").textContent = "Add Property Tax Payment";
    document.getElementById("saveTaxBtn").textContent = "Save Tax";
    if (clearMessage) {
        document.getElementById("taxFeedbackMsg").textContent = "";
    }
}

async function deleteTaxRecord(recordNo) {
    const record = allTaxesCache.find(r => r.Record_No === recordNo);
    const propertyName = record && record.Property && record.Property !== "-"
        ? record.Property
        : "Unknown Property";
    const confirmationMessage =
        `PERMANENT DELETE\n\n` +
        `Record: ${recordNo}\n` +
        `Property: ${propertyName}\n\n` +
        `This record will be permanently removed from Property_Taxes.xlsx.\n` +
        `This action cannot be undone.\n\n` +
        `Do you want to delete it?`;

    if (!window.confirm(confirmationMessage)) {
        return;
    }

    const feedback = document.getElementById("taxFeedbackMsg");
    feedback.textContent = `Deleting ${recordNo}...`;
    feedback.className = "feedback";

    try {
        const res = await fetch(`/api/taxes/${encodeURIComponent(recordNo)}`, { method: "DELETE" });
        const data = await res.json();

        if (data.status === "success") {
            feedback.textContent = `Deleted ${recordNo} permanently from Property_Taxes.xlsx.`;
            feedback.className = "feedback success";
            if (document.getElementById("editRecordNo").value === recordNo) {
                clearTaxForm(false);
            }
            loadTaxesDashboard();
        } else {
            feedback.textContent = data.message;
            feedback.className = "feedback error";
        }
    } catch (err) {
        feedback.textContent = "Error deleting property tax record.";
        feedback.className = "feedback error";
    }
}

async function loadTaxesDashboard() {
    try {
        const res = await fetch("/api/taxes");
        const json = await res.json();

        if (json.status !== "success") {
            document.getElementById("taxFeedbackMsg").textContent = json.message;
            document.getElementById("taxFeedbackMsg").className = "feedback error";
            return;
        }

        const { file_path, records, type_totals, yearly_totals } = json.data;
        allTaxesCache = records;

        document.getElementById("activeFilePath").textContent = file_path.split("\\").slice(-2).join(" \\ ");

        renderTaxesTable();
        renderTaxCharts(type_totals, yearly_totals);
    } catch (err) {
        console.error("Failed to load property tax records:", err);
    }
}

function isTaxOverdue(record) {
    if (!record.Due_Date || parseFloat(record.Outstanding_Amt || 0) <= 0) return false;
    const due = new Date(`${record.Due_Date}T00:00:00`);
    if (Number.isNaN(due.getTime())) return false;
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    return due < today;
}

function renderTaxesTable() {
    const typeFilter = document.getElementById("taxTypeFilter").value;
    const search = (document.getElementById("taxSearchFilter").value || "").trim().toLowerCase();
    const sort = document.getElementById("taxSortFilter").value;
    const tbody = document.getElementById("taxesTableBody");

    let filtered = allTaxesCache.filter(r => typeFilter === "ALL" || r.Property_Type === typeFilter);
    if (search) {
        filtered = filtered.filter(r => [
            r.Record_No, r.Property_Type, r.Property, r.Area, r.Location,
            r.Comments, r.Receipt_No, r.Payment_Channel
        ].some(value => String(value || "").toLowerCase().includes(search)));
    }

    filtered.sort((a, b) => {
        if (sort === "amount_desc") return parseFloat(b.Amt_Paid || 0) - parseFloat(a.Amt_Paid || 0);
        if (sort === "amount_asc") return parseFloat(a.Amt_Paid || 0) - parseFloat(b.Amt_Paid || 0);
        if (sort === "property_asc") return String(a.Property || "").localeCompare(String(b.Property || ""));
        if (sort === "record_desc") return String(b.Record_No || "").localeCompare(String(a.Record_No || ""));
        if (sort === "date_asc") return String(a.Date_Paid || "").localeCompare(String(b.Date_Paid || ""));
        return String(b.Date_Paid || "").localeCompare(String(a.Date_Paid || ""));
    });

    const pageCount = Math.max(1, Math.ceil(filtered.length / taxPageSize));
    taxCurrentPage = Math.min(taxCurrentPage, pageCount);
    const start = (taxCurrentPage - 1) * taxPageSize;
    const pageRows = filtered.slice(start, start + taxPageSize);

    tbody.innerHTML = "";
    if (filtered.length === 0) {
        const tr = document.createElement("tr");
        const td = document.createElement("td");
        td.colSpan = 17;
        td.textContent = "No property tax records found for this filter.";
        tr.appendChild(td);
        tbody.appendChild(tr);
    } else {
        pageRows.forEach(r => {
            const tr = document.createElement("tr");
            const recordNo = String(r.Record_No || "");
            const values = [
                recordNo,
                r.Property_Type,
                r.Property,
                r.Area,
                r.From_Date,
                r.To_Date,
                r.Location,
                formatINR(r.Amt_Paid),
                r.Date_Paid,
                r.Comments,
                r.Due_Date,
                parseFloat(r.Assessed_Amt || 0) > 0 ? formatINR(r.Assessed_Amt) : "-",
                parseFloat(r.Penalty_Amt || 0) > 0 ? formatINR(r.Penalty_Amt) : "-",
                parseFloat(r.Outstanding_Amt || 0) > 0
                    ? `${formatINR(r.Outstanding_Amt)}${isTaxOverdue(r) ? " (Overdue)" : ""}`
                    : "₹0.00",
                r.Receipt_No,
                r.Payment_Channel
            ];

            values.forEach((value, index) => {
                const td = document.createElement("td");
                td.textContent = value == null || value === "" ? "-" : String(value);
                if (index === 0 || index === 2 || index === 7) {
                    const strong = document.createElement("strong");
                    strong.textContent = td.textContent;
                    td.textContent = "";
                    td.appendChild(strong);
                    if (index === 7) strong.style.color = "#166534";
                }
                tr.appendChild(td);
            });

            const actionTd = document.createElement("td");
            const actionGroup = document.createElement("div");
            actionGroup.className = "action-group";
            const editButton = document.createElement("button");
            editButton.type = "button";
            editButton.className = "btn-edit-loan";
            editButton.textContent = "Edit";
            editButton.addEventListener("click", () => startEditTax(recordNo));
            const deleteButton = document.createElement("button");
            deleteButton.type = "button";
            deleteButton.className = "btn-pay-emi";
            deleteButton.style.backgroundColor = "#dc2626";
            deleteButton.textContent = "Delete";
            deleteButton.addEventListener("click", () => deleteTaxRecord(recordNo));
            actionGroup.append(editButton, deleteButton);
            actionTd.appendChild(actionGroup);
            tr.appendChild(actionTd);
            tbody.appendChild(tr);
        });
    }

    document.getElementById("taxPageLabel").textContent =
        filtered.length ? `Page ${taxCurrentPage} of ${pageCount} (${filtered.length} records)` : "0 records";
    document.getElementById("taxPrevPage").disabled = taxCurrentPage <= 1;
    document.getElementById("taxNextPage").disabled = taxCurrentPage >= pageCount;
}

function applyTaxChartFilter() {
    const from = document.getElementById("taxChartFromDate").value;
    const to = document.getElementById("taxChartToDate").value;
    if (from && to && from > to) {
        document.getElementById("taxFeedbackMsg").textContent = "Chart From Date cannot be later than To Date.";
        document.getElementById("taxFeedbackMsg").className = "feedback error";
        return;
    }

    const typeTotals = {};
    const yearlyTotals = {};
    allTaxesCache.forEach(r => {
        const datePaid = String(r.Date_Paid || "");
        if (from && (!datePaid || datePaid < from)) return;
        if (to && (!datePaid || datePaid > to)) return;
        const amount = parseFloat(r.Amt_Paid || 0);
        const propertyType = String(r.Property_Type || "Other");
        typeTotals[propertyType] = roundCurrency((typeTotals[propertyType] || 0) + amount);
        const year = /^\d{4}/.test(datePaid) ? datePaid.slice(0, 4) : "Other";
        yearlyTotals[year] = roundCurrency((yearlyTotals[year] || 0) + amount);
    });
    renderTaxCharts(typeTotals, yearlyTotals);
}

function roundCurrency(value) {
    return Math.round((value + Number.EPSILON) * 100) / 100;
}

function renderTaxCharts(typeTotals, yearlyTotals) {
    const typeCtx = document.getElementById("taxTypeDoughnutChart").getContext("2d");
    const typeLabels = Object.keys(typeTotals);
    const typeValues = Object.values(typeTotals);

    if (taxTypeChartInstance) taxTypeChartInstance.destroy();
    taxTypeChartInstance = new Chart(typeCtx, {
        type: "doughnut",
        data: {
            labels: typeLabels.length ? typeLabels : ["No Tax Data"],
            datasets: [{
                data: typeValues,
                backgroundColor: ["#16a34a", "#2563eb", "#f59e0b", "#8b5cf6", "#64748b"]
            }]
        },
        options: { responsive: true, plugins: { legend: { position: "bottom" } } }
    });

    const barCtx = document.getElementById("taxYearlyBarChart").getContext("2d");
    const years = Object.keys(yearlyTotals).sort();
    const yearValues = years.map(y => yearlyTotals[y]);

    if (taxYearlyBarChartInstance) taxYearlyBarChartInstance.destroy();
    taxYearlyBarChartInstance = new Chart(barCtx, {
        type: "bar",
        data: {
            labels: years,
            datasets: [{
                label: "Total Tax Paid (₹ INR)",
                data: yearValues,
                backgroundColor: "#2563eb",
                borderRadius: 4
            }]
        },
        options: { responsive: true, scales: { y: { beginAtZero: true } } }
    });
}
