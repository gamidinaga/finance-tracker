const FD_FIELDS = [
    { id: "fdReceiptNo", label: "Full FD Receipt / Account No", type: "text", placeholder: "e.g. 39821044719" },
    { id: "principalAmt", label: "Deposit Principal Amount", type: "number", placeholder: "200000" },
    { id: "roiPct", label: "ROI (% p.a.)", type: "number", placeholder: "7.10" },
    { id: "tenureMos", label: "Tenure (Months)", type: "number", placeholder: "12" },
    { id: "startDate", label: "Deposit Start Date", type: "date", defaultToday: true },
    { id: "maturityDate", label: "Maturity Date", type: "date" },
    { id: "autoRenew", label: "Auto-Renew", type: "select", choices: ["Yes", "No"] },
    { id: "status", label: "FD Status", type: "select", choices: ["Active", "Matured", "Closed Prematurely"] }
];

const INVESTMENT_UI_MODEL = {
    "Emergency Liquid Fund": {
        pillar: "Protection & Emergency",
        accentClass: "kpi-land",
        options: {
            "Bank Savings": {
                defaultTitle: "Maybank Emergency Savings",
                fields: [
                    { id: "acctRef", label: "Full Account / Reference Number", type: "text", placeholder: "e.g. 114012344821" },
                    { id: "currentBalance", label: "Current Saved Balance", type: "number", placeholder: "15000" },
                    { id: "targetGoal", label: "Target Emergency Goal", type: "number", placeholder: "30000" },
                    { id: "monthlyTopUp", label: "Installment / Top-Up Amount", type: "number", placeholder: "500" },
                    { id: "installmentDate", label: "Installment / Saved Date", type: "date", defaultToday: true },
                    { id: "startDate", label: "Account Opened Date", type: "date" },
                    { id: "status", label: "Status", type: "select", choices: ["Active", "Paused", "Closed"] }
                ]
            }
        }
    },
    "Health & Medical Insurance": {
        pillar: "Protection & Emergency",
        accentClass: "kpi-interest",
        options: {
            "Family Floater / Medical Card": {
                defaultTitle: "Star Health / Prudential Medical Card",
                fields: [
                    { id: "policyNo", label: "Full Policy / Certificate Number", type: "text", placeholder: "e.g. P/161115/01/2026/009412" },
                    { id: "sumInsured", label: "Base Annual Sum Insured", type: "number", placeholder: "1000000" },
                    { id: "ncbBonus", label: "Accumulated No Claim Bonus (NCB)", type: "number", placeholder: "0" },
                    { id: "claimedAmt", label: "Amount Claimed (This Policy Year)", type: "number", placeholder: "0" },
                    { id: "lastClaimDate", label: "Last Claim Date (If Any)", type: "date" },
                    { id: "membersCovered", label: "Members Covered", type: "text", placeholder: "e.g. Self, Spouse, 2 Kids" },
                    { id: "premiumAmt", label: "Premium Amount", type: "number", placeholder: "2400" },
                    { id: "premiumMode", label: "Premium Frequency", type: "select", choices: ["Yearly", "Quarterly", "Monthly"] },
                    { id: "inflationPct", label: "Annual Medical Inflation (%)", type: "number", placeholder: "10" },
                    { id: "deductibleAmt", label: "Deductible / Co-Pay (Out-of-Pocket)", type: "number", placeholder: "0" },
                    { id: "lastPaidDate", label: "Last Premium Paid Date", type: "date", defaultToday: true },
                    { id: "renewalDate", label: "Next Renewal Due Date (Resets Limit)", type: "date" },
                    { id: "status", label: "Policy Status", type: "select", choices: ["Active", "Grace Period", "Lapsed"] }
                ]
            }
        }
    },
    "Bank Fixed Deposit (FD)": {
        pillar: "Fixed Income",
        accentClass: "kpi-income",
        options: {
            "Cumulative (On Maturity)": { defaultTitle: "SBI / Maybank Cumulative FD", fields: FD_FIELDS },
            "Monthly Payout": { defaultTitle: "Monthly Income Bank FD", fields: FD_FIELDS },
            "Quarterly Payout": { defaultTitle: "Quarterly Payout Bank FD", fields: FD_FIELDS },
            "Yearly Payout": { defaultTitle: "Annual Payout Bank FD", fields: FD_FIELDS }
        }
    }

};

