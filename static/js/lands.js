let landCategoryChartInstance = null;
let landCostBarChartInstance = null;
let allLandsCache = [];

function formatINR(val) {
    return "₹ " + parseFloat(val || 0).toLocaleString("en-IN", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    });
}

document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("registerDate").valueAsDate = new Date();

    // Live auto-calculations when Acres, Cost of Land Alone, Gov Value, Reg %, Reg Charges, or Other Exp change
    ["landAreaAcres", "costOfLandAlone", "govValue", "regChargesPct", "registerCharges", "otherExpenses"].forEach(id => {
        const el = document.getElementById(id);
        if (el) {
            el.addEventListener("input", () => recalculateLandTotals(id));
        }
    });

    document.getElementById("landTypeFilter").addEventListener("change", renderLandsTable);

    loadLandsDashboard();

    document.getElementById("landForm").addEventListener("submit", async (e) => {
        e.preventDefault();
        const feedback = document.getElementById("landFeedbackMsg");
        const editLandId = document.getElementById("editLandId").value;
        const isEdit = editLandId !== "";

        feedback.textContent = isEdit ? `Updating ${editLandId}...` : "Saving land record to Excel...";
        feedback.className = "feedback";

        const payload = {
            land_id: editLandId,
            land_type: document.getElementById("landType").value,
			acquisition_type: document.getElementById("acquisitionType").value,
            land_seller: document.getElementById("landSeller").value,
            land_buyer: document.getElementById("landBuyer").value,
            land_area_acres: parseFloat(document.getElementById("landAreaAcres").value || 0),
            acct_no_act: document.getElementById("acctNoAct").value || "-",
            acct_no_changed: document.getElementById("acctNoChanged").value || "-",
            survey_no: document.getElementById("surveyNo").value || "-",
            register_date: document.getElementById("registerDate").value,
            cost_of_land_alone: parseFloat(document.getElementById("costOfLandAlone").value || 0),
            land_value_as_per_gov: parseFloat(document.getElementById("govValue").value || 0),
            reg_charges_pct: parseFloat(document.getElementById("regChargesPct").value || 0),
            register_charges: parseFloat(document.getElementById("registerCharges").value || 0),
            other_expenses: parseFloat(document.getElementById("otherExpenses").value || 0),
            witness: document.getElementById("witnessName").value || "-",
            register_office: document.getElementById("registerOffice").value || "-"
        };

        try {
            const response = await fetch("/api/lands", {
                method: isEdit ? "PUT" : "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });
            const data = await response.json();

            if (data.status === "success") {
                feedback.textContent = isEdit
                    ? `Updated ${data.result.land_id} (Total Cost: ${formatINR(data.result.total_cost)}) successfully!`
                    : `Saved ${data.result.land_id} (${data.result.land_type}, Cost/Cent: ${formatINR(data.result.cost_per_cent)})!`;
                feedback.className = "feedback success";
                clearLandForm(false);
                loadLandsDashboard();
            } else {
                feedback.textContent = data.message;
                feedback.className = "feedback error";
            }
        } catch (err) {
            feedback.textContent = "Server error. Make sure the app is running.";
            feedback.className = "feedback error";
        }
    });

    document.getElementById("clearLandBtn").addEventListener("click", () => clearLandForm(true));
});

function recalculateLandTotals(changedFieldId) {
    const acres = parseFloat(document.getElementById("landAreaAcres").value) || 0;
    const totalCents = acres * 100.0;
    const costAlone = parseFloat(document.getElementById("costOfLandAlone").value) || 0;
    const govVal = parseFloat(document.getElementById("govValue").value) || 0;
    const regPct = parseFloat(document.getElementById("regChargesPct").value) || 0;
    const otherExp = parseFloat(document.getElementById("otherExpenses").value) || 0;

    const regInput = document.getElementById("registerCharges");
    if (changedFieldId === "govValue" || changedFieldId === "regChargesPct") {
        const calcReg = govVal * (regPct / 100.0);
        regInput.value = calcReg > 0 ? calcReg.toFixed(2) : "";
    }
    const regCharges = parseFloat(regInput.value) || 0;

    // Cost per cent strictly excludes registration and other expenses
    const costPerCent = totalCents > 0 ? (costAlone / totalCents) : 0;
    document.getElementById("costPerCentPreview").value =
        totalCents > 0 ? `${formatINR(costPerCent)} (${totalCents.toFixed(1)} cents)` : "";

    const totalCost = costAlone + regCharges + otherExp;
    document.getElementById("totalLandCostPreview").value = totalCost > 0 ? formatINR(totalCost) : "";
}