const catSelect = document.getElementById("invCategory");
const optSelect = document.getElementById("invSubOption");
const titleInput = document.getElementById("invTitle");
const currSelect = document.getElementById("invCurrency");
const fieldsContainer = document.getElementById("dynamicFieldsContainer");
const sectionHeader = document.getElementById("dynamicSectionHeader");
const previewArea = document.getElementById("livePreviewArea");

function getTodayISO() {
    return new Date().toISOString().slice(0, 10);
}

function getNextYearISO() {
    const d = new Date();
    d.setFullYear(d.getFullYear() + 1);
    return d.toISOString().slice(0, 10);
}

function getDaysUntil(dateStr) {
    if (!dateStr) return null;
    const target = new Date(dateStr + "T00:00:00");
    const today = new Date(getTodayISO() + "T00:00:00");
    return Math.round((target - today) / (1000 * 60 * 60 * 24));
}


function maskAccountNumber(raw) {
    const clean = String(raw || "").trim();
    if (!clean) return "XXXX-4821";
    if (clean.length <= 4) return clean;
    return `XXXX-${clean.slice(-4)}`;
}

function populateCategories() {
    catSelect.innerHTML = "";
    Object.keys(INVESTMENT_UI_MODEL).forEach(cat => {
        const opt = document.createElement("option");
        opt.value = cat;
        opt.textContent = cat;
        catSelect.appendChild(opt);
    });
    populateOptions();
}

function populateOptions() {
    const cat = catSelect.value;
    const optionsObj = INVESTMENT_UI_MODEL[cat].options;
    optSelect.innerHTML = "";
    Object.keys(optionsObj).forEach(sub => {
        const opt = document.createElement("option");
        opt.value = sub;
        opt.textContent = sub;
        optSelect.appendChild(opt);
    });
    renderDynamicFields();
}

function renderDynamicFields() {
    const cat = catSelect.value;
    const sub = optSelect.value;
    const optionConfig = INVESTMENT_UI_MODEL[cat].options[sub];
    const fields = optionConfig.fields || [];

    titleInput.placeholder = `e.g. ${optionConfig.defaultTitle}`;
    sectionHeader.textContent = `${cat} — ${sub} Details`;
    fieldsContainer.innerHTML = "";

    fields.forEach(f => {
        const wrap = document.createElement("div");
        wrap.className = "form-group";

        const lbl = document.createElement("label");
        lbl.setAttribute("for", `fld_${f.id}`);
        lbl.textContent = f.label;
        wrap.appendChild(lbl);

        if (f.type === "select") {
            const sel = document.createElement("select");
            sel.id = `fld_${f.id}`;
            f.choices.forEach(c => {
                const o = document.createElement("option");
                o.value = c;
                o.textContent = c;
                sel.appendChild(o);
            });
            sel.addEventListener("change", renderCardPreview);
            wrap.appendChild(sel);
        } else {
            const inp = document.createElement("input");
            inp.type = f.type;
            inp.id = `fld_${f.id}`;
            if (f.placeholder) inp.placeholder = f.placeholder;
            if (f.type === "date" && f.defaultToday) inp.value = getTodayISO();
            if (f.id === "renewalDate") inp.value = getNextYearISO();
            inp.addEventListener("input", renderCardPreview);
            inp.addEventListener("change", renderCardPreview);
            wrap.appendChild(inp);
        }

        fieldsContainer.appendChild(wrap);
    });

    renderCardPreview();
}