function startEditLand(landId) {
    const land = allLandsCache.find(l => l.Land_ID === landId);
	const rawEditPct = parseFloat(land.Reg_Charges_Pct || 0);
    document.getElementById("regChargesPct").value =
    (rawEditPct > 0 && rawEditPct < 1) ? (rawEditPct * 100).toFixed(2) : rawEditPct;

    if (!land) return;

    document.getElementById("editLandId").value = land.Land_ID;
    document.getElementById("landFormTitle").textContent = `Edit Land Record (${land.Land_ID})`;
    document.getElementById("saveLandBtn").textContent = "Update Land";
    document.getElementById("landType").value = land.Land_Type || "Agricultural Land";
	document.getElementById("acquisitionType").value = land.Acquisition_Type || "Purchased (New)";
    document.getElementById("landSeller").value = land.Land_Seller_Old_Owner !== "-" ? land.Land_Seller_Old_Owner : "";
    document.getElementById("landBuyer").value = land.Land_Buyer_New_Owner !== "-" ? land.Land_Buyer_New_Owner : "";
    document.getElementById("landAreaAcres").value = land.Land_Area_Acres || 0;
    document.getElementById("acctNoAct").value = land.Acct_No_Act !== "-" ? land.Acct_No_Act : "";
    document.getElementById("acctNoChanged").value = land.Acct_No_Changed !== "-" ? land.Acct_No_Changed : "";
    document.getElementById("surveyNo").value = land.Survey_No !== "-" ? land.Survey_No : "";
    document.getElementById("registerDate").value = land.Register_Date !== "-" ? land.Register_Date : "";
    document.getElementById("registerOffice").value = land.Register_Office !== "-" ? land.Register_Office : "";
    document.getElementById("witnessName").value = land.Witness_At_Time_Of_Buy !== "-" ? land.Witness_At_Time_Of_Buy : "";
    document.getElementById("costOfLandAlone").value = land.Cost_Of_Land_Alone || 0;
    document.getElementById("govValue").value = land.Land_Value_As_Per_Gov || 0;
    document.getElementById("regChargesPct").value = land.Reg_Charges_Pct || 0;
    document.getElementById("registerCharges").value = land.Register_Charges || 0;
    document.getElementById("otherExpenses").value = land.Other_Expenses || 0;

    recalculateLandTotals("edit");
    window.scrollTo({ top: 0, behavior: "smooth" });
}

function clearLandForm(clearMessage) {
    document.getElementById("landForm").reset();
    document.getElementById("editLandId").value = "";
    document.getElementById("costPerCentPreview").value = "";
    document.getElementById("totalLandCostPreview").value = "";
    document.getElementById("landFormTitle").textContent = "Add New Land Record";
    document.getElementById("saveLandBtn").textContent = "Save Land";
    document.getElementById("registerDate").valueAsDate = new Date();
    if (clearMessage) {
        document.getElementById("landFeedbackMsg").textContent = "";
    }
}
async function loadLandsDashboard() {
    try {
        const res = await fetch("/api/lands");
        const json = await res.json();

        if (json.status !== "success") {
            document.getElementById("landFeedbackMsg").textContent = json.message;
            document.getElementById("landFeedbackMsg").className = "feedback error";
            return;
        }

        const { file_path, records, type_totals } = json.data;
        allLandsCache = records;

        document.getElementById("activeFilePath").textContent = file_path.split("\\").slice(-2).join(" \\ ");

        renderLandsTable();
        renderLandCharts(type_totals, records);
    } catch (err) {
        console.error("Failed to load land records:", err);
    }
}