function renderCardPreview() {
    const cat = catSelect.value;
    const sub = optSelect.value;
    const catConfig = INVESTMENT_UI_MODEL[cat];
    const optionConfig = catConfig.options[sub];

    const curr = currSelect.value === "INR" ? "₹" : "RM";
    const title = titleInput.value.trim() || optionConfig.defaultTitle;

    // 1. Category 1: Emergency Liquid Fund
    if (cat === "Emergency Liquid Fund") {
        const rawRef = document.getElementById("fld_acctRef")?.value || "";
        const maskedRef = maskAccountNumber(rawRef);

        const balVal = document.getElementById("fld_currentBalance")?.value;
        const goalVal = document.getElementById("fld_targetGoal")?.value;
        const topUpVal = document.getElementById("fld_monthlyTopUp")?.value;

        const bal = balVal !== "" && balVal !== undefined ? parseFloat(balVal) : 15000;
        const goal = goalVal !== "" && goalVal !== undefined ? parseFloat(goalVal) : 30000;
        const topUp = topUpVal !== "" && topUpVal !== undefined ? parseFloat(topUpVal) : 500;
        const savedDate = document.getElementById("fld_installmentDate")?.value || getTodayISO();
        const status = document.getElementById("fld_status")?.value || "Active";
        const pct = goal > 0 ? Math.min(Math.round((bal / goal) * 100), 100) : 0;

        const statusClass = status === "Active" ? "status-active" : status === "Paused" ? "status-paused" : "status-closed";

        previewArea.innerHTML = `
            <div class="kpi-card ${catConfig.accentClass}">
                <div class="preview-card-header">
                    <span class="pill-tag">${cat} · ${sub}</span>
                    <span class="preview-status-badge ${statusClass}">● ${status}</span>
                </div>
                <strong class="preview-card-title">${title} <span class="preview-card-ref">(${maskedRef})</span></strong>
                <strong class="kpi-value">${curr} ${bal.toLocaleString("en-IN", { minimumFractionDigits: 2 })}</strong>
                <div class="debt-gauge-track preview-progress-track">
                    <div class="debt-gauge-fill preview-progress-fill" style="width:${pct}%;"></div>
                </div>
                <div class="debt-gauge-meta">
                    <span>Goal: <strong>${curr} ${goal.toLocaleString("en-IN")}</strong> (${pct}% funded)</span>
                    <span>Installment: <strong>${curr} ${topUp.toLocaleString("en-IN")}</strong> · Last Saved: <strong>${savedDate}</strong></span>
                </div>
            </div>
        `;
        return;
    }
    // 2. Category 2: Health & Medical Insurance
    if (cat === "Health & Medical Insurance") {
        const maskedPolicy = maskAccountNumber(document.getElementById("fld_policyNo")?.value || "XXXX-9412");
        const coverVal = document.getElementById("fld_sumInsured")?.value;
        const ncbVal = document.getElementById("fld_ncbBonus")?.value;
        const claimVal = document.getElementById("fld_claimedAmt")?.value;
        const premVal = document.getElementById("fld_premiumAmt")?.value;
        const infVal = document.getElementById("fld_inflationPct")?.value;
        const dedVal = document.getElementById("fld_deductibleAmt")?.value;

        const baseSumInsured = coverVal !== "" && coverVal !== undefined ? parseFloat(coverVal) : 1000000;
        const ncbBonus = ncbVal !== "" && ncbVal !== undefined ? parseFloat(ncbVal) : 0;
        const totalLimit = baseSumInsured + ncbBonus;
        const claimedAmt = claimVal !== "" && claimVal !== undefined ? parseFloat(claimVal) : 0;
        const remainingCover = Math.max(totalLimit - claimedAmt, 0);
        const remainingPct = totalLimit > 0 ? Math.max(Math.min(Math.round((remainingCover / totalLimit) * 100), 100), 0) : 0;

        const premiumAmt = premVal !== "" && premVal !== undefined ? parseFloat(premVal) : 2400;
        const inflationPct = infVal !== "" && infVal !== undefined ? parseFloat(infVal) : 10;
        const deductibleAmt = dedVal !== "" && dedVal !== undefined ? parseFloat(dedVal) : 0;

        const lastClaimDate = document.getElementById("fld_lastClaimDate")?.value || "No Claims";
        const premiumMode = document.getElementById("fld_premiumMode")?.value || "Yearly";
        const members = document.getElementById("fld_membersCovered")?.value.trim() || "Self, Spouse, 2 Kids";
        const lastPaid = document.getElementById("fld_lastPaidDate")?.value || getTodayISO();
        const renewalDate = document.getElementById("fld_renewalDate")?.value || getNextYearISO();
        const status = document.getElementById("fld_status")?.value || "Active";
        const daysLeft = getDaysUntil(renewalDate);

        const realRemainingCover = Math.max(remainingCover * (1 - inflationPct / 100) - deductibleAmt, 0);
        const statusClass = status === "Active" ? "status-active" : status === "Grace Period" ? "status-paused" : "status-closed";
        const renewalBadge = daysLeft !== null
            ? (daysLeft < 0 ? `Overdue by ${Math.abs(daysLeft)}d` : `Renews in ${daysLeft}d`)
            : renewalDate;
        const barGradient = remainingPct <= 30
            ? "linear-gradient(90deg,#dc2626,#f59e0b)"
            : "linear-gradient(90deg,#0d9488,#0284c7)";

        const limitBreakdown = ncbBonus > 0
            ? `Base ${curr} ${baseSumInsured.toLocaleString("en-IN")} + NCB ${curr} ${ncbBonus.toLocaleString("en-IN")}`
            : `Total Limit ${curr} ${baseSumInsured.toLocaleString("en-IN")}`;

        previewArea.innerHTML = `
            <div class="kpi-card ${catConfig.accentClass}">
                <div class="preview-card-header">
                    <span class="pill-tag" style="background:#ccfbf1;color:#0f766e;">${cat} · ${sub}</span>
                    <span class="preview-status-badge ${statusClass}">● ${status}</span>
                </div>
                <strong class="preview-card-title">${title} <span class="preview-card-ref">(${maskedPolicy})</span></strong>
                <div style="font-size:0.78rem;color:#64748b;margin-top:2px;">
                    Remaining Annual Cover (${limitBreakdown})
                </div>
                <strong class="kpi-value">${curr} ${remainingCover.toLocaleString("en-IN", { minimumFractionDigits: 2 })}</strong>
                <div class="debt-gauge-track preview-progress-track">
                    <div class="debt-gauge-fill" style="width:${remainingPct}%;background:${barGradient};"></div>
                </div>
                <div class="debt-gauge-meta">
                    <span>Claimed This Year: <strong style="color:#dc2626;">${curr} ${claimedAmt.toLocaleString("en-IN")}</strong> (${100 - remainingPct}% used)</span>
                    <span>Last Claim: <strong>${lastClaimDate}</strong></span>
                </div>
                <div style="font-size:0.8rem;color:#b45309;background:rgba(245,158,11,0.12);padding:5px 9px;border-radius:6px;margin-top:4px;">
                    Inflation-Adjusted Real Value (${inflationPct}% inflation${deductibleAmt > 0 ? ` + ${curr}${deductibleAmt.toLocaleString("en-IN")} deductible` : ""}):
                    <strong>${curr} ${realRemainingCover.toLocaleString("en-IN", { minimumFractionDigits: 2 })}</strong>
                </div>
                <div class="debt-gauge-meta" style="margin-top:6px;padding-top:8px;border-top:1px solid rgba(13,148,136,0.18);">
                    <span>Covered: <strong>${members}</strong></span>
                    <span>Premium: <strong>${curr} ${premiumAmt.toLocaleString("en-IN")}</strong> (${premiumMode})</span>
                </div>
                <div class="debt-gauge-meta">
                    <span>Last Paid: <strong>${lastPaid}</strong></span>
                    <span>Next Due: <strong>${renewalDate}</strong> (${renewalBadge})</span>
                </div>
            </div>
        `;
        return;
    }
    // 3. Category 3: Bank Fixed Deposit (FD)
    if (cat === "Bank Fixed Deposit (FD)") {
        const maskedFd = maskAccountNumber(document.getElementById("fld_fdReceiptNo")?.value || "XXXX-4719");
        const prinVal = document.getElementById("fld_principalAmt")?.value;
        const rateVal = document.getElementById("fld_roiPct")?.value;
        const tenVal = document.getElementById("fld_tenureMos")?.value;

        const principal = prinVal !== "" && prinVal !== undefined ? parseFloat(prinVal) : 200000;
        const roiPct = rateVal !== "" && rateVal !== undefined ? parseFloat(rateVal) : 7.1;
        const tenureMos = Math.max(tenVal !== "" && tenVal !== undefined ? parseInt(tenVal, 10) : 12, 1);
        const startDate = document.getElementById("fld_startDate")?.value || getTodayISO();
        const maturityDate = document.getElementById("fld_maturityDate")?.value || getNextYearISO();
        const autoRenew = document.getElementById("fld_autoRenew")?.value || "Yes";
        const status = document.getElementById("fld_status")?.value || "Active";

        const years = tenureMos / 12.0;
        const rateDec = roiPct / 100.0;
        const isCumulative = sub === "Cumulative (On Maturity)";

        let headlineLabel = "Estimated Maturity Value";
        let headlineValue = principal * Math.pow(1 + rateDec / 4, 4 * years);
        let subBreakdown = `Principal ${curr} ${principal.toLocaleString("en-IN")} + Interest ${curr} ${Math.max(headlineValue - principal, 0).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;

        if (!isCumulative) {
            const divisor = sub === "Monthly Payout" ? 12 : sub === "Quarterly Payout" ? 4 : 1;
            const periodWord = sub === "Monthly Payout" ? "Monthly" : sub === "Quarterly Payout" ? "Quarterly" : "Yearly";
            const totalSimpleInterest = principal * rateDec * years;
            headlineLabel = `${periodWord} Interest Payout`;
            headlineValue = (principal * rateDec) / divisor;
            subBreakdown = `Principal: ${curr} ${principal.toLocaleString("en-IN")} · Total Tenure Interest: ${curr} ${totalSimpleInterest.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
        }

        const daysLeft = getDaysUntil(maturityDate);
        const totalDays = Math.max(tenureMos * 30, 1);
        const elapsedPct = daysLeft !== null
            ? Math.min(Math.max(Math.round(((totalDays - daysLeft) / totalDays) * 100), 5), 100)
            : 25;

        const statusClass = status === "Active" ? "status-active" : status === "Matured" ? "status-paused" : "status-closed";
        const matBadge = daysLeft !== null
            ? (daysLeft <= 0 ? "Matured" : `Matures in ${daysLeft}d`)
            : maturityDate;

        previewArea.innerHTML = `
            <div class="kpi-card ${catConfig.accentClass}">
                <div class="preview-card-header">
                    <span class="pill-tag" style="background:#dcfce7;color:#15803d;">${cat} · ${sub}</span>
                    <span class="preview-status-badge ${statusClass}">● ${status}</span>
                </div>
                <strong class="preview-card-title">${title} <span class="preview-card-ref">(${maskedFd})</span></strong>
                <div style="font-size:0.78rem;color:#64748b;margin-top:2px;">
                    ${headlineLabel} (${subBreakdown})
                </div>
                <strong class="kpi-value">${curr} ${headlineValue.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</strong>
                <div class="debt-gauge-track preview-progress-track">
                    <div class="debt-gauge-fill" style="width:${elapsedPct}%;background:linear-gradient(90deg,#16a34a,#0d9488);"></div>
                </div>
                <div class="debt-gauge-meta">
                    <span>ROI: <strong>${roiPct.toFixed(2)}% p.a.</strong> · Tenure: <strong>${tenureMos} Mos</strong></span>
                    <span><strong>${matBadge}</strong></span>
                </div>
                <div class="debt-gauge-meta" style="margin-top:6px;padding-top:8px;border-top:1px solid rgba(22,163,74,0.18);">
                    <span>Start: <strong>${startDate}</strong> → Maturity: <strong>${maturityDate}</strong></span>
                    <span>Auto-Renew: <strong>${autoRenew}</strong></span>
                </div>
            </div>
        `;
        return;
    }



}

catSelect.addEventListener("change", populateOptions);
optSelect.addEventListener("change", renderDynamicFields);
titleInput.addEventListener("input", renderCardPreview);
currSelect.addEventListener("change", renderCardPreview);
document.getElementById("btnPreviewCard").addEventListener("click", renderCardPreview);
document.getElementById("btnResetForm").addEventListener("click", () => {
    titleInput.value = "";
    renderDynamicFields();
});

populateCategories();