function renderLandsTable() {
    const typeFilter = document.getElementById("landTypeFilter").value;
    const tbody = document.getElementById("landsTableBody");

    const filtered = allLandsCache.filter(r => typeFilter === "ALL" || r.Land_Type === typeFilter);

    tbody.innerHTML = "";
    if (filtered.length === 0) {
        tbody.innerHTML = `<tr><td colspan="20">No land records found for this filter.</td></tr>`;
        return;
    }

    filtered.forEach(r => {
        const acres = parseFloat(r.Land_Area_Acres || 0);
        const cents = parseFloat(r.Total_Cents || (acres * 100));
        const tr = document.createElement("tr");
		const rawPct = parseFloat(r.Reg_Charges_Pct || 0);
        const displayPct = (rawPct > 0 && rawPct < 1)
            ? (rawPct * 100).toFixed(2).replace(/\.00$/, "")
            : rawPct.toFixed(2).replace(/\.00$/, "");


        tr.innerHTML = `
            <td><strong>${r.Land_ID}</strong></td>
            <td>${r.Land_Type}</td>
			<td>${r.Acquisition_Type || "Purchased (New)"}</td>
            <td>${r.Land_Seller_Old_Owner}</td>
            <td>${r.Land_Buyer_New_Owner}</td>
            <td><strong>${acres} Ac</strong> <small style="color:#64748b;">(${cents.toFixed(1)}c)</small></td>
            <td>${r.Acct_No_Act}</td>
            <td>${r.Acct_No_Changed}</td>
            <td>${r.Survey_No}</td>
            <td>${r.Register_Date}</td>
            <td>${formatINR(r.Cost_Of_Land_Alone)}</td>
            <td><strong>${formatINR(r.Cost_Per_Cent)}</strong></td>
            <td>${formatINR(r.Land_Value_As_Per_Gov)}</td>
            <td>${displayPct}%</td>
            <td>${formatINR(r.Register_Charges)}</td>
            <td>${formatINR(r.Other_Expenses)}</td>
            <td><strong style="color:#166534;">${formatINR(r.Total_Cost)}</strong></td>
            <td>${r.Witness_At_Time_Of_Buy}</td>
            <td>${r.Register_Office}</td>
         <td>
             <div class="action-group">
                 <button class="btn-edit-loan" onclick="startEditLand('${r.Land_ID}')">Edit</button>
                 <button class="btn-pay-emi" style="background-color:#dc2626;" onclick="deleteLandRecord('${r.Land_ID}')">Delete</button>
             </div>
         </td>


        `;
        tbody.appendChild(tr);
    });
}

async function deleteLandRecord(landId) {
    if (!confirm(`Are you sure you want to permanently delete ${landId} from Land_Details.xlsx?`)) {
        return;
    }

    const feedback = document.getElementById("landFeedbackMsg");
    feedback.textContent = `Deleting ${landId}...`;
    feedback.className = "feedback";

    try {
        const res = await fetch(`/api/lands/${encodeURIComponent(landId)}`, {
            method: "DELETE"
        });
        const data = await res.json();

        if (data.status === "success") {
            feedback.textContent = `Deleted ${landId} permanently from Land_Details.xlsx.`;
            feedback.className = "feedback success";
            if (document.getElementById("editLandId").value === landId) {
                clearLandForm(false);
            }
            loadLandsDashboard();
        } else {
            feedback.textContent = data.message;
            feedback.className = "feedback error";
        }
    } catch (err) {
        feedback.textContent = "Error deleting land record.";
        feedback.className = "feedback error";
    }
}

function renderLandCharts(typeTotals, records) {
    const catCtx = document.getElementById("landCategoryDoughnutChart").getContext("2d");
    const catLabels = Object.keys(typeTotals);
    const catValues = Object.values(typeTotals);

    if (landCategoryChartInstance) landCategoryChartInstance.destroy();
    landCategoryChartInstance = new Chart(catCtx, {
        type: "doughnut",
        data: {
            labels: catLabels.length ? catLabels : ["No Land Data"],
            datasets: [{
                data: catValues,
                backgroundColor: ["#16a34a", "#2563eb", "#f59e0b", "#8b5cf6"]
            }]
        },
        options: {
            responsive: true,
            plugins: { legend: { position: "bottom" } }
        }
    });

    const barCtx = document.getElementById("landCostBarChart").getContext("2d");
    const propLabels = records.map(r => `${r.Land_ID} (${r.Survey_No})`);
    const costValues = records.map(r => parseFloat(r.Total_Cost || 0));

    if (landCostBarChartInstance) landCostBarChartInstance.destroy();
    landCostBarChartInstance = new Chart(barCtx, {
        type: "bar",
        data: {
            labels: propLabels,
            datasets: [{
                label: "Total Property Cost (₹ INR)",
                data: costValues,
                backgroundColor: "#2563eb",
                borderRadius: 4
            }]
        },
        options: {
            responsive: true,
            scales: { y: { beginAtZero: true } }
        }
    });
}
